"""Unified turn post-processing & safety finalization for /chat and /chat_stream.

Ensures identical header cleanup, grounding order assembly (including
computed_summary), runtime safety evaluation, pending order action proposal,
dynamic component labeling, draft queue persistence, and audit log payloads.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

from contracts.order_actions import extract_order_action_proposal
from contracts.safety import clean_draft_header
from contracts.schemas import (
    AuditLogCreate,
    GuardrailResult,
    OrderActionProposal,
    RetrievedDocument,
)
from services.conversation_service.src.policies.safety_guard import (
    evaluate_runtime_safety_envelope,
)

SAFE_ESCALATION_DRAFT = (
    "Dạ em chào anh/chị, em đã tiếp nhận yêu cầu của mình. "
    "Em đang phối hợp với bộ phận kiểm soát đơn hàng để kiểm tra hồ sơ và xử lý chính xác nhất cho anh/chị nhé ạ."
)


def build_grounding_order_data(
    order_data: Optional[Dict[str, Any]],
    multi_order_context: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Build order grounding payload, preserving both candidates and computed_summary."""
    if order_data:
        return order_data
    if multi_order_context:
        return {
            "candidates": multi_order_context.get("candidates", []),
            "computed_summary": multi_order_context.get("computed_summary") or {},
        }
    return None


def build_pending_order_action_and_guidance(
    customer_query: str,
    effective_intent: str,
    order_data: Optional[Dict[str, Any]],
    customer_id: str,
    session_id: str,
    interaction_id: str,
    unauthorized_order_reason: Optional[str],
    base_guidance: Optional[str],
) -> Tuple[Optional[OrderActionProposal], Optional[str]]:
    """Extract read-only OrderActionProposal and append staff quick-approval guidance."""
    guidance = base_guidance
    if unauthorized_order_reason or not order_data:
        return None, guidance

    pending_action = extract_order_action_proposal(
        customer_query=customer_query,
        intent=effective_intent,
        order_data=order_data,
        customer_id=customer_id,
        session_id=session_id,
        interaction_id=interaction_id,
    )
    if pending_action:
        if not pending_action.eligible and pending_action.ineligibility_reason:
            extra_note = (
                f"⚠️ ĐỀ XUẤT THAO TÁC ĐƠN ({pending_action.action_type}): "
                f"Không đủ điều kiện — {pending_action.ineligibility_reason}"
            )
        else:
            extra_note = (
                f"⚡ ĐỀ XUẤT THAO TÁC ĐƠN ({pending_action.action_type}) CHO #{pending_action.order_id}: "
                "Chờ nhân viên duyệt nhanh (chưa sửa DB)."
            )
        guidance = f"{guidance}\n{extra_note}" if guidance else extra_note
    return pending_action, guidance


def build_components_used(
    prep: Dict[str, Any],
    guard: GuardrailResult,
    active_openai_model: str,
    gen_mode: Optional[str] = None,
    source_mode: Optional[str] = None,
) -> Dict[str, str]:
    """Produce accurate dynamic component labels using live OPENAI_MODEL configuration."""
    resolved_model = os.getenv("OPENAI_MODEL", active_openai_model)
    effective_gen_mode = gen_mode if gen_mode is not None else prep.get("gen_mode")
    if effective_gen_mode == "openai_compatible" or source_mode == "openai_compatible":
        draft_label = f"LLM Draft Engine ({resolved_model})"
    elif effective_gen_mode in {"awaiting_safety_check", "proceed_to_llm", "multi_order_disambiguation"}:
        draft_label = "Chờ kết quả soạn nháp và hậu kiểm"
    elif effective_gen_mode == "unattributed_draft":
        draft_label = "Không xác định nguồn bản nháp"
    else:
        draft_label = "Template CSKH & Macro An toàn"
    if effective_gen_mode == "awaiting_safety_check":
        safety_label = "Đang chờ hậu kiểm bản nháp"
    elif not guard.allow_llm:
        safety_label = f"Can thiệp An toàn Guardrail: {guard.action_type}"
    elif effective_gen_mode == "grounding_warning" or guard.hallucination_detected or guard.violations:
        safety_label = "Cảnh báo Đối chiếu Thông tin (Giữ nháp cho nhân viên)"
    else:
        safety_label = "Bản nháp đã qua hậu kiểm"
    return {
        "intent_classifier": prep["intent_model_label"],
        "query_rewriter": prep["rewriter_label"],
        "retrieval_engine": prep["rag_label"],
        "draft_engine": draft_label,
        "draft_backend": source_mode or "not_run",
        "safety_envelope": safety_label,
    }


def finalize_draft_with_safety(
    customer_query: str,
    raw_draft: str,
    guard: GuardrailResult,
    order_data: Optional[Dict[str, Any]],
    multi_order_context: Optional[Dict[str, Any]],
    citations: List[RetrievedDocument],
    fallback_draft: str,
    faithfulness_threshold: float,
    gen_mode: Optional[str] = None,
) -> Tuple[str, GuardrailResult, Optional[str]]:
    """Normalize draft headers and run unified runtime safety envelope verification."""
    cleaned_draft = clean_draft_header(raw_draft or "").strip()
    if not cleaned_draft:
        cleaned_draft = fallback_draft

    if not guard.allow_llm:
        return cleaned_draft, guard, gen_mode

    grounding_order_data = build_grounding_order_data(order_data, multi_order_context)
    runtime_guard = evaluate_runtime_safety_envelope(
        customer_query=customer_query,
        draft_text=cleaned_draft,
        order_data=grounding_order_data,
        citations=citations,
        faithfulness_threshold=faithfulness_threshold,
    )
    if not runtime_guard.allow_llm:
        return SAFE_ESCALATION_DRAFT, runtime_guard, "blocked_safety_envelope"

    if runtime_guard.hallucination_detected or runtime_guard.violations:
        return cleaned_draft, runtime_guard, "grounding_warning"

    if runtime_guard.faithfulness_score is not None:
        updated_guard = guard.model_copy(
            update={
                "faithfulness_score": runtime_guard.faithfulness_score,
                "hallucination_detected": runtime_guard.hallucination_detected,
            }
        )
        return cleaned_draft, updated_guard, gen_mode

    return cleaned_draft, guard, gen_mode


def compute_retrieval_status(
    citations: List[RetrievedDocument],
    effective_intent: str,
    has_expired_policy: bool,
) -> str:
    """Compute standardized retrieval status for GatewayResponse & UI telemetry."""
    if has_expired_policy:
        return "INSUFFICIENT_EVIDENCE"
    if not citations and effective_intent not in ("chitchat_greeting", "chitchat_farewell", "human_agent"):
        return "EMPTY_RETRIEVAL"
    return "SUFFICIENT"


def build_audit_log_payload(
    interaction_id: str,
    customer_query: str,
    effective_intent: str,
    effective_conf: float,
    guard: GuardrailResult,
    citations: List[RetrievedDocument],
    final_draft: str,
    latency_ms: int,
    model_name: Optional[str] = None,
    generation_mode: Optional[str] = None,
    components_used: Optional[Dict[str, str]] = None,
    rewritten_query: Optional[str] = None,
    dialogue_context: Optional[str] = None,
    input_type: Optional[str] = None,
) -> AuditLogCreate:
    """Create standardized AuditLogCreate payload for Telemetry Service."""
    return AuditLogCreate(
        interaction_id=interaction_id,
        customer_query=customer_query,
        predicted_intent=effective_intent,
        intent_confidence=effective_conf,
        guardrail_action=guard.action_type,
        retrieved_doc_ids=",".join(d.doc_id for d in citations),
        raw_draft_text=final_draft,
        latency_ms=latency_ms,
        model_name=model_name,
        generation_mode=generation_mode,
        rewritten_query=rewritten_query,
        dialogue_context=dialogue_context,
        input_type=input_type,
        components_used=components_used or {},
    )


def persist_copilot_draft_safe(
    state_store: Any,
    session_id: str,
    final_draft: str,
    persisted_dict: Dict[str, Any],
    interaction_id: str,
    customer_query: str,
    context_label: str = "chat",
) -> None:
    """Persist draft & metadata to SQLite FIFO draft queue without crashing the turn."""
    try:
        state_store.set_copilot_draft(
            session_id,
            final_draft,
            persisted_dict,
            interaction_id=interaction_id,
            customer_question=customer_query,
        )
    except Exception as exc:
        print(f"[ConversationService] {context_label} set_copilot_draft error: {exc}")
