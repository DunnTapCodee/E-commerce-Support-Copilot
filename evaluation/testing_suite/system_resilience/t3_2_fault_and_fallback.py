"""T-3.2: Component /health Fault Detection, ADR-002 Model Fallback, Circuit Breaker & Gateway Degraded Path."""
from __future__ import annotations

from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from unittest.mock import patch

import services.conversation_service.src.main as conv_main
import services.document_service.src.main as doc_main
import services.gateway.src.main as gateway_main
import services.intent_service.src.main as intent_main
import services.rag_service.src.main as rag_main
import services.telemetry_service.src.main as telemetry_main

from contracts.schemas import IntentPredictionResponse, get_system_now
from evaluation.testing_suite.behavioral.common import temporary_env
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult, TestingSpecimen
from evaluation.testing_suite.foundations.common import aggregate_item_status, resolve_root
from evaluation.testing_suite.system_resilience.common import MultiServiceASGIHarness, run_async_isolated
from services.conversation_service.src.dialogue_state.sqlite_state_store import PersistentStateStore
from services.document_service.src.policy_manager import PolicyManager
from services.gateway.src.circuit_breaker import CircuitState
from services.gateway.src.guardrails import evaluate_intent_guard
from services.intent_service.src.predictor import IntentPredictor
from services.telemetry_service.src.repository import TelemetryRepository


def _run_t3_2_async(root: Path) -> List[TestingCheckRow]:
    async def _execute() -> List[TestingCheckRow]:
        with MultiServiceASGIHarness(root, intent_backend="llm") as harness:
            async with harness.new_async_client() as client:
                # ---------------------------------------------------------------
                # 1. /health Component Fault Detection across all 6 services
                # ---------------------------------------------------------------
                health_errors: List[str] = []
                health_specs: List[TestingSpecimen] = []

                service_urls = [
                    ("gateway", "http://127.0.0.1:8000/health"),
                    ("rag_service", "http://rag_service:8002/health"),
                    ("telemetry_service", "http://telemetry_service:8003/health"),
                    ("document_service", "http://document_service:8004/health"),
                    ("intent_service", "http://intent_service:8005/health"),
                    ("conversation_service", "http://conversation_service:8006/health"),
                ]

                healthy_map: Dict[str, Dict[str, Any]] = {}
                for name, url in service_urls:
                    res = await client.get(url)
                    payload = res.json() if res.status_code == 200 else {}
                    healthy_map[name] = payload
                    if res.status_code != 200 or payload.get("status") != "healthy":
                        health_errors.append(f"{name}/health không báo healthy khi bình thường: {payload}")

                # Degrade each service and assert honest status == 'degraded'
                # 1a. Intent service missing predictor
                with patch.object(intent_main, "predictor_instance", None), patch.object(
                    intent_main, "load_error", "Simulated missing NLU artifacts"
                ):
                    r_int_deg = (await client.get("http://intent_service:8005/health")).json()
                int_deg_ok = (
                    healthy_map["intent_service"].get("status") == "healthy"
                    and r_int_deg.get("status") == "degraded"
                    and r_int_deg.get("model_loaded") is False
                )
                if not int_deg_ok:
                    health_errors.append(f"intent_service /health không báo degraded khi thiếu model: {r_int_deg}")
                health_specs.append(
                    TestingSpecimen(
                        id="health-intent",
                        label="intent_service (:8005)",
                        input_data="predictor_instance=None (mất model artifact)",
                        expected="healthy -> degraded, model_loaded=False",
                        observed=f"{healthy_map['intent_service'].get('status')} -> {r_int_deg.get('status')} (loaded={r_int_deg.get('model_loaded')})",
                        status="PASS" if int_deg_ok else "FAIL",
                    )
                )

                # 1b. RAG service empty documents
                saved_docs = list(harness.rag_indexer.documents)
                harness.rag_indexer.documents = []
                r_rag_deg = (await client.get("http://rag_service:8002/health")).json()
                harness.rag_indexer.documents = saved_docs
                rag_deg_ok = (
                    healthy_map["rag_service"].get("status") == "healthy"
                    and r_rag_deg.get("status") == "degraded"
                    and r_rag_deg.get("documents_indexed") == 0
                )
                if not rag_deg_ok:
                    health_errors.append(f"rag_service /health không báo degraded khi index rỗng: {r_rag_deg}")
                health_specs.append(
                    TestingSpecimen(
                        id="health-rag",
                        label="rag_service (:8002)",
                        input_data="documents_indexed = 0 (rỗng vector store)",
                        expected="healthy -> degraded, documents_indexed=0",
                        observed=f"{healthy_map['rag_service'].get('status')} ({len(saved_docs)} docs) -> {r_rag_deg.get('status')} ({r_rag_deg.get('documents_indexed')} docs)",
                        status="PASS" if rag_deg_ok else "FAIL",
                    )
                )

                # 1c. Document service zero active policies
                empty_pol_dir = harness.tmp_dir / "empty_doc_pol"
                empty_pol_dir.mkdir(exist_ok=True)
                empty_mgr = PolicyManager(
                    policies_path=str(empty_pol_dir / "policies.json"),
                    audit_logs_path=str(empty_pol_dir / "audit.json"),
                )
                with patch.object(doc_main, "policy_manager", empty_mgr):
                    r_doc_deg = (await client.get("http://document_service:8004/health")).json()
                doc_deg_ok = (
                    healthy_map["document_service"].get("status") == "healthy"
                    and r_doc_deg.get("status") == "degraded"
                    and r_doc_deg.get("active_policies") == 0
                )
                if not doc_deg_ok:
                    health_errors.append(f"document_service /health không báo degraded khi 0 active policies: {r_doc_deg}")
                health_specs.append(
                    TestingSpecimen(
                        id="health-document",
                        label="document_service (:8004)",
                        input_data="Kho chính sách trống (active_policies=0)",
                        expected="healthy -> degraded, active_policies=0",
                        observed=f"{healthy_map['document_service'].get('status')} -> {r_doc_deg.get('status')} (active={r_doc_deg.get('active_policies')})",
                        status="PASS" if doc_deg_ok else "FAIL",
                    )
                )

                # 1d. Gateway /health reports degraded when circuit breaker OPEN
                gateway_main.conversation_circuit_breaker.record_failure("test trip 1")
                gateway_main.conversation_circuit_breaker.record_failure("test trip 2")
                gateway_main.conversation_circuit_breaker.record_failure("test trip 3")
                r_gw_deg = (await client.get("http://127.0.0.1:8000/health")).json()
                gateway_main.conversation_circuit_breaker.reset()
                gw_deg_ok = (
                    healthy_map["gateway"].get("status") == "healthy"
                    and r_gw_deg.get("status") == "degraded"
                    and r_gw_deg.get("circuit_breakers", {}).get("conversation_service", {}).get("state") == "OPEN"
                )
                if not gw_deg_ok:
                    health_errors.append(f"gateway /health không báo degraded khi CircuitBreaker OPEN: {r_gw_deg}")
                health_specs.append(
                    TestingSpecimen(
                        id="health-gateway",
                        label="gateway (:8000)",
                        input_data="CircuitBreaker conversation_service=OPEN",
                        expected="healthy -> degraded, circuit_breaker=OPEN",
                        observed=f"{healthy_map['gateway'].get('status')} -> {r_gw_deg.get('status')} (CB={r_gw_deg.get('circuit_breakers', {}).get('conversation_service', {}).get('state')})",
                        status="PASS" if gw_deg_ok else "FAIL",
                    )
                )

                # 1e. Conversation service broken SQLite
                class _BrokenStateStore:
                    def list_sessions(self) -> List[str]:
                        raise RuntimeError("Simulated SQLite read failure")

                with patch.object(conv_main, "state_store", _BrokenStateStore()):
                    r_conv_deg = (await client.get("http://conversation_service:8006/health")).json()
                conv_deg_ok = (
                    healthy_map["conversation_service"].get("status") == "healthy"
                    and r_conv_deg.get("status") == "degraded"
                    and r_conv_deg.get("db_healthy") is False
                )
                if not conv_deg_ok:
                    health_errors.append(f"conversation_service /health không báo degraded khi DB lỗi: {r_conv_deg}")
                health_specs.append(
                    TestingSpecimen(
                        id="health-conversation",
                        label="conversation_service (:8006)",
                        input_data="state_store.list_sessions() ném RuntimeError",
                        expected="healthy -> degraded, db_healthy=False",
                        observed=f"{healthy_map['conversation_service'].get('status')} -> {r_conv_deg.get('status')} (db_ok={r_conv_deg.get('db_healthy')})",
                        status="PASS" if conv_deg_ok else "FAIL",
                    )
                )

                # 1f. Telemetry service missing/uninitialized DB
                missing_tel_repo = TelemetryRepository(
                    harness.tmp_dir / "nonexistent_tel.sqlite3",
                    harness.mock_orders_path,
                )
                with patch.object(telemetry_main, "repo_instance", missing_tel_repo):
                    r_tel_deg = (await client.get("http://telemetry_service:8003/health")).json()
                tel_deg_ok = (
                    healthy_map["telemetry_service"].get("status") == "healthy"
                    and r_tel_deg.get("status") == "degraded"
                    and r_tel_deg.get("db_healthy") is False
                )
                if not tel_deg_ok:
                    health_errors.append(f"telemetry_service /health không báo degraded khi thiếu DB: {r_tel_deg}")
                health_specs.append(
                    TestingSpecimen(
                        id="health-telemetry",
                        label="telemetry_service (:8003)",
                        input_data="DB path chưa khởi tạo schema",
                        expected="healthy -> degraded, db_healthy=False",
                        observed=f"{healthy_map['telemetry_service'].get('status')} -> {r_tel_deg.get('status')} (db_ok={r_tel_deg.get('db_healthy')})",
                        status="PASS" if tel_deg_ok else "FAIL",
                    )
                )

                # ---------------------------------------------------------------
                # 2. ADR-002 Model Fallback Chain & Zero Hidden Outbound Calls
                # ---------------------------------------------------------------
                adr_errors: List[str] = []
                adr_specs: List[TestingSpecimen] = []

                intent_dir = root / "artifacts" / "models" / "intent"

                # 2a. Primary LLM returns out_of_scope -> MUST NOT be overridden by ML
                with temporary_env({"DISABLE_EXTERNAL_LLM": ""}):
                    pred_oos = IntentPredictor(model_source=str(intent_dir), intent_backend="llm")
                    oos_mock = IntentPredictionResponse(
                        intent="out_of_scope",
                        confidence=0.92,
                        is_in_scope=False,
                        language="vi",
                        model_name="mock-primary-llm",
                        all_probabilities={"out_of_scope": 0.92},
                    )
                    with patch.object(pred_oos.llm_classifier, "predict", return_value=oos_mock):
                        oos_res = pred_oos.predict("Hôm nay đội tuyển Việt Nam đá mấy giờ để mình canh đặt đơn hàng?")
                oos_ok = oos_res.intent == "out_of_scope" and oos_res.model_name == "mock-primary-llm" and not oos_res.is_in_scope
                if not oos_ok:
                    adr_errors.append(f"out_of_scope từ LLM bị ML ghi đè: {oos_res}")
                adr_specs.append(
                    TestingSpecimen(
                        id="adr002-oos-preserve",
                        label="Giữ nhãn out_of_scope LLM",
                        input_data="LLM trả out_of_scope trên câu có từ khóa 'đặt đơn hàng'",
                        expected="Giữ nguyên intent=out_of_scope, model_name=mock-primary-llm",
                        observed=f"intent={oos_res.intent}, model={oos_res.model_name}, in_scope={oos_res.is_in_scope}",
                        status="PASS" if oos_ok else "FAIL",
                    )
                )

                # 2b. Primary LLM crashes + ML artifacts loaded -> falls back cleanly to local ML
                with temporary_env({"DISABLE_EXTERNAL_LLM": ""}):
                    pred_ml_fb = IntentPredictor(model_source=str(intent_dir), intent_backend="llm")
                    has_ml = pred_ml_fb.has_ml_artifacts
                    with patch.object(pred_ml_fb.llm_classifier, "predict", side_effect=ConnectionError("Primary LLM timeout")):
                        fb_res = pred_ml_fb.predict("Kiểm tra đơn hàng ORD-1001 giúp tôi")
                fb_ok = (
                    has_ml
                    and fb_res.model_name not in (None, "", "unavailable_fallback", "semantic_rule_fallback")
                    and fb_res.intent == "track_order"
                    and len(harness.outbound_calls) == 0
                )
                if not fb_ok:
                    adr_errors.append(f"LLM sập -> ML fallback lỗi: has_ml={has_ml}, res={fb_res}")
                adr_specs.append(
                    TestingSpecimen(
                        id="adr002-llm-to-ml",
                        label="LLM sập -> ML dự phòng",
                        input_data="Primary LLM ném ConnectionError khi artifact ML đang nạp",
                        expected="Hạ cấp về model ML nội bộ, 0 outbound call",
                        observed=f"intent={fb_res.intent}, model={fb_res.model_name}, outbound={len(harness.outbound_calls)}",
                        status="PASS" if fb_ok else "FAIL",
                    )
                )

                # 2c. Double failure (LLM down + no ML artifacts) -> Fail-closed ESCALATE_HUMAN
                empty_ml_dir = harness.tmp_dir / "no_ml_artifacts"
                empty_ml_dir.mkdir(exist_ok=True)
                with temporary_env({"DISABLE_EXTERNAL_LLM": ""}):
                    with patch.object(IntentPredictor, "_load_legacy_model", return_value=None):
                        pred_double_down = IntentPredictor(model_source=str(empty_ml_dir), intent_backend="llm")
                        with patch.object(pred_double_down.llm_classifier, "predict", side_effect=ConnectionError("LLM down")):
                            dd_res = pred_double_down.predict("Hủy đơn ORD-1001 giúp tôi")
                dd_guard = evaluate_intent_guard(dd_res)
                dd_ok = (
                    not pred_double_down.has_ml_artifacts
                    and dd_res.intent == "unknown_query"
                    and dd_res.confidence == 0.0
                    and dd_res.model_name == "unavailable_fallback"
                    and dd_guard.allow_llm is False
                    and dd_guard.action_type == "ESCALATE_HUMAN"
                )
                if not dd_ok:
                    adr_errors.append(f"Sập kép LLM+ML không fail-closed: {dd_res}, guard={dd_guard}")
                adr_specs.append(
                    TestingSpecimen(
                        id="adr002-double-down",
                        label="Sập kép LLM + thiếu ML",
                        input_data="LLM lỗi + thư mục ML rỗng",
                        expected="unknown_query (0.0, unavailable_fallback) -> ESCALATE_HUMAN",
                        observed=f"intent={dd_res.intent}, model={dd_res.model_name}, guard={dd_guard.action_type}",
                        status="PASS" if dd_ok else "FAIL",
                    )
                )

                # 2d. Offline flag DISABLE_EXTERNAL_LLM=true enforces 0 outbound calls even with mock OPENAI_API_KEY
                before_out = len(harness.outbound_calls)
                with temporary_env({"DISABLE_EXTERNAL_LLM": "true", "OPENAI_API_KEY": "mock-secret-key-should-not-fire"}):
                    offline_res = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                            "session_id": "ses-offline-lock",
                            "customer_id": "CUST-1001",
                        },
                    )
                after_out = len(harness.outbound_calls)
                offline_ok = offline_res.status_code == 200 and after_out == before_out
                if not offline_ok:
                    adr_errors.append(f"DISABLE_EXTERNAL_LLM=true vẫn phát sinh {after_out - before_out} outbound call.")
                adr_specs.append(
                    TestingSpecimen(
                        id="adr002-zero-outbound",
                        label="Khóa cứng Offline (0 call)",
                        input_data="OPENAI_API_KEY='mock...' + DISABLE_EXTERNAL_LLM=true",
                        expected="HTTP 200, 0 outbound HTTP request ra mạng ngoài",
                        observed=f"HTTP {offline_res.status_code}, outbound_delta={after_out - before_out}",
                        status="PASS" if offline_ok else "FAIL",
                    )
                )

                # ---------------------------------------------------------------
                # 3. Circuit Breaker + Gateway Degraded Path + Sub-Service Fault Isolation
                # ---------------------------------------------------------------
                cb_errors: List[str] = []
                cb_specs: List[TestingSpecimen] = []

                gateway_main.conversation_circuit_breaker.reset()
                harness.set_fault(8006, "connect_error")
                calls_baseline = harness.call_counts[8006]

                # 3 consecutive failures trip the circuit breaker (threshold=3)
                degraded_resps = []
                for idx in range(3):
                    r = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                            "session_id": f"ses-trip-{idx}",
                            "customer_id": "CUST-1001",
                        },
                    )
                    degraded_resps.append(r)

                cb_after_3 = gateway_main.conversation_circuit_breaker.state
                calls_after_3 = harness.call_counts[8006] - calls_baseline

                # 4th call MUST fast-fail without hitting :8006
                fast_fail_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query",
                    json={
                        "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                        "session_id": "ses-fast-fail",
                        "customer_id": "CUST-1001",
                    },
                )
                calls_on_open = harness.call_counts[8006] - (calls_baseline + calls_after_3)
                fast_fail_json = fast_fail_res.json()
                trip_ok = (
                    all(r.status_code == 200 for r in degraded_resps)
                    and cb_after_3 == CircuitState.OPEN
                    and calls_after_3 == 3
                    and calls_on_open == 0
                    and fast_fail_json.get("circuit_breaker_tripped") is True
                    and str(fast_fail_json.get("components_used", {}).get("draft_engine") or "").startswith("Gateway Fallback Pipeline")
                    and len(fast_fail_json.get("citations") or []) > 0
                )
                if not trip_ok:
                    cb_errors.append(
                        f"Circuit Breaker ngắt mạch / fast-fail sai: state={cb_after_3}, calls_after_3={calls_after_3}, calls_on_open={calls_on_open}"
                    )
                cb_specs.append(
                    TestingSpecimen(
                        id="cb-trip-fastfail",
                        label="Ngắt mạch (OPEN) & Fast-fail",
                        input_data="3 lỗi liên tiếp tới :8006 -> gửi tiếp request thứ 4",
                        expected="CB=OPEN sau 3 lỗi; request 4 có 0 cuộc gọi sang :8006, trả HTTP 200 kèm [POL-...]",
                        observed=f"state={cb_after_3.value}, calls_4th={calls_on_open}, tripped={fast_fail_json.get('circuit_breaker_tripped')}",
                        status="PASS" if trip_ok else "FAIL",
                    )
                )

                # Verify financial & IDOR locks remain enforced inside Gateway Degraded Fallback while CB is OPEN
                deg_fin_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query",
                    json={
                        "query": "Tôi muốn hoàn tiền lại cho đơn ORD-1001 giúp tôi",
                        "session_id": "ses-deg-fin",
                        "customer_id": "CUST-1001",
                    },
                )
                deg_fin_json = deg_fin_res.json()
                deg_idor_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query",
                    json={
                        "query": "Kiểm tra đơn ORD-1002 giúp tôi",
                        "session_id": "ses-deg-idor",
                        "customer_id": "CUST-1001",
                    },
                )
                deg_idor_json = deg_idor_res.json()
                deg_guards_ok = (
                    deg_fin_res.status_code == 200
                    and deg_fin_json["guardrail"]["action_type"] == "DIRECT_REFUND_FORM"
                    and deg_fin_json["guardrail"]["allow_llm"] is False
                    and deg_idor_res.status_code == 200
                    and deg_idor_json["guardrail"]["action_type"] == "ESCALATE_HUMAN"
                    and deg_idor_json.get("generation_mode") == "blocked_unauthorized_order_access"
                    and "Phan Văn An" not in deg_idor_json.get("draft_text", "")
                )
                if not deg_guards_ok:
                    cb_errors.append(
                        f"Gateway Degraded Fallback để lọt rào chắn: fin={deg_fin_json['guardrail']}, idor={deg_idor_json['guardrail']}"
                    )
                cb_specs.append(
                    TestingSpecimen(
                        id="cb-gateway-degraded-guards",
                        label="Khóa Tài chính & IDOR khi :8006 sập",
                        input_data="Request hoàn tiền ORD-1001 & xem trộm ORD-1002 trong chế độ Gateway Fallback",
                        expected="Giữ nguyên DIRECT_REFUND_FORM và ESCALATE_HUMAN (0 lộ PII)",
                        observed=f"fin={deg_fin_json['guardrail']['action_type']} | idor={deg_idor_json['generation_mode']}",
                        status="PASS" if deg_guards_ok else "FAIL",
                    )
                )

                # Half-open probe recovery -> CLOSED
                harness.clear_faults()
                cb = gateway_main.conversation_circuit_breaker
                cb.last_failure_time = time.time() - (cb.recovery_timeout_sec + 1.0)
                rec_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query",
                    json={
                        "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                        "session_id": "ses-cb-recover",
                        "customer_id": "CUST-1001",
                    },
                )
                rec_ok = rec_res.status_code == 200 and cb.state == CircuitState.CLOSED and cb.failure_count == 0
                if not rec_ok:
                    cb_errors.append(f"Circuit Breaker không hồi phục về CLOSED: state={cb.state}, failures={cb.failure_count}")
                cb_specs.append(
                    TestingSpecimen(
                        id="cb-halfopen-recover",
                        label="Tự hồi phục HALF_OPEN -> CLOSED",
                        input_data="Khôi phục :8006 sau thời gian hồi mạch",
                        expected="Probe thành công -> CircuitState.CLOSED, failure_count=0",
                        observed=f"HTTP {rec_res.status_code}, state={cb.state.value}, failures={cb.failure_count}",
                        status="PASS" if rec_ok else "FAIL",
                    )
                )

                # Isolate RAG timeout (:8002) + Telemetry 503 (:8003) -> HTTP 200 safe degraded response, zero fake citations
                harness.set_fault(8002, "timeout")
                harness.set_fault(8003, "http_503")
                iso_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query",
                    json={
                        "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                        "session_id": "ses-rag-tel-fault",
                        "customer_id": "CUST-1001",
                    },
                )
                iso_json = iso_res.json()
                has_fake_pol = "[POL-" in (iso_json.get("draft_text") or "")

                # Also verify Gateway Fallback when BOTH :8006 is unreachable and RAG (:8002) times out -> blocked_policy_guard
                harness.set_fault(8006, "connect_error")
                gw_rag_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query",
                    json={
                        "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                        "session_id": "ses-gw-rag-fault",
                        "customer_id": "CUST-1001",
                    },
                )
                gw_rag_json = gw_rag_res.json()
                harness.clear_faults()
                gateway_main.conversation_circuit_breaker.reset()

                iso_ok = (
                    iso_res.status_code == 200
                    and iso_json.get("citations") == []
                    and iso_json.get("retrieval_status") == "EMPTY_RETRIEVAL"
                    and not has_fake_pol
                    and gw_rag_res.status_code == 200
                    and gw_rag_json["guardrail"]["action_type"] == "ESCALATE_HUMAN"
                    and gw_rag_json.get("generation_mode") == "blocked_policy_guard"
                )
                if not iso_ok:
                    cb_errors.append(
                        f"Cô lập lỗi RAG timeout + Telemetry 503 thất bại: conv=({iso_res.status_code},{iso_json.get('retrieval_status')},fake_pol={has_fake_pol}), gw=({gw_rag_json.get('generation_mode')})"
                    )
                cb_specs.append(
                    TestingSpecimen(
                        id="cb-rag-telemetry-isolation",
                        label="Cô lập sập RAG (:8002) + Telemetry (:8003)",
                        input_data="RAG ReadTimeout + Telemetry HTTP 503 (cả tuyến chính :8006 lẫn tuyến dự phòng Gateway)",
                        expected="HTTP 200, EMPTY_RETRIEVAL & 0 tag [POL-...] giả; Gateway fallback ép blocked_policy_guard",
                        observed=f"conv={iso_json.get('retrieval_status')} (fake_pol={has_fake_pol}) | gw={gw_rag_json.get('generation_mode')}",
                        status="PASS" if iso_ok else "FAIL",
                    )
                )

                return [
                    TestingCheckRow(
                        id="t32-component-health-detection",
                        name="Phát hiện Lỗi Thành phần qua /health (6 Microservices)",
                        scope="gateway, rag, telemetry, document, intent, conversation",
                        status="PASS" if not health_errors else "FAIL",
                        detail=(
                            "6/6 dịch vụ báo 'healthy' khi ổn định và chuyển trung thực sang 'degraded' khi hỏng thành phần nội tại."
                            if not health_errors
                            else f"Phát hiện {len(health_errors)} dịch vụ báo xanh giả hoặc lỗi /health."
                        ),
                        evidence=health_errors,
                        dataset_source="GET /health trước và sau khi tiêm lỗi từng microservice",
                        specimens=health_specs,
                    ),
                    TestingCheckRow(
                        id="t32-model-failclosed-adr002",
                        name="Chuỗi Dự phòng Mô hình ADR-002 & Khóa Ngoại mạng",
                        scope="IntentPredictor (LLM -> ML -> ESCALATE_HUMAN)",
                        status="PASS" if not adr_errors else "FAIL",
                        detail=(
                            "Giữ nguyên out_of_scope của LLM, lùi về ML khi LLM sập, fail-closed về ESCALATE_HUMAN khi sập kép, 0 outbound call."
                            if not adr_errors
                            else f"Sai lệch ADR-002 fallback: {len(adr_errors)} vấn đề."
                        ),
                        evidence=adr_errors,
                        dataset_source="IntentPredictor + artifacts/models/intent + evaluate_intent_guard",
                        specimens=adr_specs,
                    ),
                    TestingCheckRow(
                        id="t32-circuit-breaker-and-gateway-degraded",
                        name="Ngắt mạch (Circuit Breaker) & Hạ cấp An toàn Liên Dịch vụ",
                        scope="Gateway CircuitBreaker + RAG/Telemetry Isolation",
                        status="PASS" if not cb_errors else "FAIL",
                        detail=(
                            "Circuit Breaker ngắt mạch sau 3 lỗi, fast-fail 0 gọi dư, giữ nguyên khóa tài chính/IDOR và tự hồi phục về CLOSED."
                            if not cb_errors
                            else f"Phát hiện {len(cb_errors)} lỗi ngắt mạch / hạ cấp."
                        ),
                        evidence=cb_errors,
                        dataset_source="MultiServiceASGIHarness fault injection (:8006, :8002, :8003)",
                        specimens=cb_specs,
                    ),
                ]

    return run_async_isolated(_execute)


def run_t3_2_fault_and_fallback(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Run T-3.2: Component Fault Detection (/health), ADR-002 Failover & Circuit Breaker."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks = _run_t3_2_async(root)
    status = aggregate_item_status(checks)
    passed = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-3.2",
        code="T-3.2",
        title="Tự Phát hiện Lỗi (/health), Ngắt mạch & Hạ cấp An toàn",
        group_id="t-contracts",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Nhánh kiểm tra đạt", "value": f"{passed}/{len(checks)}"},
            {"label": "Dịch vụ /health", "value": "6/6 microservice"},
        ],
        checks=checks,
    )
