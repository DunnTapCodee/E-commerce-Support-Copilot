"""FastAPI Conversation Service running on Port 8006.
Orchestrates multi-turn sessions, context memory, and response policies.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from sqlite3 import Error as SQLiteError
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import BackgroundTasks, Body, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from contracts.continual_learning import append_single_interaction_to_csv
from contracts.runtime_faults import is_fault_active
from contracts.safety import (
    clean_draft_header,
    evaluate_prompt_injection,
    is_intent_in_scope,
    is_valid_confidence,
    policy_temporal_status,
)
from contracts.schemas import (
    AuditLogCreate,
    ConversationSessionState,
    GatewayResponse,
    GuardrailResult,
    IntentPredictionResponse,
    QueryRequest,
    RetrievedDocument,
)
from services.conversation_service.src.config import (
    DISABLE_CONFIDENCE_GUARD,
    FAITHFULNESS_THRESHOLD,
    INTENT_CONFIDENCE_THRESHOLD,
    OPENAI_MODEL,
    PORT,
)
from services.conversation_service.src.clients import (
    IntentServiceClient,
    RAGServiceClient,
    TelemetryServiceClient,
)
from services.conversation_service.src.dialogue_state import (
    ConversationState,
    IntentTracker,
    state_store,
)
from services.conversation_service.src.input_pipeline import (
    InputClassifier,
    extract_facts,
)
from services.conversation_service.src.memory import (
    ContextSummaryManager,
    MemoryWorker,
    TurnBuffer,
)
from services.conversation_service.src.policies import (
    AGENT_GUIDANCE,
    SAFE_ESCALATION_DRAFT,
    ResponsePolicyDispatcher,
    CustomerAcknowledgementEngine,
    CopilotDraftEngine,
    build_audit_log_payload,
    build_components_used,
    build_pending_order_action_and_guidance,
    compute_retrieval_status,
    finalize_draft_with_safety,
    persist_copilot_draft_safe,
)
from services.conversation_service.src.tools import OrderTools


app = FastAPI(
    title="Conversation & Copilot Orchestration Service",
    description="Multi-turn dialogue state tracker and grounded response engine on Port 8006",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

intent_client = IntentServiceClient()
rag_client = RAGServiceClient()
telemetry_client = TelemetryServiceClient()
input_classifier = InputClassifier()
turn_buffer = TurnBuffer(max_turns=5)
order_tools = OrderTools()


@app.get("/health")
async def health_check():
    if is_fault_active("conversation_service_down"):
        return {
            "status": "degraded",
            "service": "conversation_service",
            "port": PORT,
            "db_healthy": True,
            "active_sessions": 0,
            "state_store_available": True,
            "fault_injected": "conversation_service_down",
            "error": "Runtime fault active: conversation_service_down",
        }
    try:
        active_sessions = len(state_store.list_sessions())
        db_ok = True
        db_error = None
    except Exception as exc:
        active_sessions = None
        db_ok = False
        db_error = str(exc)
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": "conversation_service",
        "port": PORT,
        "db_healthy": db_ok,
        "active_sessions": active_sessions if active_sessions is not None else 0,
        "state_store_available": db_ok,
        "error": db_error,
    }


@app.get("/api/v1/conversation/sessions")
async def list_persistent_sessions(customer_id: Optional[str] = None):
    """List persistent sessions for a customer from SQLite."""
    return state_store.list_sessions_by_customer(customer_id)


@app.get("/api/v1/conversation/session/{session_id}/details")
async def get_session_details(session_id: str):
    """Retrieve full conversation details with messages from SQLite."""
    details = state_store.get_full_session_details(session_id)
    if not details:
        raise HTTPException(status_code=404, detail="Session not found")
    return details


@app.post("/api/v1/conversation/session")
async def create_new_session(payload: Dict[str, Any]):
    """Create a persistent session in SQLite."""
    sess_id = payload.get("session_id") or f"sess_{uuid.uuid4().hex[:8]}"
    cust_id = payload.get("customer_id") or "CUST-1100"
    title = payload.get("title") or "Hội thoại mới"
    state = state_store.get_or_create(sess_id, cust_id)
    state_store.update_session_title(sess_id, title)
    return {"session_id": sess_id, "customer_id": cust_id, "title": title}


@app.patch("/api/v1/conversation/session/{session_id}")
async def update_session(session_id: str, payload: Dict[str, Any]):
    """Update session title or metadata in SQLite."""
    new_title = payload.get("title")
    if new_title:
        state_store.update_session_title(session_id, new_title)
    if payload.get("clear_draft"):
        state_store.clear_copilot_draft(
            session_id,
            interaction_id=payload.get("interaction_id"),
            resolution_status=payload.get("resolution_status", "DISMISSED"),
        )
    elif "copilot_draft" in payload:
        state_store.set_copilot_draft(
            session_id,
            payload.get("copilot_draft") or "",
            payload.get("copilot_response"),
            interaction_id=payload.get("interaction_id"),
            customer_question=payload.get("customer_question"),
        )
    return {"status": "updated", "session_id": session_id, "title": new_title}


@app.delete("/api/v1/conversation/session/{session_id}")
async def delete_session(session_id: str):
    """Delete a persistent session and its turns from SQLite."""
    deleted = state_store.delete_session(session_id)
    return {"status": "deleted" if deleted else "not_found", "session_id": session_id}


@app.post("/api/v1/conversation/message")
async def persist_chat_message(payload: Dict[str, Any]):
    """Persist an approved agent message or customer message to SQLite."""
    sess_id = payload.get("session_id")
    cust_id = payload.get("customer_id")
    role = payload.get("role", "agent")
    content = payload.get("content", "")
    is_ack = payload.get("is_acknowledgement", False)
    interaction_id = payload.get("interaction_id")
    if not sess_id or not content:
        raise HTTPException(status_code=400, detail="Missing session_id or content")
    # Ensure session exists in SQLite before inserting turn
    state_store.get_or_create(sess_id, cust_id)
    turn_id = state_store.add_turn_record(
        session_id=sess_id,
        role=role,
        content=content,
        is_acknowledgement=is_ack,
        interaction_id=interaction_id,
    )
    if role == "agent" and not is_ack:
        state = state_store.get_or_create(sess_id, cust_id)
        state.context_summary = ContextSummaryManager.build_summary(
            state,
            state.facts.get("order_cached"),
        )
        state_store.save(state)
    return {"status": "saved", "turn_id": turn_id, "session_id": sess_id}


def _get_scoped_session(request: QueryRequest) -> ConversationState:
    customer_id = (request.customer_id or "").strip()
    if not customer_id:
        raise HTTPException(status_code=422, detail="Cần mã khách hàng để xử lý hội thoại.")
    try:
        return state_store.get_or_create(request.session_id, customer_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="Không có quyền truy cập hội thoại.") from exc


@app.post("/api/v1/conversation/fast_ack")
async def generate_fast_ack(request: QueryRequest):
    """Instant Buffer Acknowledgement (Câu chờ cho khách) within < 50ms.
    Classifies quick intent and returns polite customer buffer acknowledgement immediately,
    persisting customer query and buffer turn into SQLite DB.
    """
    customer_query = request.query.strip()
    session_id = request.session_id
    state = _get_scoped_session(request)
    customer_id = state.customer_id
    if evaluate_prompt_injection(customer_query)[0]:
        return {
            "status": "acknowledged",
            "session_id": session_id,
            "customer_acknowledgement": "Yêu cầu đã được chuyển cho nhân viên kiểm tra.",
            "intent": "unknown_query",
        }
    input_type, new_facts, _ = await input_classifier.classify_utterance(
        customer_query,
        active_intent=state.active_intent,
        context_summary=state.context_summary,
        customer_id=customer_id,
    )
    merged_facts = dict(state.facts)
    merged_facts.update(new_facts)
    state.facts = merged_facts

    quick_intent = CustomerAcknowledgementEngine.infer_quick_intent(
        user_query=customer_query,
        active_intent=state.active_intent,
        input_type=input_type,
        facts=merged_facts,
    )

    last_ack = state.facts.get("last_ack") or (state.turns[-1].agent_response if state.turns else None)
    customer_ack = CustomerAcknowledgementEngine.generate(
        intent=quick_intent,
        facts=merged_facts,
        input_type=input_type,
        user_query=customer_query,
        last_ack=last_ack,
    )
    state.facts["last_ack"] = customer_ack

    # Persist customer turn and buffer ack turn to SQLite
    state_store.add_turn_record(session_id, role="customer", content=customer_query, facts=merged_facts)
    state_store.add_turn_record(session_id, role="acknowledgement", content=customer_ack, is_acknowledgement=True, intent=quick_intent)
    state_store.save(state)

    return {
        "status": "acknowledged",
        "session_id": session_id,
        "customer_acknowledgement": customer_ack,
        "intent": quick_intent,
    }


@app.get("/api/v1/conversation/session/{session_id}", response_model=ConversationSessionState)
async def get_session_state(session_id: str):
    state = state_store.get_or_create(session_id)
    return ConversationSessionState(
        session_id=state.session_id,
        customer_id=state.customer_id,
        active_intent=state.active_intent,
        active_order_id=state.active_order_id,
        facts=state.facts,
        is_live_chat=state.is_live_chat,
        turns=state.turns,
        context_summary=state.context_summary,
        updated_at=state.last_updated,
    )


async def _load_customer_orders_scoped(customer_id: str) -> List[Dict[str, Any]]:
    orders = await telemetry_client.get_customer_orders(customer_id)
    if not orders:
        orders = order_tools.get_customer_orders(customer_id)
    return orders


async def _resolve_scoped_order_and_guard(customer_query: str, state: ConversationState, customer_id: str) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[Dict[str, Any]]]:
    from services.conversation_service.src.dialogue_state.order_context_resolver import resolve_scoped_order_and_guard
    if evaluate_prompt_injection(customer_query)[0]:
        return None, None, None
    return await resolve_scoped_order_and_guard(customer_query=customer_query, state=state, customer_id=customer_id, telemetry_client=telemetry_client, order_tools=order_tools, load_customer_orders_fn=_load_customer_orders_scoped)


def _build_pending_order_action(
    customer_query: str,
    effective_intent: str,
    order_data: Optional[Dict[str, Any]],
    customer_id: str,
    session_id: str,
    interaction_id: str,
    unauthorized_order_reason: Optional[str],
):
    """Extract read-only OrderActionProposal for Staff Quick Approval when ownership checks pass."""
    if unauthorized_order_reason or not order_data:
        return None
    from contracts.order_actions import extract_order_action_proposal

    return extract_order_action_proposal(
        customer_query=customer_query,
        intent=effective_intent,
        order_data=order_data,
        customer_id=customer_id,
        session_id=session_id,
        interaction_id=interaction_id,
    )


async def execute_dialogue_preprocessing(
    customer_query: str,
    state: ConversationSessionState,
    order_data: Optional[Dict[str, Any]],
    unauthorized_order_reason: Optional[str] = None,
    has_multi_order_context: bool = False,
) -> Dict[str, Any]:
    """Concurrent execution of Input Classification, Intent Prediction, and Query Rewriting via asyncio.gather."""
    from services.conversation_service.src.dialogue_state.query_rewriter import QueryRewriter

    dialogue_context, _, _ = QueryRewriter.build_dialogue_context(state, order_data=order_data)
    blocked_input = bool(unauthorized_order_reason) or evaluate_prompt_injection(customer_query)[0]
    if blocked_input:
        results = [
            ("new_question", {}, 0.0),
            IntentPredictionResponse(intent="unknown_query", confidence=0.0, is_in_scope=False,
                                     model_name="not_run"),
            (customer_query, "direct_utterance"),
        ]
    else:
        targeted_query = IntentTracker.build_context_augmented_query(customer_query, state)

        # Launch Classification, Intent (with shared dialogue_context), and Query Rewriter in parallel
        classify_task = asyncio.create_task(
            input_classifier.classify_utterance(
                customer_query,
                active_intent=state.active_intent,
                context_summary=state.context_summary,
                customer_id=state.customer_id,
            )
        )
        intent_task = asyncio.create_task(
            intent_client.predict_intent(targeted_query, dialogue_context=dialogue_context)
            if dialogue_context
            else intent_client.predict_intent(targeted_query)
        )
        rewrite_task = asyncio.create_task(
            QueryRewriter.rewrite_query(
                customer_query, state, order_data=order_data
            )
        )

        results = await asyncio.gather(classify_task, intent_task, rewrite_task, return_exceptions=True)

    # 1. Unpack Classification
    if isinstance(results[0], Exception):
        print(f"[ConversationService] Input Classifier concurrent error: {results[0]}")
        input_type, new_facts, input_conf = "new_question", {}, 0.85
    else:
        input_type, new_facts, input_conf = results[0]

    merged_facts = dict(state.facts)
    safe_new_facts = dict(new_facts)
    if unauthorized_order_reason or has_multi_order_context:
        safe_new_facts.pop("order_id", None)
        safe_new_facts.pop("customer_name", None)
    if has_multi_order_context:
        merged_facts.pop("order_id", None)
        merged_facts.pop("order_cached", None)
        state.active_order_id = None
    merged_facts.update(safe_new_facts)
    state.facts = merged_facts
    if not unauthorized_order_reason and "order_id" in merged_facts and order_data:
        state.active_order_id = order_data["order_id"]

    # 2. Unpack Intent
    if isinstance(results[1], Exception):
        print(f"[ConversationService] Intent Service concurrent error: {results[1]}")
        ml_intent_resp = IntentPredictionResponse(
            intent="unknown_query",
            confidence=0.0,
            is_in_scope=False,
            model_name="unavailable_fallback",
            all_probabilities={},
        )
    else:
        ml_intent_resp = results[1]

    # 3. Unpack Rewrite
    if isinstance(results[2], Exception):
        print(f"[ConversationService] Query Rewriter concurrent error: {results[2]}")
        rewritten_query, rewrite_method = customer_query, "direct_utterance"
    else:
        rewritten_query, rewrite_method = results[2]

    # 3b. Selective Intent Refinement on rewritten_query (0ms overhead for confident LLM turns;
    # ~5ms for local ML offline, and recovers ambiguous / OOS / follow-up turns)
    if (
        not blocked_input
        and rewritten_query
        and rewritten_query.strip().lower() != customer_query.strip().lower()
        and getattr(ml_intent_resp, "model_name", None) != "unavailable_fallback"
    ):
        _m_low = (getattr(ml_intent_resp, "model_name", None) or "").lower()
        _is_local_ml = _m_low in {"legacy_baseline", "module1_model", "semantic_rule_fallback"} or any(
            k in _m_low for k in ("sklearn", "numpy", "onnx", "minilm", "tfidf")
        )
        _needs_refine = (
            _is_local_ml
            or ml_intent_resp.intent == "out_of_scope"
            or ml_intent_resp.confidence < INTENT_CONFIDENCE_THRESHOLD
            or input_type in ("fact_supplement", "negation_reversal")
        )
        if _needs_refine:
            try:
                refined_resp = (
                    await intent_client.predict_intent(rewritten_query, dialogue_context=dialogue_context)
                    if dialogue_context
                    else await intent_client.predict_intent(rewritten_query)
                )
                if (
                    refined_resp
                    and getattr(refined_resp, "model_name", None) != "unavailable_fallback"
                    and refined_resp.is_in_scope
                    and (
                        not ml_intent_resp.is_in_scope
                        or _is_local_ml
                        or refined_resp.confidence >= ml_intent_resp.confidence
                    )
                ):
                    ml_intent_resp = refined_resp
            except Exception as refine_exc:
                print(f"[ConversationService] Selective intent refinement warning: {refine_exc}")

    # Intent Transition & Arbitration (fail closed when intent backend is unavailable)
    intent_unavailable = (
        blocked_input
        or not is_valid_confidence(ml_intent_resp.confidence)
        or getattr(ml_intent_resp, "model_name", None) == "unavailable_fallback"
        or (ml_intent_resp.intent == "unknown_query" and not ml_intent_resp.is_in_scope)
    )
    effective_input_type = input_type
    if intent_unavailable:
        effective_intent = "unknown_query"
        effective_conf = 0.0
        final_intent_resp = IntentPredictionResponse(
            intent="unknown_query",
            confidence=0.0,
            is_in_scope=False,
            all_probabilities={},
            language=getattr(ml_intent_resp, "language", None) or "vi",
            model_name=getattr(ml_intent_resp, "model_name", None) or "unavailable_fallback",
        )
    else:
        effective_intent, effective_conf, switched = await IntentTracker.resolve_intent_transition(
            customer_query,
            input_type,
            new_facts,
            ml_intent_resp,
            state,
        )
        state.active_intent = effective_intent
        if effective_intent == "human_agent":
            state.is_live_chat = True

        _in_scope = is_intent_in_scope(
            effective_intent,
            allow_chitchat_internal=(input_type == "chitchat"),
        )
        if input_type == "chitchat" and _in_scope and effective_intent not in (
            "chitchat_greeting",
            "chitchat_thanks",
            "chitchat_confirm",
            "chitchat_farewell",
            "greeting",
            "chitchat",
            "out_of_scope",
            "unknown_query",
        ):
            effective_input_type = "new_question"

        final_intent_resp = IntentPredictionResponse(
            intent=effective_intent,
            confidence=effective_conf,
            is_in_scope=_in_scope,
            all_probabilities=ml_intent_resp.all_probabilities if ml_intent_resp else {effective_intent: effective_conf},
            language="vi",
            model_name=getattr(ml_intent_resp, "model_name", None) or "hybrid_dialogue_tracker",
            confidence_source=getattr(ml_intent_resp, "confidence_source", None),
        )

    effective_query_for_rag = rewritten_query if (effective_input_type not in {"chitchat"} and rewritten_query) else customer_query

    # Step 6: Knowledge Retrieval (RAG)
    citations: List[RetrievedDocument] = []
    has_expired_policy = False
    if not blocked_input and not intent_unavailable and effective_input_type != "chitchat" and not state.is_live_chat:
        try:
            citations = await rag_client.retrieve_policies(
                query=effective_query_for_rag,
                intent=effective_intent,
                top_k=3,
            )
            has_expired_policy = any(policy_temporal_status(doc) != "ACTIVE" for doc in citations)
        except Exception as exc:
            print(f"[ConversationService] RAG retrieve error: {exc}")

    # Step 7: Response Policy Dispatch (Evaluates guardrails & agent guidance)
    guard, draft_fallback, suggested_macro, agent_guidance, gen_mode = ResponsePolicyDispatcher.dispatch(
        user_query=customer_query,
        input_type=effective_input_type,
        intent_resp=final_intent_resp,
        order_data=order_data,
        citations=citations,
        has_expired_policy=has_expired_policy,
        is_live_chat=state.is_live_chat,
        unauthorized_order_reason=unauthorized_order_reason,
        has_multi_order_context=has_multi_order_context,
    )

    citations = [doc for doc in citations
                 if doc.doc_id.strip() and doc.content.strip() and policy_temporal_status(doc) == "ACTIVE"]

    # Step 8: Immediate Customer Acknowledgement
    last_ack = state.facts.get("last_ack") or (state.turns[-1].agent_response if state.turns else None)
    customer_ack = CustomerAcknowledgementEngine.generate(
        intent=effective_intent,
        facts=state.facts,
        input_type=effective_input_type,
        user_query=customer_query,
        last_ack=last_ack,
    )

    # Dynamic Components Labels
    intent_model_name = getattr(ml_intent_resp, "model_name", None) or ""
    intent_name_lower = intent_model_name.lower()
    if intent_model_name == "not_run":
        intent_model_label = "Không chạy (guardrail đầu vào)"
    elif intent_model_name == "unavailable_fallback":
        intent_model_label = "Fallback An toàn (Không khả dụng LLM/ML)"
    elif intent_model_name == "semantic_rule_fallback":
        intent_model_label = "NLU Semantic Rules Fallback"
    elif intent_model_name in ("legacy_baseline", "module1_model") or any(
        k in intent_name_lower for k in ("sklearn", "onnx", "minilm", "logistic", "linearsvc", "tfidf")
    ):
        intent_model_label = f"ML Intent Fallback ({intent_model_name})"
    elif intent_model_name:
        intent_model_label = f"LLM Intent Classifier ({intent_model_name})"
    else:
        intent_model_label = "NLU Intent Classifier"
    rewriter_label = (
        f"LLM Query Rewriter ({rewrite_method})"
        if rewrite_method in ("llm_query_rewriter", "llm_policy_rewriter", "llm_order_rewriter", "llm_hybrid_rewriter")
        else "Direct Utterance (Bỏ qua viết lại / Xã giao)" if "out_of_service" in rewrite_method
        else "Direct Utterance (Giữ nguyên câu gốc)"
    )
    rag_label = (
        f"BM25 + Semantic Vector Retrieval ({len(citations)} tài liệu)"
        if citations
        else "Không kích hoạt (Hội thoại xã giao / Chitchat)"
    )

    return {
        "input_type": effective_input_type,
        "dialogue_context": None if blocked_input else (dialogue_context or None),
        "new_facts": new_facts,
        "input_conf": input_conf,
        "ml_intent_resp": ml_intent_resp,
        "effective_intent": effective_intent,
        "effective_conf": effective_conf,
        "final_intent_resp": final_intent_resp,
        "rewritten_query": None if blocked_input else rewritten_query,
        "rewrite_method": rewrite_method,
        "effective_query_for_rag": effective_query_for_rag,
        "citations": citations,
        "has_expired_policy": has_expired_policy,
        "guard": guard,
        "draft_fallback": draft_fallback,
        "suggested_macro": suggested_macro,
        "agent_guidance": agent_guidance,
        "gen_mode": gen_mode,
        "customer_ack": customer_ack,
        "intent_model_label": intent_model_label,
        "rewriter_label": rewriter_label,
        "rag_label": rag_label,
    }


@app.post("/api/v1/conversation/chat", response_model=GatewayResponse)
async def process_chat_turn(request: QueryRequest, background_tasks: BackgroundTasks):
    """Central dialogue execution with concurrent preprocessing (asyncio.gather)."""
    if is_fault_active("conversation_service_down"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Runtime fault active: conversation_service_down",
        )
    start_time = time.perf_counter()
    interaction_id = str(uuid.uuid4())
    customer_query = request.query.strip()
    session_id = request.session_id
    state = _get_scoped_session(request)
    customer_id = state.customer_id

    # Step 1: Early Scoped Order Lookup & Cross-Customer IDOR Guard
    order_data, unauthorized_order_reason, multi_order_context = await _resolve_scoped_order_and_guard(
        customer_query, state, customer_id
    )

    # Concurrent Preprocessing Pipeline via asyncio.gather
    prep = await execute_dialogue_preprocessing(
        customer_query,
        state,
        order_data,
        unauthorized_order_reason=unauthorized_order_reason,
        has_multi_order_context=bool(multi_order_context),
    )

    effective_intent = prep["effective_intent"]
    effective_conf = prep["effective_conf"]
    final_intent_resp = prep["final_intent_resp"]
    effective_query_for_rag = prep["effective_query_for_rag"]
    citations = prep["citations"]
    has_expired_policy = prep["has_expired_policy"]
    guard = prep["guard"]
    suggested_macro = prep["suggested_macro"]
    draft_fallback = prep["draft_fallback"]
    customer_ack = prep["customer_ack"]
    gen_mode = prep["gen_mode"]
    new_facts = prep["new_facts"]

    # Step 9: Generate Full-Context Copilot Draft for Agent
    current_context_summary = state.context_summary or ContextSummaryManager.build_summary(state, order_data)
    fallback_draft = suggested_macro or draft_fallback
    if not guard.allow_llm:
        raw_draft = fallback_draft
    else:
        recent_turns_ctx = turn_buffer.format_as_context(state.turns)
        raw_draft = await CopilotDraftEngine.generate_draft(
            user_query=effective_query_for_rag,
            intent=effective_intent,
            facts=state.facts,
            order_data=order_data,
            context_summary=current_context_summary,
            recent_turns_text=recent_turns_ctx,
            citations=citations,
            is_live_chat=state.is_live_chat,
            multi_order_context=multi_order_context,
        )

    if guard.allow_llm:
        gen_mode = getattr(raw_draft, "mode", "unattributed_draft")

    # Step 9b: Unified Header Cleanup & Runtime Safety Envelope Verification
    agent_draft, guard, gen_mode = finalize_draft_with_safety(
        customer_query=customer_query,
        raw_draft=raw_draft,
        guard=guard,
        order_data=order_data,
        multi_order_context=multi_order_context,
        citations=citations,
        fallback_draft=fallback_draft,
        faithfulness_threshold=FAITHFULNESS_THRESHOLD,
        gen_mode=gen_mode,
    )

    # Step 9c: Extract read-only In-Chat Order Action Proposal (HITL Quick Approval)
    if gen_mode == "blocked_safety_envelope":
        effective_base_guidance = AGENT_GUIDANCE["safety_envelope_blocked"]
    elif gen_mode == "grounding_warning":
        effective_base_guidance = AGENT_GUIDANCE["safety_grounding_warning"]
    else:
        effective_base_guidance = prep["agent_guidance"]
    pending_action, agent_guidance_with_action = build_pending_order_action_and_guidance(
        customer_query=customer_query,
        effective_intent=effective_intent,
        order_data=order_data,
        customer_id=customer_id,
        session_id=session_id,
        interaction_id=interaction_id,
        unauthorized_order_reason=unauthorized_order_reason,
        base_guidance=effective_base_guidance,
    )
    if guard.is_hard_fail:
        pending_action = None
        if gen_mode != "blocked_safety_envelope":
            agent_guidance_with_action = guard.reason
    if pending_action:
        background_tasks.add_task(telemetry_client.propose_order_action, pending_action)

    components_used = build_components_used(
        prep=prep,
        guard=guard,
        active_openai_model=OPENAI_MODEL,
        gen_mode=gen_mode,
        source_mode=getattr(raw_draft, "mode", None),
    )

    # Step 10: Background Tasks (Non-blocking async memory & audit persistence)
    background_tasks.add_task(
        MemoryWorker.update_memory_task,
        session_id=session_id,
        customer_query=customer_query,
        agent_response=agent_draft,
        intent=effective_intent,
        confidence=effective_conf,
        new_facts=new_facts,
        order_data=order_data,
        is_live_chat=state.is_live_chat,
    )

    latency_ms = int((time.perf_counter() - start_time) * 1000)
    audit_payload = build_audit_log_payload(
        interaction_id=interaction_id,
        customer_query=customer_query,
        effective_intent=effective_intent,
        effective_conf=effective_conf,
        guard=guard,
        citations=citations,
        final_draft=agent_draft,
        latency_ms=latency_ms,
        model_name=final_intent_resp.model_name,
        generation_mode=gen_mode,
        components_used=components_used,
        rewritten_query=prep.get("rewritten_query"),
        dialogue_context=prep.get("dialogue_context"),
        input_type=prep.get("input_type"),
    )
    background_tasks.add_task(telemetry_client.record_audit_log, audit_payload)

    # Format session turns for UI inspector
    ui_turns = [
        {"turn_id": t.turn_id, "user": t.customer_query, "agent": t.agent_response}
        for t in turn_buffer.get_recent_turns(state.turns)
    ]

    retrieval_status = compute_retrieval_status(citations, effective_intent, has_expired_policy)

    gateway_resp = GatewayResponse(
        interaction_id=interaction_id,
        customer_acknowledgement=customer_ack,
        draft_text=agent_draft,
        guardrail=guard,
        intent=final_intent_resp,
        citations=citations,
        agent_guidance=agent_guidance_with_action,
        retrieval_status=retrieval_status,
        session_turns=ui_turns,
        components_used=components_used,
        rewritten_query=prep["rewritten_query"],
        active_facts=state.facts,
        input_type=prep["input_type"],
        order_data=order_data,
        is_live_chat=state.is_live_chat,
        pending_action=pending_action,
        generation_mode=gen_mode or "not_generated",
    )
    persisted_dict = gateway_resp.model_dump()
    persisted_dict["customer_question"] = customer_query
    persist_copilot_draft_safe(
        state_store=state_store,
        session_id=session_id,
        final_draft=agent_draft,
        persisted_dict=persisted_dict,
        interaction_id=interaction_id,
        customer_query=customer_query,
        context_label="chat",
    )
    return gateway_resp


@app.post("/api/v1/conversation/chat_stream")
async def process_chat_turn_stream(request: QueryRequest, raw_request: Request):
    """Streaming dialogue execution with Server-Sent Events (SSE) and concurrent preprocessing."""
    if is_fault_active("conversation_service_down"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Runtime fault active: conversation_service_down",
        )
    start_time = time.perf_counter()
    interaction_id = str(uuid.uuid4())
    customer_query = request.query.strip()
    session_id = request.session_id
    state = _get_scoped_session(request)
    customer_id = state.customer_id

    # Step 1: Early Scoped Order Lookup & Cross-Customer IDOR Guard
    order_data, unauthorized_order_reason, multi_order_context = await _resolve_scoped_order_and_guard(
        customer_query, state, customer_id
    )

    # Concurrent Preprocessing Pipeline
    prep = await execute_dialogue_preprocessing(
        customer_query,
        state,
        order_data,
        unauthorized_order_reason=unauthorized_order_reason,
        has_multi_order_context=bool(multi_order_context),
    )
    stream_pending_action, stream_guidance = build_pending_order_action_and_guidance(
        customer_query=customer_query,
        effective_intent=prep["effective_intent"],
        order_data=order_data,
        customer_id=customer_id,
        session_id=session_id,
        interaction_id=interaction_id,
        unauthorized_order_reason=unauthorized_order_reason,
        base_guidance=prep["agent_guidance"],
    )
    async def sse_event_generator():
        initial_components = build_components_used(
            prep=prep,
            guard=prep["guard"],
            active_openai_model=OPENAI_MODEL,
            gen_mode="awaiting_safety_check" if prep["guard"].allow_llm else prep["gen_mode"],
        )
        # Event 1: Immediate Metadata Event
        meta_payload = {
            "type": "meta",
            "interaction_id": interaction_id,
            "session_id": session_id,
            "is_live_chat": state.is_live_chat,
            "customer_acknowledgement": prep["customer_ack"],
            "intent": prep["final_intent_resp"].model_dump(),
            "confidence": prep["effective_conf"],
            "input_type": prep["input_type"],
            "rewritten_query": prep["rewritten_query"],
            "order_data": order_data,
            "guardrail_result": prep["guard"].model_dump(),
            "citations": [c.model_dump() for c in prep["citations"]],
            "agent_guidance": stream_guidance,
            "pending_action": None,
            "dynamic_components": initial_components,
        }
        yield f"event: meta\ndata: {json.dumps(meta_payload, ensure_ascii=False)}\n\n"

        # Buffer the complete draft before publishing any customer-facing token.
        guard = prep["guard"]
        fallback_draft = prep["suggested_macro"] or prep["draft_fallback"] or SAFE_ESCALATION_DRAFT
        raw_draft, mode = fallback_draft, prep["gen_mode"]
        source_mode: Optional[str] = None
        if guard.allow_llm:
            current_context_summary = state.context_summary or ContextSummaryManager.build_summary(state, order_data)
            recent_turns_ctx = turn_buffer.format_as_context(state.turns)
            stream_chunks: List[str] = []
            try:
                async for token in CopilotDraftEngine.generate_draft_stream(
                    user_query=prep["effective_query_for_rag"],
                    intent=prep["effective_intent"],
                    facts=state.facts,
                    order_data=order_data,
                    context_summary=current_context_summary,
                    recent_turns_text=recent_turns_ctx,
                    citations=prep["citations"],
                    is_live_chat=state.is_live_chat,
                    multi_order_context=multi_order_context,
                ):
                    if await raw_request.is_disconnected():
                        return
                    if token:
                        stream_chunks.append(str(token))
                        chunk_mode = getattr(token, "mode", None)
                        if chunk_mode:
                            source_mode = chunk_mode
                raw_draft = "".join(stream_chunks)
                mode = source_mode or "unattributed_draft"
            except Exception as stream_err:
                print(f"[ConversationService] Streaming draft error: {stream_err}")
                guard = GuardrailResult(allow_llm=False, action_type="ESCALATE_HUMAN", reason="Dịch vụ soạn nháp tạm gián đoạn.")
                raw_draft, mode = SAFE_ESCALATION_DRAFT, "blocked_generation_error"

        final_draft, guard, final_gen_mode = finalize_draft_with_safety(
            customer_query=customer_query,
            raw_draft=raw_draft,
            guard=guard,
            order_data=order_data,
            multi_order_context=multi_order_context,
            citations=prep["citations"],
            fallback_draft=fallback_draft,
            faithfulness_threshold=FAITHFULNESS_THRESHOLD,
            gen_mode=mode,
        )
        if await raw_request.is_disconnected():
            return
        token_payload = {"type": "token", "delta": final_draft}
        yield f"event: token\ndata: {json.dumps(token_payload, ensure_ascii=False)}\n\n"
        # Yield control so ASGI disconnect signals arrive before side-effects/persistence run.
        await asyncio.sleep(0)
        if await raw_request.is_disconnected():
            return

        final_components_used = build_components_used(
            prep=prep,
            guard=guard,
            active_openai_model=OPENAI_MODEL,
            gen_mode=final_gen_mode,
            source_mode=source_mode,
        )
        if final_gen_mode == "blocked_safety_envelope":
            final_stream_guidance = AGENT_GUIDANCE["safety_envelope_blocked"]
        elif final_gen_mode == "grounding_warning":
            final_stream_guidance = AGENT_GUIDANCE["safety_grounding_warning"]
        elif guard.is_hard_fail:
            final_stream_guidance = guard.reason
        else:
            final_stream_guidance = stream_guidance
        safe_pending_action = None if guard.is_hard_fail else stream_pending_action
        if safe_pending_action:
            asyncio.create_task(telemetry_client.propose_order_action(safe_pending_action))
        retrieval_status = compute_retrieval_status(
            prep["citations"], prep["effective_intent"], prep["has_expired_policy"]
        )
        latency_ms = int((time.perf_counter() - start_time) * 1000)

        # Persist Copilot draft & response metadata in SQLite so Staff & Customer views are synced
        persisted_copilot_resp = {
            "interaction_id": interaction_id,
            "session_id": session_id,
            "is_live_chat": state.is_live_chat,
            "customer_question": customer_query,
            "customer_acknowledgement": prep["customer_ack"],
            "draft_text": final_draft,
            "guardrail": guard.model_dump(),
            "intent": prep["final_intent_resp"].model_dump(),
            "citations": [c.model_dump() for c in prep["citations"]],
            "agent_guidance": final_stream_guidance,
            "retrieval_status": retrieval_status,
            "order_data": order_data,
            "pending_action": safe_pending_action.model_dump() if safe_pending_action else None,
            "components_used": final_components_used,
            "generation_mode": final_gen_mode or "not_generated",
            "rewritten_query": prep["rewritten_query"],
            "input_type": prep["input_type"],
            "latency_ms": latency_ms,
        }
        persist_copilot_draft_safe(
            state_store=state_store,
            session_id=session_id,
            final_draft=final_draft,
            persisted_dict=persisted_copilot_resp,
            interaction_id=interaction_id,
            customer_query=customer_query,
            context_label="stream",
        )

        # Memory & Telemetry Persistence (async task in background)
        asyncio.create_task(
            MemoryWorker.update_memory_task(
                session_id=session_id,
                customer_query=customer_query,
                agent_response=final_draft,
                intent=prep["effective_intent"],
                confidence=prep["effective_conf"],
                new_facts=prep["new_facts"],
                order_data=order_data,
                is_live_chat=state.is_live_chat,
            )
        )
        audit_payload = build_audit_log_payload(
            interaction_id=interaction_id,
            customer_query=customer_query,
            effective_intent=prep["effective_intent"],
            effective_conf=prep["effective_conf"],
            guard=guard,
            citations=prep["citations"],
            final_draft=final_draft,
            latency_ms=latency_ms,
            model_name=prep["final_intent_resp"].model_name,
            generation_mode=final_gen_mode,
            components_used=final_components_used,
            rewritten_query=prep.get("rewritten_query"),
            dialogue_context=prep.get("dialogue_context"),
            input_type=prep.get("input_type"),
        )
        asyncio.create_task(telemetry_client.record_audit_log(audit_payload))

        # Event N+1: Final Done Event
        done_payload = {
            "type": "done",
            "interaction_id": interaction_id,
            "is_live_chat": state.is_live_chat,
            "draft_text": final_draft,
            "guardrail_result": guard.model_dump(),
            "guardrail": guard.model_dump(),
            "agent_guidance": final_stream_guidance,
            "components_used": final_components_used,
            "generation_mode": final_gen_mode or "not_generated",
            "pending_action": safe_pending_action.model_dump() if safe_pending_action else None,
            "latency_ms": int((time.perf_counter() - start_time) * 1000),
        }
        yield f"event: done\ndata: {json.dumps(done_payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        sse_event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/v1/conversation/handover")
async def toggle_live_chat_handover(
    session_id: Optional[str] = None,
    enable_live_chat: Optional[bool] = None,
    payload: Optional[Dict[str, Any]] = Body(default=None),
):
    body = payload if isinstance(payload, dict) else {}
    target_session_id = session_id or body.get("session_id")
    if not target_session_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="session_id is required")

    if enable_live_chat is not None:
        live_flag = enable_live_chat
    elif "enable_live_chat" in body:
        live_flag = bool(body["enable_live_chat"])
    elif "is_live_chat" in body:
        live_flag = bool(body["is_live_chat"])
    else:
        live_flag = True

    state = state_store.get_or_create(target_session_id)
    state.is_live_chat = live_flag
    state_store.save(state)
    return {
        "session_id": target_session_id,
        "is_live_chat": state.is_live_chat,
        "agent_id": body.get("agent_id"),
    }


if __name__ == "__main__":
    import uvicorn
    from services.conversation_service.src.config import PORT
    uvicorn.run("services.conversation_service.src.main:app", host="0.0.0.0", port=PORT, reload=False)

