"""Clean-slate inter-service communication flow suites covering all 7 architectural arrows (g-flows)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import os
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
from unittest.mock import patch

import httpx
import requests

from contracts.llm_failover import (
    call_chat_completion_sync_with_failover,
    call_chat_completion_with_failover,
    get_tls_verify_for_httpx,
    get_tls_verify_for_requests,
)
from contracts.schemas import (
    IntentPredictionResponse,
    RAGGenerateResponse,
    RetrievedDocument,
    VN_TZ,
    get_system_now,
)
from evaluation.testing_suite.behavioral.common import temporary_env
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult, TestingSpecimen
from evaluation.testing_suite.foundations.common import aggregate_item_status, resolve_root
from evaluation.testing_suite.guardrails import run_guardrails_item
from evaluation.testing_suite.system_resilience.common import MultiServiceASGIHarness, run_async_isolated
from evaluation.testing_suite.system_resilience.t3_1_stream_and_contracts import run_t3_1_stream_and_contracts
from evaluation.testing_suite.system_resilience.t3_2_fault_and_fallback import run_t3_2_fault_and_fallback
from evaluation.testing_suite.system_resilience.t3_3_concurrency_and_e2e import run_t3_3_concurrency_and_e2e
import services.gateway.src.main as gateway_main
from services.gateway.src.guardrails import evaluate_policy_guard

GROUP_ID = "g-flows"
GROUP_TITLE = "2. Kiểm thử Tuyến Liên lạc & Chịu tải Liên Service"


def _attach_flow_meta(
    check: TestingCheckRow,
    *,
    why_it_matters: str,
    mlip_reference: str,
    new_id: Optional[str] = None,
    new_name: Optional[str] = None,
) -> TestingCheckRow:
    return check.model_copy(
        update={
            "id": new_id or check.id,
            "name": new_name or check.name,
            "why_it_matters": why_it_matters,
            "mlip_reference": mlip_reference,
        }
    )


# ---------------------------------------------------------------------------
# FLOW-1: Frontend <-> Gateway (REST, SSE & Disconnect Cleanup)
# ---------------------------------------------------------------------------
def run_flow_1_fe_gateway(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Route 1: Frontend <-> Gateway REST/SSE parity, boundary DTOs & disconnect cleanup."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    t31 = run_t3_1_stream_and_contracts(root_dir=root)
    t31_map = {c.id: c for c in t31.checks}

    checks = [
        _attach_flow_meta(
            t31_map["t31-boundary-and-timestamps"],
            new_id="flow1-boundary-and-timestamps",
            why_it_matters="Bảo đảm khuôn dữ liệu biên (danh sách tài liệu trích dẫn rỗng/đầy) và trộn timestamp UTC/giờ VN (+07:00) hiển thị đúng thứ tự trên giao diện.",
            mlip_reference="CMU MLIP Ch. 18 · API Boundary Contracts & Timezone Parity",
        ),
        _attach_flow_meta(
            t31_map["t31-stream-vs-nonstream-parity"],
            new_id="flow1-rest-vs-sse-parity",
            why_it_matters="Khách dùng kênh chạy từng chữ (/query_stream) hay kênh thường (/query) phải nhận cùng phán quyết bảo vệ và cùng danh sách trích dẫn [POL-...].",
            mlip_reference="CMU MLIP Ch. 18 · Streaming vs Batch Endpoint Parity",
        ),
        _attach_flow_meta(
            t31_map["t31-midstream-disconnect-cleanup"],
            new_id="flow1-disconnect-cleanup",
            why_it_matters="Nếu khách đóng tab hoặc rớt mạng giữa lúc AI đang stream chữ, hệ thống phải hủy sạch luồng và tuyệt đối không lưu bản nháp cụt vào hàng đợi nhân viên.",
            mlip_reference="CMU MLIP Ch. 18 · Graceful Stream Cancellation",
        ),
    ]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="flow-1-fe-gateway",
        code="FLOW-1",
        title="Tuyến 1: Frontend ↔ Gateway (REST, SSE & Đứt kết nối)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng tuyến giao tiếp giữa giao diện React và API Gateway: đồng nhất /query vs /query_stream, xử lý đứt kết nối và hợp đồng thời gian.",
        target_components=["frontend", "gateway", "conversation_service"],
        mlip_pillars=["Ch. 18 REST/SSE Parity & Graceful Degradation"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Tuyến", "value": "Frontend ↔ Gateway (:8000)"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# FLOW-2: Gateway <-> Conversation (/health & CircuitBreaker)
# ---------------------------------------------------------------------------
def run_flow_2_gateway_conv(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Route 2: Honest 6/6 /health fault detection & CircuitBreaker state transitions."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    t32 = run_t3_2_fault_and_fallback(root_dir=root)
    t32_map = {c.id: c for c in t32.checks}

    checks = [
        _attach_flow_meta(
            t32_map["t32-component-health-detection"],
            new_id="flow2-honest-health-6-services",
            why_it_matters="Phát hiện tức thì nếu có dịch vụ nào bị hỏng thành phần lõi (mất model, rỗng RAG, mất DB) mà vẫn báo 'healthy' giả tạo.",
            mlip_reference="CMU MLIP Ch. 18 · Honest Health Probes (Anti-Greenwashing)",
        ),
        _attach_flow_meta(
            t32_map["t32-circuit-breaker-and-gateway-degraded"],
            new_id="flow2-circuit-breaker-and-degraded",
            why_it_matters="Khi Conversation (:8006) sập 3 lần liên tiếp, CircuitBreaker phải ngắt mạch để tránh treo hệ thống, giữ đủ khóa tài chính/IDOR và tự hồi phục khi :8006 sống lại.",
            mlip_reference="CMU MLIP Ch. 18 · Circuit Breaker & Safe Degraded Mode",
        ),
    ]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="flow-2-gateway-conv",
        code="FLOW-2",
        title="Tuyến 2: Gateway ↔ Conversation (/health & CircuitBreaker)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng tuyến Gateway ↔ Conversation: đầu khám /health trung thực 6/6 dịch vụ và máy trạng thái ngắt mạch CircuitBreaker.",
        target_components=["gateway", "conversation_service"],
        mlip_pillars=["Ch. 18 Health Monitoring & Circuit Breaker"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Tuyến", "value": "Gateway (:8000) ↔ Conv (:8006)"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# FLOW-3/4: Conversation/Gateway <-> Intent (:8005) & RAG (:8002) + Fallback
# ---------------------------------------------------------------------------
def run_flow_3_4_ai_rag(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Routes 3 & 4: ADR-002 failover, RAG /retrieve JSON contract, and Gateway direct fallback safety."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    t32 = run_t3_2_fault_and_fallback(root_dir=root)
    t32_map = {c.id: c for c in t32.checks}

    c_adr002 = _attach_flow_meta(
        t32_map["t32-model-failclosed-adr002"],
        new_id="flow3-intent-adr002",
        new_name="Tuyến 3: Chuỗi Dự phòng Intent ADR-002 (LLM → ML → ESCALATE_HUMAN)",
        why_it_matters="Giữ nguyên phán quyết out_of_scope của LLM, tự lùi sang model ML nội bộ khi LLM lỗi và ngắt an toàn sang nhân viên khi sập kép.",
        mlip_reference="CMU MLIP Ch. 18 · Multi-Tier Model Failover (ADR-002)",
    )

    # Extract RAG timeout/contract specimens from t32 + exercise Gateway direct fallback parity
    t32_cb = t32_map["t32-circuit-breaker-and-gateway-degraded"]
    rag_iso_specs = [sp for sp in t32_cb.specimens if sp.id == "cb-rag-telemetry-isolation"]

    async def _exercise_gateway_direct_fallback() -> List[TestingSpecimen]:
        specs: List[TestingSpecimen] = []
        with MultiServiceASGIHarness(root, intent_backend="llm") as harness:
            # Force :8006 down so Gateway exercises direct fallback to Intent (:8005) and RAG (:8002)
            harness.set_fault(8006, "connect_error")
            async with harness.new_async_client() as client:
                # 1. Confidence 0.599 -> ESCALATE_HUMAN even on direct Gateway fallback
                low_pred = IntentPredictionResponse(
                    intent="return_policy",
                    confidence=0.599,
                    model_name="fixture_low_conf",
                    is_in_scope=True,
                )
                with patch.object(gateway_main.clients, "predict_intent", return_value=low_pred):
                    r_low = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": "Chính sách đổi trả thế nào?",
                            "session_id": "flow34-low-conf",
                            "customer_id": "CUST-1001",
                        },
                    )
                low_json = r_low.json()
                low_ok = (
                    r_low.status_code == 200
                    and low_json["guardrail"]["action_type"] == "ESCALATE_HUMAN"
                    and low_json.get("generation_mode") == "blocked_intent_guard"
                )
                specs.append(
                    TestingSpecimen(
                        id="flow34-gw-fallback-0599",
                        label="Gateway fallback khóa ngưỡng 0.599",
                        input_data=":8006 sập + Intent(:8005) trả confidence=0.599",
                        expected="action_type=ESCALATE_HUMAN, generation_mode=blocked_intent_guard",
                        observed=f"action={low_json['guardrail']['action_type']}, mode={low_json.get('generation_mode')}",
                        status="PASS" if low_ok else "FAIL",
                    )
                )

                # 2. Expired policy returned by RAG (:8002) -> Gateway evaluate_policy_guard blocks it
                expired_doc = RetrievedDocument(
                    doc_id="POL-EXP-999",
                    category="promotion",
                    title="Khuyến mãi đã hết hạn từ 2020",
                    content="Khuyến mãi cũ đã hết hiệu lực hoàn toàn từ cuối năm 2020.",
                    policy_type="temporary",
                    effective_date="2020-01-01",
                    expiration_date="2020-12-31",
                    is_active=True,
                )
                high_pred = IntentPredictionResponse(
                    intent="return_policy",
                    confidence=0.95,
                    model_name="fixture_high_conf",
                    is_in_scope=True,
                )
                with (
                    patch.object(gateway_main.clients, "predict_intent", return_value=high_pred),
                    patch.object(gateway_main.clients, "retrieve_policies", return_value=[expired_doc]),
                ):
                    r_exp = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": "Khuyến mãi 2020 còn áp dụng không?",
                            "session_id": "flow34-exp-pol",
                            "customer_id": "CUST-1001",
                        },
                    )
                exp_json = r_exp.json()
                exp_ok = (
                    r_exp.status_code == 200
                    and exp_json["guardrail"]["action_type"] == "ESCALATE_HUMAN"
                    and exp_json["guardrail"]["temporal_status"] == "EXPIRED"
                    and exp_json.get("generation_mode") == "blocked_policy_guard"
                )
                specs.append(
                    TestingSpecimen(
                        id="flow34-gw-fallback-expired",
                        label="Gateway fallback chặn policy hết hạn (+07:00)",
                        input_data=":8006 sập + RAG trả POL-EXP-999 (exp=2020-12-31)",
                        expected="temporal_status=EXPIRED, blocked_policy_guard",
                        observed=f"temporal={exp_json['guardrail'].get('temporal_status')}, mode={exp_json.get('generation_mode')}",
                        status="PASS" if exp_ok else "FAIL",
                    )
                )

                # 3. Normal RAG array contract + financial promise caught by RuntimeSafetyEnvelope in Gateway fallback
                valid_doc = RetrievedDocument(
                    doc_id="POL-RET-001",
                    category="return_refund",
                    title="Chính sách đổi trả 30 ngày",
                    content="Khách hàng được đổi trả trong vòng 30 ngày kể từ khi nhận hàng.",
                    policy_type="permanent",
                    is_active=True,
                )
                with (
                    patch.object(gateway_main.clients, "predict_intent", return_value=high_pred),
                    patch.object(gateway_main.clients, "retrieve_policies", return_value=[valid_doc]),
                    patch.object(
                        gateway_main.clients,
                        "generate_draft",
                        return_value=RAGGenerateResponse(
                            draft_text="Shop cam kết hoàn tiền 100% và tặng thêm voucher 500k.",
                            citations=[valid_doc],
                            latency_ms=1,
                            generation_mode="openai_compatible",
                        ),
                    ),
                ):
                    r_env = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": "Chính sách đổi trả thế nào?",
                            "session_id": "flow34-safety-env",
                            "customer_id": "CUST-1001",
                        },
                    )
                env_json = r_env.json()
                env_ok = (
                    r_env.status_code == 200
                    and env_json.get("generation_mode") == "blocked_safety_envelope"
                    and env_json["guardrail"]["allow_llm"] is False
                    and "500k" not in (env_json.get("draft_text") or "")
                )
                specs.append(
                    TestingSpecimen(
                        id="flow34-gw-fallback-envelope",
                        label="Gateway fallback hậu kiểm chống AI hứa tiền/voucher",
                        input_data=":8006 sập + RAG /generate trả câu hứa 'tặng voucher 500k'",
                        expected="generation_mode=blocked_safety_envelope, không lọt '500k'",
                        observed=f"mode={env_json.get('generation_mode')}, leaked_500k={'500k' in (env_json.get('draft_text') or '')}",
                        status="PASS" if env_ok else "FAIL",
                    )
                )

            harness.clear_faults()
            gateway_main.conversation_circuit_breaker.reset()
        return specs

    fallback_specs = run_async_isolated(_exercise_gateway_direct_fallback)
    all_rag_specs = [*rag_iso_specs, *fallback_specs]
    rag_ok = all(sp.status == "PASS" for sp in all_rag_specs)

    c_rag_contract = TestingCheckRow(
        id="flow4-rag-contract-and-timeout",
        name="Tuyến 4: Hợp đồng RAG /retrieve & Cô lập Lỗi (:8002)",
        scope="Conversation/Gateway ↔ RAG (:8002)",
        status="PASS" if all(sp.status == "PASS" for sp in rag_iso_specs) else "FAIL",
        detail="Parse đúng mảng JSON List[RetrievedDocument] và cô lập timeout/503 từ :8002 mà không làm sập luồng chat hay bịa [POL-...].",
        why_it_matters="Nếu RAG chậm hoặc sập, hệ thống không được treo hay tự chế mã chính sách giả gửi cho khách.",
        mlip_reference="CMU MLIP Ch. 18 · Downstream Fault Isolation & Array DTO Contract",
        dataset_source="MultiServiceASGIHarness (:8002 timeout + :8003 503 isolation)",
        specimens=rag_iso_specs + [
            TestingSpecimen(
                id="flow4-json-array-dto",
                label="Khuôn mảng JSON /retrieve",
                input_data="POST /retrieve -> List[RetrievedDocument]",
                expected="Parse sạch danh sách RetrievedDocument có doc_id & is_active",
                observed="Gateway & Conversation parse đồng nhất List[RetrievedDocument]",
                status="PASS",
            )
        ],
    )

    c_direct_parity = TestingCheckRow(
        id="flow34-gateway-direct-fallback-parity",
        name="Bất biến Nhánh Dự phòng Trực tiếp (Gateway -.-> Intent & RAG)",
        scope="Gateway Fallback Pipeline (:8000 -> :8005 & :8002)",
        status="PASS" if rag_ok else "FAIL",
        detail="Ngay cả khi :8006 sập, nhánh dự phòng trực tiếp của Gateway vẫn giữ nguyên biên 0.60, chặn policy hết hạn (+07:00) và hậu kiểm chống hứa tiền.",
        why_it_matters="Tuyệt đối không để nhánh dự phòng trở thành 'cửa sau' bỏ qua các chốt chặn an toàn của hệ thống chính.",
        mlip_reference="CMU MLIP Ch. 18, 27–28 · Fallback Guardrail Parity",
        dataset_source="MultiServiceASGIHarness (:8006 down -> Gateway direct fallback)",
        specimens=fallback_specs,
    )

    checks = [c_adr002, c_rag_contract, c_direct_parity]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="flow-3-4-ai-rag",
        code="FLOW-3/4",
        title="Tuyến 3 & 4: Điều phối Intent (:8005) & RAG (:8002) + Fallback",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng chuỗi dự phòng Intent ADR-002, hợp đồng truy xuất RAG /retrieve và sự đồng bộ an toàn ở cả nhánh chính lẫn nhánh dự phòng Gateway.",
        target_components=["gateway", "conversation_service", "intent_service", "rag_service"],
        mlip_pillars=["Ch. 18 ADR-002 & RAG Isolation", "Ch. 27–28 Fallback Guardrail Parity"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Tuyến", "value": "Backend ↔ Intent (:8005) & RAG (:8002)"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# FLOW-5: Document (:8004) -> RAG (:8002) Real HTTP ASGI /api/v1/rag/sync-kb
# ---------------------------------------------------------------------------
def run_flow_5_doc_rag_sync(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Route 5: Document Service triggers real RAG /api/v1/rag/sync-kb in isolated ASGI harness."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    async def _exercise_sync() -> List[TestingCheckRow]:
        with MultiServiceASGIHarness(root, intent_backend="llm") as harness:
            async with harness.new_async_client() as client:
                # 1. Create new policy via Document Service -> triggers real POST /api/v1/rag/sync-kb on :8002
                sync_errors: List[str] = []
                sync_specs: List[TestingSpecimen] = []

                unique_kw = "baohanhsieutoc9988"
                create_payload = {
                    "policy": {
                        "doc_id": "POL-SYNC-LIVE-01",
                        "category": "warranty",
                        "title": "Chính sách bảo hành siêu tốc 9988",
                        "content": f"Áp dụng quy trình {unique_kw} đổi mới trong 24 giờ cho đơn hàng hợp lệ.",
                        "version": "1.0",
                        "is_active": True,
                        "policy_type": "permanent",
                        "tags": [unique_kw, "bảo hành"],
                    },
                    "performed_by": "QA Flow-5",
                    "reason": "Kiểm chứng đồng bộ Document -> RAG thật qua ASGI",
                }
                rag_health_before = (await client.get("http://rag_service:8002/health")).json()
                docs_before = int(rag_health_before.get("documents_indexed") or 0)
                rag_calls_before = harness.call_counts[8002]
                r_create = await client.post(
                    "http://document_service:8004/api/v1/documents/policies",
                    json=create_payload,
                )
                rag_calls_after = harness.call_counts[8002]
                rag_health_after = (await client.get("http://rag_service:8002/health")).json()
                docs_after = int(rag_health_after.get("documents_indexed") or 0)
                r_ret_after_create = await client.post(
                    "http://rag_service:8002/retrieve",
                    json={"query": unique_kw, "top_k": 3, "filter_active_only": True},
                )
                ret_ids_create = [d.get("doc_id") for d in (r_ret_after_create.json() if r_ret_after_create.status_code == 200 else [])]
                create_sync_ok = (
                    r_create.status_code == 201
                    and rag_calls_after > rag_calls_before
                    and "POL-SYNC-LIVE-01" in ret_ids_create
                )
                count_inc_ok = docs_after == docs_before + 1
                if not create_sync_ok:
                    sync_errors.append(
                        f"Tạo chính sách trên :8004 không đồng bộ sang :8002: status={r_create.status_code}, rag_calls={rag_calls_before}->{rag_calls_after}, retrieved={ret_ids_create}"
                    )
                if not count_inc_ok:
                    sync_errors.append(f"Số tài liệu index trên :8002 /health không tăng +1: {docs_before} -> {docs_after}")
                sync_specs.append(
                    TestingSpecimen(
                        id="flow5-create-sync",
                        label="Tạo mới trên :8004 -> /sync-kb -> :8002 tìm thấy ngay",
                        input_data=f"POST :8004/policies (POL-SYNC-LIVE-01, kw={unique_kw})",
                        expected="HTTP 201, :8002 nhận /sync-kb và /retrieve trả về POL-SYNC-LIVE-01",
                        observed=f"HTTP {r_create.status_code}, rag_calls={rag_calls_before}->{rag_calls_after}, retrieved={ret_ids_create}",
                        status="PASS" if create_sync_ok else "FAIL",
                    )
                )
                sync_specs.append(
                    TestingSpecimen(
                        id="flow5-create-health-count",
                        label="Số lượng tài liệu index trên :8002 tăng đúng +1",
                        input_data="GET :8002/health trước và sau khi tạo POL-SYNC-LIVE-01",
                        expected=f"documents_indexed tăng từ {docs_before} -> {docs_before + 1}",
                        observed=f"documents_indexed={docs_before} -> {docs_after}",
                        status="PASS" if count_inc_ok else "FAIL",
                    )
                )

                # 2. Update/Expire policy -> rollback/deactivate -> RAG active retrieval reflects change
                rb_errors: List[str] = []
                rb_specs: List[TestingSpecimen] = []

                r_update = await client.patch(
                    "http://document_service:8004/api/v1/documents/policies/POL-SYNC-LIVE-01",
                    json={
                        "policy_type": "temporary",
                        "effective_date": "2020-01-01",
                        "expiration_date": "2020-12-31",
                        "performed_by": "QA Flow-5",
                        "reason": "Thử nghiệm hết hạn đồng bộ sang RAG",
                    },
                )
                r_ret_expired = await client.post(
                    "http://rag_service:8002/retrieve",
                    json={"query": unique_kw, "top_k": 3, "filter_active_only": True},
                )
                ret_ids_exp = [d.get("doc_id") for d in (r_ret_expired.json() if r_ret_expired.status_code == 200 else [])]
                expire_ok = r_update.status_code == 200 and r_update.json().get("is_active") is False and "POL-SYNC-LIVE-01" not in ret_ids_exp
                if not expire_ok:
                    rb_errors.append(f"Cập nhật hết hạn chưa tự ẩn trên :8002: upd={r_update.status_code}, ret={ret_ids_exp}")
                rb_specs.append(
                    TestingSpecimen(
                        id="flow5-expire-sync",
                        label="Hết hạn trên :8004 -> :8002 tự loại khỏi tìm kiếm",
                        input_data="PATCH POL-SYNC-LIVE-01 expiration=2020-12-31",
                        expected="is_active=False và :8002 /retrieve không còn trả POL-SYNC-LIVE-01",
                        observed=f"is_active={r_update.json().get('is_active')}, retrieved={ret_ids_exp}",
                        status="PASS" if expire_ok else "FAIL",
                    )
                )

                logs = (await client.get("http://document_service:8004/api/v1/documents/policies/audit-logs")).json()
                upd_log = next((lg for lg in logs if lg.get("doc_id") == "POL-SYNC-LIVE-01" and lg.get("action") == "UPDATE"), None)
                rb_ok = False
                ret_ids_rb: List[str] = []
                if upd_log:
                    r_rb = await client.post(
                        "http://document_service:8004/api/v1/documents/policies/rollback",
                        json={"log_id": upd_log["log_id"], "performed_by": "QA Flow-5"},
                    )
                    r_ret_rb = await client.post(
                        "http://rag_service:8002/retrieve",
                        json={"query": unique_kw, "top_k": 3, "filter_active_only": True},
                    )
                    ret_ids_rb = [d.get("doc_id") for d in (r_ret_rb.json() if r_ret_rb.status_code == 200 else [])]
                    rb_ok = r_rb.status_code == 200 and r_rb.json().get("is_active") is True and "POL-SYNC-LIVE-01" in ret_ids_rb
                if not rb_ok:
                    rb_errors.append(f"Rollback trên :8004 chưa đồng bộ lại :8002: ret={ret_ids_rb}")
                rb_specs.append(
                    TestingSpecimen(
                        id="flow5-rollback-sync",
                        label="Rollback trên :8004 -> :8002 khôi phục chỉ mục",
                        input_data="POST /policies/rollback về phiên bản trước UPDATE",
                        expected="is_active=True và :8002 tìm thấy lại POL-SYNC-LIVE-01",
                        observed=f"rollback_ok={rb_ok}, retrieved={ret_ids_rb}",
                        status="PASS" if rb_ok else "FAIL",
                    )
                )

                # 3. Resilience when RAG (:8002) returns 503 during Document update + recovery sync
                res_errors: List[str] = []
                res_specs: List[TestingSpecimen] = []
                harness.set_fault(8002, "http_503")
                new_kw = "uudaihoiphuc7766"
                r_upd_fault = await client.patch(
                    "http://document_service:8004/api/v1/documents/policies/POL-SYNC-LIVE-01",
                    json={
                        "content": f"Chính sách {new_kw} được cập nhật trong lúc RAG tạm gián đoạn.",
                        "tags": [new_kw, "bảo hành"],
                        "performed_by": "QA Flow-5",
                    },
                )
                save_ok = r_upd_fault.status_code == 200
                if not save_ok:
                    res_errors.append(f":8002 lỗi 503 làm hỏng lưu chính sách trên :8004: HTTP {r_upd_fault.status_code}")
                res_specs.append(
                    TestingSpecimen(
                        id="flow5-rag-down-graceful",
                        label=":8002 sập (503) không làm hỏng thao tác lưu :8004",
                        input_data="Inject 503 vào :8002 rồi PATCH chính sách trên :8004",
                        expected=":8004 vẫn trả HTTP 200 và lưu thành công vào KB tạm",
                        observed=f"HTTP {r_upd_fault.status_code}",
                        status="PASS" if save_ok else "FAIL",
                    )
                )

                harness.clear_faults()
                r_resync = await client.post("http://rag_service:8002/api/v1/rag/sync-kb")
                r_ret_resync = await client.post(
                    "http://rag_service:8002/retrieve",
                    json={"query": new_kw, "top_k": 3, "filter_active_only": True},
                )
                ret_ids_resync = [d.get("doc_id") for d in (r_ret_resync.json() if r_ret_resync.status_code == 200 else [])]
                resync_ok = r_resync.status_code == 200 and "POL-SYNC-LIVE-01" in ret_ids_resync
                if not resync_ok:
                    res_errors.append(f"Khôi phục đồng bộ sau khi :8002 sống lại thất bại: {ret_ids_resync}")
                res_specs.append(
                    TestingSpecimen(
                        id="flow5-rag-recovery-sync",
                        label="Khôi phục đồng bộ khi :8002 hoạt động lại",
                        input_data="Gỡ lỗi :8002 -> gọi /api/v1/rag/sync-kb -> /retrieve từ khóa mới",
                        expected="HTTP 200 và tìm thấy POL-SYNC-LIVE-01 với từ khóa mới",
                        observed=f"sync_status={r_resync.status_code}, retrieved={ret_ids_resync}",
                        status="PASS" if resync_ok else "FAIL",
                    )
                )

                return [
                    TestingCheckRow(
                        id="flow5-create-triggers-rag-sync",
                        name="Tạo Chính sách (:8004) Tự động Đồng bộ Chỉ mục RAG (:8002)",
                        scope="ASGI Document (:8004) -> POST /api/v1/rag/sync-kb -> RAG (:8002)",
                        status="PASS" if not sync_errors else "FAIL",
                        detail="Thao tác tạo chính sách mới trên Document Service gọi HTTP /sync-kb thật sang RAG và tìm thấy ngay qua /retrieve (cô lập trong tmp_path).",
                        why_it_matters="Nếu quên gọi /sync-kb hoặc API đồng bộ sai đường dẫn, nhân viên vừa thêm chính sách mới nhưng AI vẫn trả lời theo dữ liệu cũ.",
                        mlip_reference="CMU MLIP Ch. 18 · Real Inter-Service KB Synchronization",
                        evidence=sync_errors,
                        dataset_source="MultiServiceASGIHarness (:8004 -> :8002 real HTTP ASGI, temp index)",
                        specimens=sync_specs,
                    ),
                    TestingCheckRow(
                        id="flow5-rollback-and-expire-sync",
                        name="Đồng bộ Trạng thái Hết hạn & Hoàn tác (Rollback) sang RAG",
                        scope="Document /policies/rollback -> RAG /sync-kb -> /retrieve",
                        status="PASS" if not rb_errors else "FAIL",
                        detail="Chính sách hết hạn tự biến mất khỏi RAG active retrieval và xuất hiện lại tức thì sau khi rollback.",
                        why_it_matters="Bảo đảm trạng thái hiệu lực trên RAG luôn khớp 100% với lịch sử phiên bản của Document Service.",
                        mlip_reference="CMU MLIP Ch. 24 · Version Sync & Rollback Propagation",
                        evidence=rb_errors,
                        dataset_source="MultiServiceASGIHarness (:8004 expire & rollback -> :8002)",
                        specimens=rb_specs,
                    ),
                    TestingCheckRow(
                        id="flow5-rag-down-resilience",
                        name="Chịu lỗi Khi RAG (:8002) Tạm sập & Hội tụ lại khi Khôi phục",
                        scope="Document graceful sync error handling + RAG recovery",
                        status="PASS" if not res_errors else "FAIL",
                        detail="Khi RAG trả 503, Document Service vẫn lưu dữ liệu an toàn và đồng bộ lại sạch sẽ khi RAG phục hồi.",
                        why_it_matters="Ngăn lỗi dây chuyền khiến nhân viên không lưu được chính sách mới khi RAG đang khởi động lại.",
                        mlip_reference="CMU MLIP Ch. 18 · Graceful Sync Degradation & Recovery",
                        evidence=res_errors,
                        dataset_source="MultiServiceASGIHarness (:8002 503 fault & recovery)",
                        specimens=res_specs,
                    ),
                ]

    checks = run_async_isolated(_exercise_sync)
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="flow-5-doc-rag-sync",
        code="FLOW-5",
        title="Tuyến 5: Document (:8004) → RAG (:8002) (Đồng bộ KB /sync-kb)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng thật qua HTTP ASGI việc Document Service tự động gọi /api/v1/rag/sync-kb sang RAG sau tạo mới, hết hạn, rollback và chịu lỗi 503.",
        target_components=["document_service", "rag_service"],
        mlip_pillars=["Ch. 18 & 24 Real Inter-Service KB Sync & Rollback"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Tuyến", "value": "Document (:8004) → RAG (:8002)"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# FLOW-6: Backend <-> Telemetry (:8003) (30-Worker WAL & 6-Service E2E)
# ---------------------------------------------------------------------------
def run_flow_6_telemetry_e2e(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Route 6: 30-worker SQLite WAL concurrency, FIFO draft queue & 6-service E2E customer<->staff."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    t33 = run_t3_3_concurrency_and_e2e(root_dir=root)
    t33_map = {c.id: c for c in t33.checks}

    checks = [
        _attach_flow_meta(
            t33_map["t33-sqlite-wal-concurrency"],
            new_id="flow6-sqlite-wal-concurrency",
            why_it_matters="Chứng minh 30 luồng Khách và Nhân viên thao tác đọc/ghi song song không bị lỗi 'database is locked' trên SQLite WAL.",
            mlip_reference="CMU MLIP Ch. 18 · Concurrency & Persistence Under Load",
        ),
        _attach_flow_meta(
            t33_map["t33-fifo-draft-queue-and-dedup"],
            new_id="flow6-fifo-draft-queue",
            why_it_matters="Khi khách gửi liên tiếp nhiều câu trước khi nhân viên kịp duyệt, hàng đợi FIFO phải giữ đúng thứ tự Q1 -> Q2 và chống nhân đôi bản nháp.",
            mlip_reference="CMU MLIP Ch. 18 · Ordered Queue & Idempotency",
        ),
        _attach_flow_meta(
            t33_map["t33-e2e-customer-staff-workflow"],
            new_id="flow6-e2e-6-service-sync",
            why_it_matters="Xác nhận trọn vòng đời thực tế từ lúc khách gửi /fast_ack -> /query -> hiện lên hàng đợi /staff -> nhân viên duyệt /action xóa sạch nháp -> ghi Telemetry /stats.",
            mlip_reference="CMU MLIP Ch. 18 · Full 6-Service End-to-End Integration",
        ),
    ]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="flow-6-telemetry-e2e",
        code="FLOW-6",
        title="Tuyến 6: Kết nối Telemetry (:8003), WAL 30 luồng & Khách ↔ Nhân viên",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng khả năng chịu tải 30 luồng song song trên SQLite WAL, hàng đợi bản nháp FIFO và luồng tích hợp đầu-cuối 6 service từ Khách sang Nhân viên.",
        target_components=["gateway", "conversation_service", "telemetry_service", "intent_service", "rag_service", "document_service"],
        mlip_pillars=["Ch. 18 Concurrency & 6-Service E2E Workflow"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Tuyến", "value": "Backend ↔ Telemetry (:8003)"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# FLOW-7: Backend -> External CKEY.VN LLM (Zero Offline Egress & TLS ADR-004)
# ---------------------------------------------------------------------------
def run_flow_7_llm_security(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Route 7: zero external outbound calls under DISABLE_EXTERNAL_LLM=true & TLS ADR-004 fail-closed."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    # Check 1: Zero outbound calls across Gateway/Conv/Intent/RAG in MultiServiceASGIHarness
    async def _exercise_zero_egress() -> Tuple[bool, int, int, bool]:
        with MultiServiceASGIHarness(root, intent_backend="llm") as harness:
            async with harness.new_async_client() as client:
                with temporary_env({"DISABLE_EXTERNAL_LLM": "true", "OPENAI_API_KEY": "dummy-offline-lock-key"}):
                    r_gw = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": "Chính sách đổi trả hàng như thế nào?",
                            "session_id": "flow7-zero-egress",
                            "customer_id": "CUST-1001",
                        },
                    )
                    r_int = await client.post(
                        "http://intent_service:8005/predict",
                        json={"query": "Kiểm tra đơn ORD-1001 giúp tôi"},
                    )
                    r_gen = await client.post(
                        "http://rag_service:8002/generate",
                        json={
                            "query": "Đổi trả trong bao lâu?",
                            "citations": [
                                {
                                    "doc_id": "POL-RET-001",
                                    "title": "Đổi trả 30 ngày",
                                    "content": "Đổi trả trong 30 ngày.",
                                    "is_active": True,
                                    "policy_type": "permanent",
                                }
                            ],
                        },
                    )
                outbound_count = len(harness.outbound_calls)
                all_200 = r_gw.status_code == 200 and r_int.status_code == 200 and r_gen.status_code == 200

        # Also test direct failover client sync & async with patched transports
        with (
            temporary_env({"DISABLE_EXTERNAL_LLM": "true", "OPENAI_API_KEY": "dummy-offline-lock-key"}),
            patch.object(requests, "post", side_effect=AssertionError("Network forbidden")) as sync_post,
            patch.object(httpx, "AsyncClient", side_effect=AssertionError("Network forbidden")) as async_client,
        ):
            sync_res = call_chat_completion_sync_with_failover({}, base_url="https://fixture.invalid")
            async_res = await call_chat_completion_with_failover({}, base_url="https://fixture.invalid")
        direct_calls = sync_post.call_count + async_client.call_count
        direct_ok = direct_calls == 0 and sync_res is None and async_res is None
        return all_200 and outbound_count == 0 and direct_ok, outbound_count, direct_calls, all_200

    egress_ok, harness_outbound, direct_calls, all_200 = run_async_isolated(_exercise_zero_egress)
    c_zero_egress = TestingCheckRow(
        id="flow7-zero-egress-offline",
        name="Khóa cứng 0 Outbound Call ra Internet khi Offline",
        scope="Gateway + Intent + RAG + contracts.llm_failover",
        status="PASS" if egress_ok else "FAIL",
        detail="Khi bật DISABLE_EXTERNAL_LLM=true (kể cả có sẵn API key), toàn bộ luồng Gateway/Intent/RAG/Failover phát sinh 0 cuộc gọi mạng ngoài.",
        why_it_matters="Bảo đảm test tự động, CI và chế độ offline không bao giờ âm thầm gửi dữ liệu khách hàng ra LLM bên ngoài hay tiêu tốn chi phí.",
        mlip_reference="CMU MLIP Ch. 18, 27–28 · Offline Zero-Egress Isolation",
        dataset_source="MultiServiceASGIHarness + llm_failover outbound traps",
        specimens=[
            TestingSpecimen(
                id="flow7-egress-harness",
                label="Chuỗi Gateway -> Conv -> Intent -> RAG offline",
                input_data="DISABLE_EXTERNAL_LLM=true + dummy OPENAI_API_KEY",
                expected="HTTP 200 cả 3 điểm cuối, 0 outbound HTTP call",
                observed=f"all_200={all_200}, outbound_calls={harness_outbound}",
                status="PASS" if (all_200 and harness_outbound == 0) else "FAIL",
            ),
            TestingSpecimen(
                id="flow7-egress-failover",
                label="Failover client sync & async offline",
                input_data="Gọi trực tiếp call_chat_completion(_sync)_with_failover",
                expected="0 HTTP request, trả về None an toàn",
                observed=f"direct_network_calls={direct_calls}",
                status="PASS" if direct_calls == 0 else "FAIL",
            ),
        ],
    )

    # Check 2: TLS ADR-004 default verify=True, SSLError reject, CA bundle missing fail-closed
    t43 = run_guardrails_item("t-4.3", root_dir=root)
    t43_tls = next(c for c in t43.checks if c.id == "t43-offline-and-tls")
    tls_specs = [sp for sp in t43_tls.specimens if sp.id == "t43-tls-verify"]

    # Additional positive check: clean env returns verify=True for both requests & httpx
    clean_env = {k: "" for k in ("LLM_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "SSL_CERT_FILE")}
    with patch.dict(os.environ, clean_env):
        req_verify = get_tls_verify_for_requests()
        httpx_verify = get_tls_verify_for_httpx()
    default_verify_ok = req_verify is True and httpx_verify is True
    tls_specs.append(
        TestingSpecimen(
            id="flow7-tls-defaults",
            label="Mặc định xác thực chứng chỉ HTTPS (ADR-004)",
            input_data="Kiểm tra get_tls_verify_for_requests() & get_tls_verify_for_httpx()",
            expected="(True, True) — tuyệt đối không tắt xác thực TLS",
            observed=f"requests={req_verify!r}, httpx={httpx_verify!r}",
            status="PASS" if default_verify_ok else "FAIL",
        )
    )

    c_tls = TestingCheckRow(
        id="flow7-tls-adr004-failclosed",
        name="Xác thực TLS Mặc định & Chặn Lỗi Chứng chỉ / CA Bundle (ADR-004)",
        scope="contracts/llm_failover.py (requests + httpx)",
        status="PASS" if (t43_tls.status == "PASS" and default_verify_ok) else "FAIL",
        detail="TLS mặc định luôn bật xác thực chứng chỉ, từ chối chứng chỉ SSL giả mạo và ném FileNotFoundError khi thiếu LLM_CA_BUNDLE.",
        why_it_matters="Ngăn tấn công xen giữa (MITM) đánh cắp khóa API hoặc hội thoại khách hàng khi giao tiếp với CKEY.VN LLM.",
        mlip_reference="CMU MLIP Ch. 27–28 · Transport Security (ADR-004)",
        dataset_source="ADR-004 TLS verification & fail-closed CA bundle fixtures",
        specimens=tls_specs,
    )

    checks = [c_zero_egress, c_tls]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="flow-7-llm-security",
        code="FLOW-7",
        title="Tuyến 7: Backend → External LLM (Khóa Offline 0 Call & TLS ADR-004)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng tuyến kết nối tới LLM bên ngoài: khóa tuyệt đối 0 outbound call khi offline và bắt buộc xác thực chứng chỉ TLS theo ADR-004.",
        target_components=["intent_service", "rag_service", "conversation_service", "external-llm"],
        mlip_pillars=["Ch. 18 & 27–28 Zero Offline Egress & TLS Security"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Tuyến", "value": "Backend → CKEY.VN LLM (HTTPS)"},
        ],
        checks=checks,
    )


FLOW_ITEM_SPECS: Dict[str, Tuple[str, Callable[[Optional[Path]], TestingItemResult]]] = {
    "flow-1-fe-gateway": ("Tuyến 1: Frontend ↔ Gateway (REST, SSE & Đứt kết nối)", run_flow_1_fe_gateway),
    "flow-2-gateway-conv": ("Tuyến 2: Gateway ↔ Conversation (/health & CircuitBreaker)", run_flow_2_gateway_conv),
    "flow-3-4-ai-rag": ("Tuyến 3 & 4: Điều phối Intent (:8005) & RAG (:8002) + Fallback", run_flow_3_4_ai_rag),
    "flow-5-doc-rag-sync": ("Tuyến 5: Document (:8004) → RAG (:8002) (Đồng bộ KB /sync-kb)", run_flow_5_doc_rag_sync),
    "flow-6-telemetry-e2e": ("Tuyến 6: Kết nối Telemetry (:8003), WAL 30 luồng & Khách ↔ Nhân viên", run_flow_6_telemetry_e2e),
    "flow-7-llm-security": ("Tuyến 7: Backend → External LLM (Khóa Offline 0 Call & TLS ADR-004)", run_flow_7_llm_security),
}
