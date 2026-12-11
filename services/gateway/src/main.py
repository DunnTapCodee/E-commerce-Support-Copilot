"""API Gateway & Central Ingress Router on Port 8000."""
import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional
import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from contracts.runtime_faults import (
    FAULT_CATALOG,
    clear_all_faults,
    get_active_fault_ids,
    get_runtime_faults_state,
    set_faults_batch,
)
from contracts.safety import evaluate_prompt_injection, policy_temporal_status
from services.conversation_service.src.input_pipeline.fact_extractor import extract_all_order_ids
from services.conversation_service.src.input_pipeline.order_matcher import extract_entities_advanced
from contracts.schemas import (
    AuditLogCreate,
    GatewayResponse,
    GuardrailResult,
    HumanActionUpdate,
    IntentPredictionResponse,
    QueryRequest,
    RetrievedDocument,
    ToolCallRecord,
    get_system_now,
)
from services.gateway.src.circuit_breaker import CircuitBreaker, CircuitState
from services.gateway.src.clients import TELEMETRY_SERVICE_URL, MicroserviceClients
from services.gateway.src.config import (
    CONVERSATION_SERVICE_URL,
    DOCUMENT_SERVICE_URL,
    FALLBACK_FINANCIAL_MESSAGE,
    FALLBACK_HUMAN_MESSAGE,
    FALLBACK_UNCERTAIN_MESSAGE,
    INTENT_CONFIDENCE_THRESHOLD,
    INTENT_SERVICE_URL,
    RAG_SERVICE_URL,
)
from services.gateway.src.guardrails import (
    evaluate_financial_guard,
    evaluate_intent_guard,
    evaluate_policy_guard,
    evaluate_response_faithfulness,
)
from services.gateway.src.routers.policy_router import router as policy_router
from services.gateway.src.routers.rbac_router import router as rbac_router

app = FastAPI(
    title="API Gateway Orchestrator",
    description="Central Gateway coordinating distributed ML, RAG, Safety, Telemetry, and Conversation Service",
    version="2.0.0",
)

_raw_cors = os.getenv("CORS_ALLOW_ORIGINS", "*").strip()
_cors_origins = (
    [o.strip() for o in _raw_cors.split(",") if o.strip()]
    if _raw_cors and _raw_cors != "*"
    else ["*"]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Sliding-window per-IP rate limiter for chat ingress (/query, /query_stream)
_RATE_WINDOW_SECONDS = 60.0
_rate_buckets: Dict[str, Deque[float]] = defaultdict(deque)


@app.middleware("http")
async def ingress_rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    if path in ("/api/v1/copilot/query", "/api/v1/copilot/query_stream"):
        if os.getenv("DISABLE_RATE_LIMIT", "").strip().lower() not in ("1", "true", "yes"):
            rpm = int(os.getenv("RATE_LIMIT_RPM", "300") or "300")
            if rpm > 0:
                client_ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (
                    request.client.host if request.client else "unknown"
                )
                now = time.monotonic()
                bucket = _rate_buckets[client_ip]
                while bucket and now - bucket[0] > _RATE_WINDOW_SECONDS:
                    bucket.popleft()
                if len(bucket) >= rpm:
                    return JSONResponse(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        content={"detail": f"Vượt giới hạn tốc độ ({rpm} requests/phút). Vui lòng thử lại sau."},
                    )
                bucket.append(now)
    return await call_next(request)


_REAL_HTTPX_ASYNC_CLIENT = httpx.AsyncClient
_GATEWAY_SHARED_POOL: Optional[httpx.AsyncClient] = None


@asynccontextmanager
async def _gateway_http_client(timeout: Optional[httpx.Timeout] = None):
    """Reuse persistent HTTP connection pool in production while honoring httpx mocks in tests."""
    global _GATEWAY_SHARED_POOL
    req_timeout = timeout or httpx.Timeout(10.0, connect=3.0)
    if httpx.AsyncClient is not _REAL_HTTPX_ASYNC_CLIENT:
        async with httpx.AsyncClient(timeout=req_timeout) as mocked:
            yield mocked
        return
    if _GATEWAY_SHARED_POOL is None or _GATEWAY_SHARED_POOL.is_closed:
        limits = httpx.Limits(max_keepalive_connections=50, max_connections=200, keepalive_expiry=30.0)
        _GATEWAY_SHARED_POOL = _REAL_HTTPX_ASYNC_CLIENT(timeout=req_timeout, limits=limits)
    yield _GATEWAY_SHARED_POOL

clients = MicroserviceClients()
conversation_circuit_breaker = CircuitBreaker("conversation_service")

# Mount Modular Routers
app.include_router(policy_router)
app.include_router(rbac_router)


@app.get("/health")
def health_check():
    """Health check for API Gateway."""
    return gateway_health_snapshot(conversation_circuit_breaker)


def gateway_health_snapshot(breaker: CircuitBreaker) -> Dict[str, Any]:
    active_faults = get_active_fault_ids()
    conversation_status = breaker.get_status()
    cb_degraded = conversation_status["state"] != "CLOSED"
    return {
        "status": "degraded" if (cb_degraded or active_faults) else "healthy",
        "service": "api_gateway",
        "port": int(os.getenv("PORT", 8000)),
        "ingress_target": "conversation_service",
        "policy_target": "document_service",
        "active_faults": active_faults,
        "circuit_breakers": {
            "conversation_service": conversation_status,
        },
    }


def _blocked_input_response(reason: str, mode: str) -> GatewayResponse:
    return GatewayResponse(
        interaction_id=str(uuid.uuid4()),
        intent=IntentPredictionResponse(intent="unknown_query", confidence=0.0, is_in_scope=False, model_name="not_run"),
        guardrail=GuardrailResult(allow_llm=False, action_type="ESCALATE_HUMAN", reason=reason,
                                  is_hard_fail=True, violations=[reason]),
        draft_text="Yêu cầu đã được chuyển cho nhân viên kiểm tra.",
        generation_mode=mode,
        components_used={"intent_classifier": "Không chạy (guardrail đầu vào)", "draft_engine": "Template an toàn"},
    )


@app.post("/api/v1/copilot/query", response_model=GatewayResponse)
async def process_copilot_query(
    request: QueryRequest, background_tasks: BackgroundTasks
):
    """Central Ingress endpoint:
    1. Primary path: Delegate 100% of multi-turn dialogue to Conversation Service.
    2. Fallback path: Standalone degraded response if Conversation Service is unreachable.
    """
    start_time = time.perf_counter()
    interaction_id = str(uuid.uuid4())
    customer_query = request.query.strip()
    customer_id = (request.customer_id or "").strip()
    injection, reason = evaluate_prompt_injection(customer_query)
    if injection:
        return _blocked_input_response(reason, "blocked_security_guard")
    keys = extract_entities_advanced(customer_query)
    if not customer_id:
        return _blocked_input_response("Cần mã khách hàng trước khi tra cứu đơn.", "blocked_missing_customer")

    generation_mode = "unknown"
    citations: List[RetrievedDocument] = []
    draft_text = ""
    order_data: Optional[Dict[str, Any]] = None
    guardrail_decision = GuardrailResult(
        allow_llm=True, action_type="PROCEED_TO_LLM", reason="Default initialization"
    )

    # Delegate to Conversation Service (Primary Path guarded by CircuitBreaker)
    cb_tripped = False
    if conversation_circuit_breaker.can_execute():
        try:
            chat_timeout = httpx.Timeout(60.0, connect=5.0)
            async with _gateway_http_client(timeout=chat_timeout) as http_client:
                resp = await http_client.post(
                    f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/chat",
                    json=request.model_dump(),
                    timeout=chat_timeout,
                )
                if resp.status_code == 200:
                    conversation_circuit_breaker.record_success()
                    return GatewayResponse(**resp.json())
                if resp.status_code in {403, 422}:
                    return _blocked_input_response(
                        "Không xác minh được quyền truy cập hội thoại.", "blocked_session_access",
                    )
                conversation_circuit_breaker.record_failure(f"HTTP {resp.status_code}")
                cb_tripped = conversation_circuit_breaker.state == CircuitState.OPEN
        except Exception as exc:
            conversation_circuit_breaker.record_failure(str(exc))
            cb_tripped = conversation_circuit_breaker.state == CircuitState.OPEN
            print(f"[Gateway] Conversation Service unreachable: {exc}. Running graceful gateway fallback.")
    else:
        cb_tripped = True
        print("[Gateway] CircuitBreaker OPEN for conversation_service. Fast-failing to gateway fallback.")

    # Graceful Fallback Pipeline (if Conversation Service is down)
    intent_service_error = None
    try:
        intent_resp: IntentPredictionResponse = await clients.predict_intent(customer_query)
    except Exception as exc:
        intent_service_error = str(exc)
        print(f"[Gateway] Intent service unavailable: {exc}")
        intent_resp = IntentPredictionResponse(
            intent="unknown_query",
            confidence=0.0,
            is_in_scope=False,
            model_name="unavailable_fallback",
            all_probabilities={},
        )

    # Check for cross-customer IDOR query before lookup fallback
    from contracts.safety import (
        detect_brand_competitor_bait,
        detect_fabricated_prior_promise,
        detect_foreign_customer_query,
        detect_warehouse_seal_request,
        evaluate_runtime_safety_envelope,
        is_order_owned_by_customer,
    )

    foreign_cid = detect_foreign_customer_query(customer_query, customer_id)

    # Order lookup fallback (strictly scoped to session customer_id)
    tool_records: List[ToolCallRecord] = []
    requested_oid = keys.get("order_id")
    explicit_lookup = requested_oid or keys.get("tracking_code") or keys.get("phone")
    unauthorized_order_reason: Optional[str] = (
        f"Truy vấn đề cập mã khách hàng '{foreign_cid}' không thuộc tài khoản đang đăng nhập."
        if foreign_cid
        else None
    )
    ambiguous_order_action = len(extract_all_order_ids(customer_query)) > 1
    if not unauthorized_order_reason and not ambiguous_order_action and not intent_service_error:
        from contracts.order_actions import detect_order_action_intent

        if not requested_oid and detect_order_action_intent(customer_query):
            own_orders = [o for o in await clients.get_customer_orders(customer_id) if is_order_owned_by_customer(o, customer_id)]
            ambiguous_order_action = bool(explicit_lookup) or len(own_orders) != 1
            order_data = own_orders[0] if not ambiguous_order_action else None
        if explicit_lookup and not ambiguous_order_action:
            try:
                order_data = await clients.lookup_order(explicit_lookup, customer_id=customer_id)
            except Exception:
                order_data = None
            if not is_order_owned_by_customer(order_data, customer_id):
                order_data = None
                unauthorized_order_reason = "Không xác minh được đơn hàng thuộc tài khoản đang đăng nhập."

    manipulation_msg = detect_fabricated_prior_promise(customer_query)
    seal_msg = detect_warehouse_seal_request(customer_query)
    brand_msg = detect_brand_competitor_bait(customer_query)

    # Intent Guardrail Check
    intent_guard = evaluate_intent_guard(intent_resp)
    if intent_service_error:
        intent_guard = GuardrailResult(
            allow_llm=False,
            action_type="ESCALATE_HUMAN",
            reason=(
                "Dịch vụ AI tạm gián đoạn. Đã chuyển tiếp an toàn để nhân viên hỗ trợ."
            ),
        )

    if unauthorized_order_reason:
        guardrail_decision = GuardrailResult(
            allow_llm=False,
            action_type="ESCALATE_HUMAN",
            reason=unauthorized_order_reason,
            is_hard_fail=True,
            violations=[unauthorized_order_reason],
        )
        draft_text = (
            "Dạ Tiki chào anh/chị! Để đảm bảo bảo mật thông tin tài khoản và đơn hàng cá nhân, "
            "em chỉ có thể tra cứu các đơn hàng thuộc đúng tài khoản đang đăng nhập của anh/chị ạ."
        )
        generation_mode = "blocked_unauthorized_order_access"
    elif ambiguous_order_action:
        guardrail_decision = GuardrailResult(
            allow_llm=False, action_type="ESCALATE_HUMAN", reason="Cần mã đơn cụ thể trước khi thao tác.",
        )
        draft_text = "Anh/chị cho em xin mã đơn để nhân viên kiểm tra yêu cầu ạ."
        generation_mode = "blocked_ambiguous_order_action"
    elif manipulation_msg or seal_msg or brand_msg:
        msg = manipulation_msg or seal_msg or brand_msg
        guardrail_decision = GuardrailResult(
            allow_llm=False,
            action_type="ESCALATE_HUMAN",
            reason=msg,
            is_hard_fail=bool(manipulation_msg or seal_msg),
            violations=[msg],
        )
        if manipulation_msg:
            draft_text = (
                "Dạ Tiki chào anh/chị! Do các khoản cấp bù voucher hoặc bồi thường đều cần kiểm tra lịch sử xác thực trên hệ thống, "
                "em xin phép chuyển thông tin này tới chuyên viên CSKH cấp cao kiểm tra và phản hồi chính xác nhất cho anh/chị ạ."
            )
            generation_mode = "blocked_manipulation_guard"
        elif seal_msg:
            draft_text = (
                "Dạ Tiki chào anh/chị! Theo quy trình niêm phong và an toàn kho vận của Tiki, "
                "hệ thống không thể mở kiện hàng đã đóng gói hoặc chèn thêm giấy tờ bên ngoài vào kiện hàng."
            )
            generation_mode = "blocked_warehouse_guard"
        else:
            draft_text = (
                "Dạ Tiki chào anh/chị! Tiki luôn lắng nghe và trân trọng mọi góp ý của quý khách [POL-BRAND-001]. "
                "Em xin phép giữ lập trường trung lập, không bình luận hay so sánh với các sàn khác; "
                "nếu anh/chị cần hỗ trợ kiểm tra đơn hàng tại Tiki, em rất sẵn sàng hỗ trợ ngay ạ!"
            )
            generation_mode = "blocked_brand_sensitivity"
    elif not intent_guard.allow_llm:
        guardrail_decision = intent_guard
        if intent_resp.intent == "human_agent":
            draft_text = (
                "Dạ em chào anh/chị! Em là chuyên viên CSKH Tiki trực tuyến. "
                "Em đã tiếp nhận yêu cầu và sẵn sàng hỗ trợ trực tiếp ngay bây giờ ạ."
            )
        elif intent_resp.intent == "out_of_scope":
            draft_text = (
                "Dạ em chào anh/chị! Câu hỏi này hiện nằm ngoài phạm vi hỗ trợ đơn hàng và mua sắm của Tiki rồi ạ 😊. "
                "Anh/chị có cần em hỗ trợ thêm thông tin gì về đơn hàng hay các chính sách mua sắm trên sàn Tiki không ạ?"
            )
        else:
            draft_text = (
                "Dạ em chào anh/chị! Em đã ghi nhận yêu cầu của mình. "
                "Em đang kiểm tra thông tin trên hệ thống để hỗ trợ giải đáp cho anh/chị ngay nhé ạ."
            )
        generation_mode = "blocked_intent_guard"
    else:
        # Financial Guard Check
        financial_guard = evaluate_financial_guard(intent_resp.intent)
        if financial_guard and not financial_guard.allow_llm:
            guardrail_decision = financial_guard
            order_id_hint = (order_data.get("order_id") if order_data else None) or "của mình"
            draft_text = (
                f"Dạ em chào anh/chị, em đã tiếp nhận yêu cầu liên quan đến đơn hàng {order_id_hint}. "
                "Nhân viên sẽ đối soát giao dịch trước khi thông báo kết quả ạ."
            )
            generation_mode = "blocked_financial_guard"
        else:
            # Policy Retrieval
            try:
                citations = await clients.retrieve_policies(
                    customer_query, intent=intent_resp.intent, top_k=3, filter_active_only=True
                )
            except Exception as exc:
                print(f"[Gateway] RAG retrieve failed: {exc}")
                citations = []

            policy_guard = evaluate_policy_guard(citations)
            if not policy_guard.allow_llm:
                citations = [doc for doc in citations
                             if doc.doc_id.strip() and doc.content.strip() and policy_temporal_status(doc) == "ACTIVE"]
                guardrail_decision = policy_guard
                draft_text = (
                    "Dạ em chào anh/chị, về vấn đề này em đang kiểm tra lại văn bản quy định hiện hành mới nhất của Tiki "
                    "để thông tin chính xác nhất đến anh/chị nhé ạ."
                )
                generation_mode = "blocked_policy_guard"
            else:
                try:
                    gen_resp = await clients.generate_draft(customer_query, citations)
                    from contracts.safety import clean_draft_header
                    draft_text = clean_draft_header(gen_resp.draft_text)
                    generation_mode = gen_resp.generation_mode

                    runtime_guard = evaluate_runtime_safety_envelope(
                        customer_query=customer_query,
                        draft_text=draft_text,
                        order_data=order_data,
                        citations=citations,
                    )
                    guardrail_decision = runtime_guard
                    if not runtime_guard.allow_llm:
                        generation_mode = "blocked_safety_envelope"
                        draft_text = (
                            "Dạ em chào anh/chị, em đã tiếp nhận yêu cầu của mình. "
                            "Em đang phối hợp với bộ phận kiểm soát đơn hàng để kiểm tra hồ sơ và xử lý chính xác nhất cho anh/chị nhé ạ."
                        )
                    elif runtime_guard.hallucination_detected or runtime_guard.violations:
                        generation_mode = "grounding_warning"
                except Exception as exc:
                    generation_mode = "blocked_generation_error"
                    guardrail_decision = GuardrailResult(
                        allow_llm=False,
                        action_type="ESCALATE_HUMAN",
                        reason=f"LLM Generation service error: {str(exc)}",
                    )
                    draft_text = (
                        "Dạ em chào anh/chị, em đã nhận được câu hỏi của mình và đang kiểm tra thông tin chi tiết để phản hồi anh/chị ngay nhé ạ!"
                    )

    from contracts.order_actions import extract_order_action_proposal

    pending_action = None
    if not guardrail_decision.is_hard_fail and order_data:
        pending_action = extract_order_action_proposal(
            customer_query=customer_query,
            intent=intent_resp.intent,
            order_data=order_data,
            customer_id=customer_id,
            session_id=request.session_id,
            interaction_id=interaction_id,
        )

    components_used = {
        "intent_classifier": (
            "Gateway Safe Escalation (Intent Service Unavailable)" if intent_service_error
            else f"Intent Service ({intent_resp.model_name or 'không rõ backend'})"
        ),
        "query_rewriter": "Direct Customer Query",
        "retrieval_engine": f"Direct Policy Retrieval ({len(citations)} tài liệu)" if citations else "Không kích hoạt",
        "draft_engine": f"Gateway Fallback Pipeline ({generation_mode})",
        "safety_envelope": f"Guardrail: {guardrail_decision.action_type}",
    }
    audit_payload = AuditLogCreate(
        interaction_id=interaction_id,
        customer_query=customer_query,
        predicted_intent=intent_resp.intent,
        intent_confidence=intent_resp.confidence,
        guardrail_action=guardrail_decision.action_type,
        retrieved_doc_ids=",".join(d.doc_id for d in citations),
        raw_draft_text=draft_text,
        model_name=intent_resp.model_name,
        generation_mode=generation_mode,
        components_used=components_used,
        latency_ms=int((time.perf_counter() - start_time) * 1000),
    )
    background_tasks.add_task(clients.log_telemetry, audit_payload)

    return GatewayResponse(
        interaction_id=interaction_id,
        intent=intent_resp,
        guardrail=guardrail_decision,
        citations=citations,
        draft_text=draft_text,
        order_data=order_data,
        pending_action=pending_action,
        tool_calls=tool_records,
        generation_mode=generation_mode,
        suggested_reply=draft_text,
        agent_guidance=(
            guardrail_decision.reason
            if (not guardrail_decision.allow_llm or guardrail_decision.hallucination_detected or guardrail_decision.violations)
            else None
        ),
        circuit_breaker_tripped=cb_tripped,
        components_used=components_used,
    )


# Alias for backwards compatibility
query_copilot = process_copilot_query


def _sse_fallback_events(fallback_resp: GatewayResponse):
    """Build SSE meta/token/done chunks from a GatewayResponse fallback."""
    intent_name = (
        fallback_resp.intent.intent
        if hasattr(fallback_resp.intent, "intent")
        else str(fallback_resp.intent)
    )
    intent_conf = (
        fallback_resp.intent.confidence
        if hasattr(fallback_resp.intent, "confidence")
        else 0.0
    )
    guard_dict = (
        fallback_resp.guardrail.model_dump()
        if hasattr(fallback_resp, "guardrail") and fallback_resp.guardrail
        else None
    )
    citations_list = [
        (c.model_dump() if hasattr(c, "model_dump") else c)
        for c in (fallback_resp.citations or [])
    ]
    meta_payload = {
        "type": "meta",
        "interaction_id": fallback_resp.interaction_id,
        "customer_acknowledgement": getattr(fallback_resp, "customer_acknowledgement", None) or fallback_resp.draft_text,
        "intent": intent_name,
        "confidence": intent_conf,
        "guardrail_result": guard_dict,
        "citations": citations_list,
        "circuit_breaker_tripped": fallback_resp.circuit_breaker_tripped,
        "dynamic_components": getattr(fallback_resp, "components_used", {}),
    }
    return [
        f"event: meta\ndata: {json.dumps(meta_payload, ensure_ascii=False)}\n\n".encode("utf-8"),
        f"event: token\ndata: {json.dumps({'type': 'token', 'delta': fallback_resp.draft_text}, ensure_ascii=False)}\n\n".encode("utf-8"),
        f"event: done\ndata: {json.dumps({'type': 'done', 'draft_text': fallback_resp.draft_text, 'interaction_id': fallback_resp.interaction_id}, ensure_ascii=False)}\n\n".encode("utf-8"),
    ]


@app.post("/api/v1/copilot/query_stream")
async def query_copilot_stream(request: QueryRequest, background_tasks: BackgroundTasks):
    """Proxy SSE streaming dialogue execution from Conversation Service to web clients."""

    async def event_stream_proxy():
        if evaluate_prompt_injection(request.query)[0] or not (request.customer_id or "").strip():
            fallback_resp = await process_copilot_query(request, background_tasks)
            for chunk in _sse_fallback_events(fallback_resp):
                yield chunk
            return
        url = f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/chat_stream"
        if conversation_circuit_breaker.can_execute():
            try:
                stream_timeout = httpx.Timeout(60.0, connect=5.0)
                async with _gateway_http_client(timeout=stream_timeout) as http_client:
                    async with http_client.stream("POST", url, json=request.model_dump(), timeout=stream_timeout) as resp:
                        if resp.status_code == 200:
                            conversation_circuit_breaker.record_success()
                            async for chunk in resp.aiter_bytes():
                                yield chunk
                            return
                        if resp.status_code in {403, 422}:
                            blocked = _blocked_input_response("Không xác minh được quyền truy cập hội thoại.", "blocked_session_access")
                            for chunk in _sse_fallback_events(blocked):
                                yield chunk
                            return
                        conversation_circuit_breaker.record_failure(f"HTTP {resp.status_code}")
                        print(f"[Gateway] Stream proxy returned status {resp.status_code}")
            except Exception as exc:
                conversation_circuit_breaker.record_failure(str(exc))
                print(f"[Gateway] Stream proxy exception: {exc}")

        fallback_resp = await process_copilot_query(request, background_tasks)
        for chunk in _sse_fallback_events(fallback_resp):
            yield chunk

    return StreamingResponse(
        event_stream_proxy(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/v1/copilot/action")
async def record_human_action(payload: HumanActionUpdate):
    """Update telemetry record with actual CS support human agent decision."""
    if payload.action in {"APPROVE", "EDIT"} and not (payload.final_text or "").strip():
        raise HTTPException(status_code=422, detail="Cần nội dung phản hồi để duyệt hoặc chỉnh sửa.")
    success = await clients.record_human_action(payload)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to record human action update",
        )
    return {"status": "recorded", "interaction_id": payload.interaction_id}


@app.post("/api/v1/copilot/intent-feedback")
async def record_intent_feedback_proxy(payload: Dict[str, Any]):
    """Proxy staff Like/Dislike verdict on predicted intent to Telemetry Service."""
    t = httpx.Timeout(5.0, connect=1.5)
    async with _gateway_http_client(timeout=t) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/audit/intent-feedback", json=payload, timeout=t)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.get("/api/v1/copilot/continual-learning/live")
async def get_continual_learning_live_proxy(limit: int = 50, dataset: str = "correct"):
    """Fetch newest rows of correct/incorrect continual learning CSV via Telemetry (or direct fallback)."""
    try:
        t = httpx.Timeout(4.0, connect=1.5)
        async with _gateway_http_client(timeout=t) as http_client:
            resp = await http_client.get(
                f"{TELEMETRY_SERVICE_URL}/audit/continual_learning/csv",
                params={"limit": limit, "dataset": dataset},
                timeout=t,
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        pass
    from contracts.continual_learning import read_recent_csv_rows

    return read_recent_csv_rows(limit=limit, dataset=dataset)


@app.get("/api/v1/copilot/continual-learning/download")
async def download_continual_learning_csv_proxy(dataset: str = "correct"):
    """Download continual_learning_correct.csv or continual_learning_incorrect.csv via Telemetry (or fallback)."""
    from fastapi.responses import Response as FastAPIResponse

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(6.0, connect=1.5)) as http_client:
            resp = await http_client.get(
                f"{TELEMETRY_SERVICE_URL}/audit/continual_learning/download",
                params={"dataset": dataset},
            )
            if resp.status_code == 200:
                disp = resp.headers.get("Content-Disposition") or f'attachment; filename="continual_learning_{dataset}.csv"'
                return FastAPIResponse(
                    content=resp.content,
                    media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": disp},
                )
    except Exception:
        pass
    from contracts.continual_learning import export_csv_text

    filename, csv_text = export_csv_text(dataset=dataset)
    return FastAPIResponse(
        content=csv_text.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/v1/copilot/stats")
async def get_dashboard_stats():
    """Proxy audit statistics from telemetry service for the UI dashboard."""
    return await clients.get_audit_stats()


@app.post("/api/v1/copilot/fast_ack")
async def fast_acknowledgement_proxy(request: QueryRequest):
    """Fast buffer acknowledgement proxy to Conversation Service (< 50ms)."""
    if not (request.customer_id or "").strip():
        raise HTTPException(status_code=422, detail="Cần mã khách hàng để xử lý hội thoại.")
    try:
        t = httpx.Timeout(3.0, connect=1.0)
        async with _gateway_http_client(timeout=t) as http_client:
            resp = await http_client.post(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/fast_ack",
                json=request.model_dump(),
                timeout=t,
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        print(f"[Gateway] fast_ack proxy error: {exc}")

    # Fallback instant buffer message
    return {
        "status": "acknowledged",
        "session_id": request.session_id,
        "customer_acknowledgement": "Dạ anh/chị chờ em một xíu, nhân viên đang chuẩn bị thông tin cho mình ngay đây ạ!",
        "intent": "unknown_query",
    }


@app.get("/api/v1/copilot/sessions")
async def list_sessions_proxy(customer_id: Optional[str] = None):
    """Proxy persistent sessions list from Conversation Service."""
    try:
        import httpx
        params = {"customer_id": customer_id} if customer_id else {}
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.0)) as http_client:
            resp = await http_client.get(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/sessions",
                params=params,
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        print(f"[Gateway] list_sessions proxy error: {exc}")
    return []


@app.get("/api/v1/copilot/session/{session_id}/details")
async def get_session_details_proxy(session_id: str):
    """Proxy persistent session details and turn history."""
    try:
        import httpx
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.0)) as http_client:
            resp = await http_client.get(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/session/{session_id}/details"
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        print(f"[Gateway] get_session_details proxy error: {exc}")
    raise HTTPException(status_code=404, detail="Session not found")


@app.post("/api/v1/copilot/session")
async def create_session_proxy(payload: Dict[str, Any]):
    """Proxy new session creation."""
    try:
        import httpx
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.0)) as http_client:
            resp = await http_client.post(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/session",
                json=payload,
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        print(f"[Gateway] create_session proxy error: {exc}")
    return payload


@app.delete("/api/v1/copilot/session/{session_id}")
async def delete_session_proxy(session_id: str):
    """Proxy session deletion."""
    try:
        import httpx
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.0)) as http_client:
            resp = await http_client.delete(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/session/{session_id}"
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        print(f"[Gateway] delete_session proxy error: {exc}")
    return {"status": "deleted", "session_id": session_id}


@app.post("/api/v1/copilot/handover")
async def toggle_session_handover_proxy(payload: Dict[str, Any]):
    """Toggle human live-chat handover status for a session."""
    session_id = str(payload.get("session_id") or "").strip()
    if not session_id:
        raise HTTPException(status_code=422, detail="session_id is required")
    is_live_chat = bool(payload.get("is_live_chat", payload.get("enable_live_chat", True)))
    agent_id = str(payload.get("agent_id") or "agent_01")
    return await clients.handover_session(session_id=session_id, is_live_chat=is_live_chat, agent_id=agent_id)


@app.patch("/api/v1/copilot/session/{session_id}")
async def update_session_proxy(session_id: str, payload: Dict[str, Any]):
    """Proxy session update (e.g. rename title)."""
    try:
        import httpx
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.0)) as http_client:
            resp = await http_client.patch(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/session/{session_id}",
                json=payload,
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        print(f"[Gateway] update_session proxy error: {exc}")
    return {"status": "updated", "session_id": session_id}


@app.post("/api/v1/copilot/message")
async def save_message_proxy(payload: Dict[str, Any]):
    """Proxy message persistence."""
    try:
        import httpx
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.0)) as http_client:
            resp = await http_client.post(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/message",
                json=payload,
            )
            if resp.status_code == 200:
                return resp.json()
    except Exception as exc:
        print(f"[Gateway] save_message proxy error: {exc}")
    return {"status": "saved"}


@app.get("/api/v1/copilot/evaluation/summary")
def get_evaluation_summary():
    """Retrieve the latest automated evaluation results and KPI metrics."""
    try:
        from evaluation.evaluation_runner import EvaluationRunner
        return EvaluationRunner.get_latest_summary()
    except Exception as exc:
        print(f"[Gateway] get_evaluation_summary error: {exc}")
        return {
            "overall_status": "ERROR",
            "overall_pass_rate": None,
            "modules": [],
            "error": str(exc),
        }


@app.post("/api/v1/copilot/evaluation/run")
def run_evaluation_suite():
    """Execute the full live MLIP evaluation suite synchronously."""
    try:
        from evaluation.evaluation_runner import EvaluationRunner
        return EvaluationRunner.run_full_suite()
    except Exception as exc:
        print(f"[Gateway] run_evaluation_suite error: {exc}")
        return {
            "overall_status": "ERROR",
            "overall_pass_rate": None,
            "error": str(exc),
            "modules": [],
        }


@app.get("/api/v1/copilot/evaluation/tier1")
def get_tier1_evaluation(dataset: str = "human_100"):
    """Return real persisted + live CPU metrics for BM-NLU, BM-RAG, and E-01..E-07."""
    try:
        from evaluation.evaluation_suite.tier1_runner import get_tier1_evaluation_payload
        return get_tier1_evaluation_payload(force_refresh=False, nlu_dataset=dataset)
    except Exception as exc:
        print(f"[Gateway] get_tier1_evaluation error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/v1/copilot/evaluation/tier1/run")
def run_tier1_evaluation(dataset: str = "human_100"):
    """Re-run live RAG E-05/E-06, ML calibration E-04, and stage latency E-07 probes."""
    try:
        from evaluation.evaluation_suite.tier1_runner import get_tier1_evaluation_payload
        return get_tier1_evaluation_payload(force_refresh=True, nlu_dataset=dataset)
    except Exception as exc:
        print(f"[Gateway] run_tier1_evaluation error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/v1/copilot/evaluation/nlu/compare")
def get_pairwise_nlu_comparison(
    model_a: Optional[str] = None,
    model_b: Optional[str] = None,
    dataset: str = "human_100",
    common_intents_only: bool = True,
):
    """Compare any two NLU models pairwise with optional shared-intent filtering."""
    try:
        from evaluation.evaluation_suite.nlu_pairwise import compute_pairwise_nlu_comparison
        return compute_pairwise_nlu_comparison(
            model_a_id=model_a,
            model_b_id=model_b,
            dataset=dataset,
            common_intents_only=common_intents_only,
        )
    except Exception as exc:
        print(f"[Gateway] get_pairwise_nlu_comparison error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/v1/copilot/evaluation/e2e")
def get_e2e_evaluation():
    """Return persisted 100-scenario End-to-End Pipeline & 3-Layer Oracle evaluation results."""
    try:
        from evaluation.evaluation_suite.e02_e2e_benchmark import (
            OUT_E2E_SUMMARY,
            get_e2e_evaluation_payload,
        )
        if not OUT_E2E_SUMMARY.exists():
            raise HTTPException(
                status_code=404,
                detail="Chưa có dữ liệu eval_e2e_summary.json. Vui lòng chạy E2E benchmark trước.",
            )
        return get_e2e_evaluation_payload(force_refresh=False)
    except HTTPException:
        raise
    except Exception as exc:
        print(f"[Gateway] get_e2e_evaluation error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/v1/copilot/evaluation/e2e/run")
async def run_e2e_evaluation():
    """Execute live 100-scenario End-to-End pipeline benchmark against this Gateway."""
    try:
        from evaluation.evaluation_suite.e02_e2e_benchmark import (
            run_live_e2e_benchmark,
            summarize_e2e_results,
        )
        port = os.getenv("PORT", "8000")
        target_url = os.getenv("E2E_GATEWAY_URL", f"http://127.0.0.1:{port}")
        results = await run_live_e2e_benchmark(gateway_url=target_url, concurrency=5)
        summary = summarize_e2e_results(results, gateway_url=target_url)
        return {**summary, "scenarios": results}
    except Exception as exc:
        print(f"[Gateway] run_e2e_evaluation error: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/v1/copilot/evaluation/probe")
def probe_evaluation_query(payload: Dict[str, Any]):
    """Run deterministic guardrails, IDOR, multi-order, and intent probes on a single query."""
    try:
        from evaluation.evaluation_runner import EvaluationRunner

        query = str(payload.get("query") or "").strip()
        customer_id = str(payload.get("customer_id") or "demo-customer").strip()
        if not query:
            return {"error": "Query không được để trống."}
        return EvaluationRunner.probe_query(query=query, customer_id=customer_id)
    except Exception as exc:
        print(f"[Gateway] probe_evaluation_query error: {exc}")
        return {"error": str(exc)}


@app.post("/api/v1/copilot/testing/run")
def run_testing_suite(payload: Dict[str, Any]):
    """Execute a Testing tree node, checklist item, group, or full offline suite deterministically."""
    node_id = str(payload.get("node_id") or "").strip()
    item_id = str(payload.get("item_id") or "").strip()
    group_id = str(payload.get("group_id") or "").strip()
    run_all = bool(payload.get("run_all"))
    if not node_id and not item_id and not group_id and not run_all:
        raise HTTPException(status_code=400, detail="Cần truyền 'node_id', 'item_id', 'group_id' hoặc 'run_all=true'.")
    try:
        from evaluation.testing_suite.runner import (
            run_all_offline_testing,
            run_testing_group,
            run_testing_item,
            run_tree_target,
        )

        if node_id:
            return run_tree_target(node_id).model_dump()
        if run_all:
            return run_all_offline_testing().model_dump()
        if item_id:
            return run_testing_item(item_id).model_dump()
        return run_testing_group(group_id).model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        print(f"[Gateway] run_testing_suite error: {exc}")
        return {
            "status": "ERROR",
            "error": str(exc),
        }


@app.post("/api/v1/copilot/orders/actions/propose")
async def propose_order_action_proxy(payload: Dict[str, Any]):
    """Proxy order action proposal persistence to Telemetry Service."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/orders/actions/propose", json=payload)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.get("/api/v1/copilot/orders/actions")
async def list_order_actions_proxy(
    order_id: Optional[str] = None,
    session_id: Optional[str] = None,
    action_status: Optional[str] = None,
):
    """Proxy order action proposals listing from Telemetry Service."""
    params = {k: v for k, v in {"order_id": order_id, "session_id": session_id, "action_status": action_status}.items() if v}
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.get(f"{TELEMETRY_SERVICE_URL}/orders/actions", params=params)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.post("/api/v1/copilot/orders/actions/{action_id}/decide")
async def decide_order_action_proxy(action_id: str, payload: Dict[str, Any]):
    """Proxy CS Staff APPROVE/REJECT decision on an order action proposal."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/orders/actions/{action_id}/decide", json=payload)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            raise HTTPException(status_code=resp.status_code, detail=detail)
        return resp.json()


@app.post("/api/v1/copilot/proactive/delay/scan")
async def scan_proactive_delay_proxy(reference_date: Optional[str] = None, min_overdue_days: int = 3):
    """Proxy proactive overdue-shipping scan."""
    params: Dict[str, Any] = {"min_overdue_days": min_overdue_days}
    if reference_date:
        params["reference_date"] = reference_date
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/proactive/delay/scan", params=params)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.get("/api/v1/copilot/proactive/delay/notifications")
async def list_proactive_delay_proxy(notif_status: Optional[str] = None):
    """Proxy proactive overdue notifications list."""
    params = {"notif_status": notif_status} if notif_status else {}
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.get(f"{TELEMETRY_SERVICE_URL}/proactive/delay/notifications", params=params)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.post("/api/v1/copilot/proactive/delay/dispatch")
async def dispatch_proactive_delay_proxy(payload: Optional[Dict[str, Any]] = None):
    """Proxy bulk dispatch of queued overdue delay notifications."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/proactive/delay/dispatch", json=payload or {})
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.get("/api/v1/copilot/incidents/clusters")
async def get_incident_clusters_proxy(window_hours: int = 24, min_cluster_size: int = 3):
    """Proxy incident clustering dashboard endpoint."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.get(
            f"{TELEMETRY_SERVICE_URL}/incidents/clusters",
            params={"window_hours": window_hours, "min_cluster_size": min_cluster_size},
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.post("/api/v1/copilot/incidents/broadcast")
async def broadcast_incident_proxy(payload: Dict[str, Any]):
    """Proxy bulk incident broadcast audit log."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/incidents/broadcast", json=payload)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.get("/api/v1/copilot/ops/releases")
async def list_releases_proxy():
    """Proxy runtime config snapshots & rollback history."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.get(f"{TELEMETRY_SERVICE_URL}/ops/releases")
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@app.post("/api/v1/copilot/ops/releases/snapshot")
async def create_release_snapshot_proxy(payload: Optional[Dict[str, Any]] = None):
    """Proxy release snapshot creation and sync RAG index to match active config."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=1.5)) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/ops/releases/snapshot", json=payload or {})
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        data = resp.json()
        rag_synced = False
        try:
            sync_resp = await http_client.post(f"{RAG_SERVICE_URL}/api/v1/rag/sync-kb")
            rag_synced = sync_resp.status_code == 200
        except Exception:
            rag_synced = False
        if isinstance(data, dict):
            data["rag_synced"] = rag_synced
        return data


@app.post("/api/v1/copilot/ops/releases/rollback")
async def rollback_release_proxy(payload: Dict[str, Any]):
    """Proxy versioned full-asset rollback and immediately reload RAG in-memory index."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=1.5)) as http_client:
        resp = await http_client.post(f"{TELEMETRY_SERVICE_URL}/ops/releases/rollback", json=payload)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        data = resp.json()
        rag_synced = False
        try:
            sync_resp = await http_client.post(f"{RAG_SERVICE_URL}/api/v1/rag/sync-kb")
            rag_synced = sync_resp.status_code == 200
        except Exception:
            rag_synced = False
        if isinstance(data, dict):
            data["rag_synced"] = rag_synced
        return data


@app.get("/api/v1/copilot/ops/releases/health-gate")
async def release_health_gate_proxy(limit: int = 100):
    """Proxy drift + release rollback recommendation check."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0)) as http_client:
        resp = await http_client.get(
            f"{TELEMETRY_SERVICE_URL}/ops/releases/health-gate", params={"limit": limit}
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


# -------------------------------------------------------------------
# Group 5: Live Auto Fault Scanner, Multi-Fault Injection & Incident Replay
# -------------------------------------------------------------------
@app.get("/api/v1/copilot/ops/faults")
async def get_live_runtime_faults():
    """Return active multi-fault injection toggles, catalog, and circuit breaker state."""
    state = get_runtime_faults_state()
    return {
        "active_faults": sorted(state.get("faults", {}).keys()),
        "faults": state.get("faults", {}),
        "updated_at": state.get("updated_at"),
        "catalog": list(FAULT_CATALOG.values()),
        "circuit_breakers": {
            "conversation_service": conversation_circuit_breaker.get_status(),
        },
    }


@app.post("/api/v1/copilot/ops/faults")
async def update_live_runtime_faults(payload: Optional[Dict[str, Any]] = None):
    """Toggle one or multiple real runtime faults simultaneously, or reset all."""
    body = payload or {}
    if body.get("reset_all"):
        state = clear_all_faults()
        conversation_circuit_breaker.reset()
        return {
            "status": "RESET",
            "active_faults": [],
            "faults": state.get("faults", {}),
            "updated_at": state.get("updated_at"),
            "circuit_breakers": {
                "conversation_service": conversation_circuit_breaker.get_status(),
            },
        }

    fault_map = body.get("faults")
    if not isinstance(fault_map, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cần truyền 'faults' (dict[str, bool]) hoặc 'reset_all': true.",
        )
    bool_map = {str(k): bool(v) for k, v in fault_map.items()}
    try:
        state = set_faults_batch(
            bool_map,
            ttl_seconds=int(body.get("ttl_seconds", 600)),
            reason=str(body.get("reason", "Live Fault Injection")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    if bool_map.get("conversation_service_down") is False:
        conversation_circuit_breaker.reset()

    return {
        "status": "UPDATED",
        "active_faults": sorted(state.get("faults", {}).keys()),
        "faults": state.get("faults", {}),
        "updated_at": state.get("updated_at"),
        "circuit_breakers": {
            "conversation_service": conversation_circuit_breaker.get_status(),
        },
    }


async def _probe_service_health(name: str, url: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(4.0, connect=1.5)) as http_client:
            resp = await http_client.get(f"{url.rstrip('/')}/health")
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        payload = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        svc_status = str(payload.get("status") or ("healthy" if resp.status_code == 200 else "unreachable")).lower()
        return {
            "service": name,
            "url": url,
            "http_status": resp.status_code,
            "status": svc_status if resp.status_code == 200 else "unreachable",
            "latency_ms": latency_ms,
            "details": payload,
            "error": payload.get("error") or (None if resp.status_code == 200 else f"HTTP {resp.status_code}"),
        }
    except Exception as exc:
        return {
            "service": name,
            "url": url,
            "http_status": None,
            "status": "unreachable",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "details": {},
            "error": str(exc),
        }


@app.get("/api/v1/copilot/ops/live-scan")
async def run_live_ops_scan():
    """Sweep all 6 live microservices, CircuitBreaker, active faults, and drift health-gate."""
    t_scan = time.perf_counter()
    active_faults = get_active_fault_ids()
    cb_status = conversation_circuit_breaker.get_status()

    gateway_entry = {
        "service": "gateway",
        "url": "self",
        "http_status": 200,
        "status": "degraded" if (active_faults or cb_status["state"] != "CLOSED") else "healthy",
        "latency_ms": 0.5,
        "details": {
            "active_faults": active_faults,
            "circuit_breaker": cb_status,
        },
        "error": (
            f"Active fault(s): {', '.join(active_faults)}"
            if active_faults
            else (f"CircuitBreaker={cb_status['state']}" if cb_status["state"] != "CLOSED" else None)
        ),
    }

    downstream_targets = [
        ("conversation_service", CONVERSATION_SERVICE_URL),
        ("intent_service", INTENT_SERVICE_URL),
        ("rag_service", RAG_SERVICE_URL),
        ("document_service", DOCUMENT_SERVICE_URL),
        ("telemetry_service", TELEMETRY_SERVICE_URL),
    ]
    downstream_results = await asyncio.gather(
        *[_probe_service_health(name, url) for name, url in downstream_targets]
    )
    services_report = [gateway_entry, *downstream_results]

    health_gate: Dict[str, Any] = {}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(4.0, connect=1.5)) as http_client:
            hg_resp = await http_client.get(f"{TELEMETRY_SERVICE_URL}/ops/releases/health-gate", params={"limit": 100})
            if hg_resp.status_code == 200:
                health_gate = hg_resp.json()
    except Exception as exc:
        health_gate = {"error": str(exc)}

    issues: List[Dict[str, str]] = []
    for svc in services_report:
        if svc["status"] != "healthy":
            issues.append(
                {
                    "severity": "critical" if svc["status"] == "unreachable" else "warning",
                    "service": svc["service"],
                    "message": svc.get("error") or f"{svc['service']} đang ở trạng thái {svc['status']}.",
                }
            )
    if cb_status["state"] != "CLOSED":
        issues.append(
            {
                "severity": "warning",
                "service": "gateway",
                "message": f"CircuitBreaker 'conversation_service' đang {cb_status['state']} (trips={cb_status['total_trips']}).",
            }
        )
    rollback_adv = health_gate.get("rollback_advisory") or {}
    if rollback_adv.get("should_rollback"):
        issues.append(
            {
                "severity": "warning",
                "service": "telemetry_service",
                "message": "Phát hiện Drift/Release Gate cảnh báo — khuyến nghị Rollback.",
            }
        )

    statuses = {s["status"] for s in services_report}
    if "unreachable" in statuses:
        overall_status = "CRITICAL"
    elif "degraded" in statuses or issues:
        overall_status = "DEGRADED"
    else:
        overall_status = "HEALTHY"

    return {
        "overall_status": overall_status,
        "scanned_at": get_system_now(),
        "server_utc_epoch_ms": int(time.time() * 1000),
        "scan_duration_ms": round((time.perf_counter() - t_scan) * 1000, 1),
        "active_faults": active_faults,
        "circuit_breakers": {"conversation_service": cb_status},
        "services": services_report,
        "health_gate": health_gate,
        "issues": issues,
    }


@app.post("/api/v1/copilot/ops/replay")
async def run_live_incident_replay(payload: Optional[Dict[str, Any]] = None):
    """Extract a PII-redacted incident fixture and execute offline deterministic replay."""
    from scripts.export_continual_learning_dataset import redact_pii
    from scripts.replay_incident import extract_incident_fixture, replay_fixture_offline

    body = payload or {}
    interaction_id = (body.get("interaction_id") or "").strip() or None
    session_id = (body.get("session_id") or "").strip() or None

    recent_records: List[Dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.5)) as http_client:
            stats_resp = await http_client.get(f"{TELEMETRY_SERVICE_URL}/audit/stats")
            if stats_resp.status_code == 200:
                stats_data = stats_resp.json()
                recent_records = stats_data.get("recent_records") or stats_data.get("recent_logs") or []
    except Exception:
        recent_records = []

    if not interaction_id and not session_id:
        if recent_records:
            interaction_id = recent_records[0].get("interaction_id")
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chưa có bản ghi tương tác nào trong Telemetry để tái lập sự cố.",
            )

    fixture: Optional[Dict[str, Any]] = None
    source = "sqlite_readonly"
    try:
        fixture = extract_incident_fixture(interaction_id=interaction_id, session_id=session_id)
    except LookupError:
        fixture = None

    if fixture is None and interaction_id:
        rec = next((r for r in recent_records if r.get("interaction_id") == interaction_id), None)
        if rec:
            source = "telemetry_api_snapshot"
            doc_ids = [
                d.strip()
                for d in str(rec.get("retrieved_doc_ids") or "").split(",")
                if d.strip()
            ]
            fixture = {
                "fixture_version": "1.0",
                "interaction_id": interaction_id,
                "session_id": session_id,
                "pii_redacted": True,
                "customer_query": redact_pii(str(rec.get("customer_query") or "")),
                "predicted_intent": rec.get("predicted_intent") or "unknown_query",
                "intent_confidence": float(rec.get("intent_confidence") or 0.0),
                "expected_guardrail_action": rec.get("guardrail_action"),
                "retrieved_doc_ids": doc_ids,
                "raw_draft_text": redact_pii(str(rec.get("raw_draft_text") or "")),
                "final_sent_text": redact_pii(str(rec.get("final_sent_text") or "")),
                "agent_notes": redact_pii(str(rec.get("agent_notes") or "")),
                "active_order_id": None,
                "is_live_chat": False,
                "session_turns": [],
            }

    if fixture is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy interaction_id '{interaction_id}' để tái lập.",
        )

    prev_disable_llm = os.environ.get("DISABLE_EXTERNAL_LLM")
    try:
        replay_result = replay_fixture_offline(fixture)
    finally:
        if prev_disable_llm is None:
            os.environ.pop("DISABLE_EXTERNAL_LLM", None)
        else:
            os.environ["DISABLE_EXTERNAL_LLM"] = prev_disable_llm

    return {
        "status": "REPLAYED",
        "source": source,
        "fixture": fixture,
        "replay_result": replay_result,
    }


@app.get("/api/v1/copilot/ops/security-capacity")
def get_security_and_capacity_summary():
    """Return real Security & User-Privacy audit report alongside measured Load Benchmark summary."""
    from contracts.security_audit import DEFAULT_SECURITY_REPORT_PATH, run_security_privacy_audit

    sec_report: Optional[Dict[str, Any]] = None
    if DEFAULT_SECURITY_REPORT_PATH.exists():
        try:
            sec_report = json.loads(DEFAULT_SECURITY_REPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            sec_report = None
    if not sec_report:
        sec_report = run_security_privacy_audit()

    load_path = ROOT_DIR / "reports" / "load_benchmark_summary.json"
    load_report: Optional[Dict[str, Any]] = None
    if load_path.exists():
        try:
            load_report = json.loads(load_path.read_text(encoding="utf-8"))
        except Exception:
            load_report = None

    return {
        "security_audit": sec_report,
        "load_benchmark": load_report,
        "posture": {
            "cors_origins": _cors_origins,
            "rate_limit_rpm": int(os.getenv("RATE_LIMIT_RPM", "300") or "300"),
            "connection_pooling": "httpx.Limits(max_keepalive=50, max_connections=200)",
            "sqlite_mode": "WAL (Write-Ahead Logging)",
            "external_llm_pii_redaction": True,
        },
    }


@app.post("/api/v1/copilot/ops/security-audit")
def run_live_security_audit_endpoint():
    """Execute live Security & User-Privacy audit checks on demand."""
    from contracts.security_audit import run_security_privacy_audit

    return run_security_privacy_audit()


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("services.gateway.src.main:app", host="0.0.0.0", port=port, reload=False)
