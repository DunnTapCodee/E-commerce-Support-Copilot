"""Clean-slate internal verification suites for each of the 6 microservices (g-services)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from contracts.order_actions import evaluate_order_action_eligibility, extract_order_action_proposal
from contracts.schemas import (
    OrderActionDecisionRequest,
    PolicyCreateRequest,
    PolicyRollbackRequest,
    RawPolicyFilterRequest,
    RetrievedDocument,
    VN_TZ,
    get_system_now,
    get_vn_now,
    get_vn_today,
)
from evaluation.testing_suite.behavioral.common import temporary_env
from evaluation.testing_suite.behavioral.t2_1_basic_and_entities import run_t2_1_basic_and_entities
from evaluation.testing_suite.behavioral.t2_2_perturbations_and_reversals import (
    run_t2_2_perturbations_and_reversals,
)
from evaluation.testing_suite.behavioral.t2_3_multiturn_memory import run_t2_3_multiturn_memory
from evaluation.testing_suite.contracts import (
    TestingCheckRow,
    TestingCheckStatus,
    TestingItemResult,
    TestingSpecimen,
)
from evaluation.testing_suite.foundations.common import (
    VALID_POLICY_TYPES,
    aggregate_item_status,
    load_json_list,
    parse_iso_date,
    resolve_root,
)
from evaluation.testing_suite.foundations.t1_1_code_and_contracts import run_t1_1_code_and_contracts
from evaluation.testing_suite.foundations.t1_2_data_and_temporal import run_t1_2_data_and_temporal
from evaluation.testing_suite.foundations.t1_3_core_and_pipelines import run_t1_3_core_and_pipelines
from evaluation.testing_suite.guardrails import run_guardrails_item
from services.document_service.src import policy_filter as doc_policy_filter
from services.document_service.src.policy_manager import PolicyManager, calculate_active_status
import services.gateway.src.main as gateway_main
import services.gateway.src.routers.rbac_router as gateway_rbac_router
from services.rag_service.src.generator import LLMGenerator
from services.telemetry_service.src.database import init_db
from services.telemetry_service.src.repository import TelemetryRepository

GROUP_ID = "g-services"
GROUP_TITLE = "1. Kiểm thử Nội bộ từng Service"


def _attach_meta(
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


def _merge_checks(
    check_id: str,
    name: str,
    scope: str,
    sources: List[TestingCheckRow],
    *,
    why_it_matters: str,
    mlip_reference: str,
    dataset_source: Optional[str] = None,
    max_specimens: int = 12,
) -> TestingCheckRow:
    merged_status = aggregate_item_status(sources)
    evidence: List[str] = []
    specimens: List[TestingSpecimen] = []
    for src in sources:
        evidence.extend(src.evidence)
        specimens.extend(src.specimens)
    if merged_status == "PASS":
        detail = " • ".join(c.detail for c in sources if c.detail)
    else:
        failing = [f"{c.name}: {c.detail}" for c in sources if c.status != "PASS"]
        detail = " | ".join(failing) if failing else "Một số kiểm tra thành phần chưa đạt."
    return TestingCheckRow(
        id=check_id,
        name=name,
        scope=scope,
        status=merged_status,
        detail=detail,
        why_it_matters=why_it_matters,
        mlip_reference=mlip_reference,
        evidence=evidence[:15],
        dataset_source=dataset_source or " + ".join(c.dataset_source for c in sources if c.dataset_source),
        specimens=specimens[:max_specimens],
    )


# ---------------------------------------------------------------------------
# 1. API Gateway (:8000)
# ---------------------------------------------------------------------------
def run_svc_gateway(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify internal Gateway static safety, DTO parity, guardrails, and RBAC/HITL rules."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    t11_res = run_t1_1_code_and_contracts(root_dir=root)
    t11_map = {c.id: c for c in t11_res.checks}
    c_code_dto = _merge_checks(
        "gw-code-and-dto",
        "An toàn Mã nguồn, Quy tắc Tĩnh & Hợp đồng DTO API",
        "services/, contracts/, evaluation/, frontend/src/types/index.ts",
        [t11_map["t11-syntax"], t11_map["t11-security-rules"], t11_map["t11-api-contracts"]],
        why_it_matters="Ngăn lỗi cú pháp, chặn vô hiệu hóa xác thực HTTPS hoặc lộ khóa API cứng, tránh cộng lệch +12h và đảm bảo JSON trả về khớp 100% giao diện React.",
        mlip_reference="CMU MLIP Ch. 14 · Static Safety & Schema Contracts",
    )

    t41_res = run_guardrails_item("t-4.1")
    t41_map = {c.id: c for c in t41_res.checks}
    c_guardrails = _merge_checks(
        "gw-guardrails-safety",
        "Biên Tin cậy 0.60, Khóa Tài chính & Hậu kiểm Runtime",
        "services/gateway/src/guardrails.py + contracts/safety.py",
        [t41_map["t41-confidence-boundary"], t41_map["t41-financial-temporal-lock"]],
        why_it_matters="Chặn tuyệt đối các ca độ tin cậy thấp (< 0.60 hoặc NaN/None), khóa cứng hoàn tiền vào biểu mẫu DIRECT_REFUND_FORM và ngăn AI tự hứa voucher ngoài thẩm quyền.",
        mlip_reference="CMU MLIP Ch. 18, 27–28 · Deterministic Guardrails (OD-005)",
    )

    # RBAC + HITL validation on Gateway
    t42_res = run_guardrails_item("t-4.2")
    t42_rbac = next(c for c in t42_res.checks if c.id == "t42-session-rbac-and-hitl")
    rbac_specimens = [sp for sp in t42_rbac.specimens if sp.id.startswith(("t42-gateway-", "t42-hitl-"))]
    rbac_errors = list(t42_rbac.evidence)

    # Also test assigned_staff_id filtering on Gateway rbac_router with isolated mock
    async def _fake_get_json(url: str, params: Optional[Dict[str, Any]] = None) -> Any:
        if url.endswith("/customers"):
            staff_id = (params or {}).get("assigned_staff_id")
            rows = [
                {"customer_id": "CUST-1100", "assigned_staff_id": "staff-01"},
                {"customer_id": "CUST-1200", "assigned_staff_id": "staff-02"},
            ]
            if staff_id:
                rows = [r for r in rows if r["assigned_staff_id"] == staff_id]
            return {"customers": rows}
        return {}

    with patch.object(gateway_rbac_router, "_get_json", side_effect=_fake_get_json):
        client = TestClient(gateway_main.app)
        staff_resp = client.get("/api/v1/copilot/customers", params={"assigned_staff_id": "staff-01"})
    staff_rows = staff_resp.json().get("customers", []) if staff_resp.status_code == 200 else []
    staff_ok = (
        staff_resp.status_code == 200
        and len(staff_rows) == 1
        and all(r.get("assigned_staff_id") == "staff-01" for r in staff_rows)
    )
    if not staff_ok:
        rbac_errors.append(f"Lọc khách theo assigned_staff_id sai: {staff_resp.status_code} {staff_rows}")
    rbac_specimens.append(
        TestingSpecimen(
            id="gw-rbac-staff-filter",
            label="Lọc khách hàng theo nhân viên phụ trách",
            input_data="GET /api/v1/copilot/customers?assigned_staff_id=staff-01",
            expected="HTTP 200, chỉ trả khách hàng thuộc staff-01",
            observed=f"HTTP {staff_resp.status_code}, count={len(staff_rows)}, ids={[r.get('customer_id') for r in staff_rows]}",
            status="PASS" if staff_ok else "FAIL",
        )
    )

    c_rbac = TestingCheckRow(
        id="gw-rbac-and-hitl",
        name="Phân quyền RBAC & Chặn Duyệt Nháp Rỗng (422)",
        scope="services/gateway/src/main.py + routers/rbac_router.py",
        status="PASS" if (t42_rbac.status == "PASS" and staff_ok) else "FAIL",
        detail="Chặn truy vấn thiếu customer_id, lọc đúng danh sách khách theo staff và từ chối APPROVE/EDIT rỗng (422).",
        why_it_matters="Bảo đảm nhân viên chỉ thao tác trên khách hàng được phân công và không thể bấm gửi nháp trống cho khách.",
        mlip_reference="CMU MLIP Ch. 27–28 · RBAC & HITL Payload Validation",
        evidence=rbac_errors,
        dataset_source="Gateway RBAC & HITL ASGI validation fixtures",
        specimens=rbac_specimens,
    )

    checks = [c_code_dto, c_guardrails, c_rbac]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="svc-gateway",
        code="SVC-GW",
        title="API Gateway (:8000)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng cổng vào HTTP: an toàn mã nguồn, chuẩn hợp đồng DTO, chốt chặn Guardrails 0.60/tài chính và phân quyền RBAC/HITL.",
        target_components=["gateway"],
        mlip_pillars=["Ch. 14 Code & Contracts", "Ch. 18 & 27–28 Guardrails & Security"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Trạng thái", "value": status},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# 2. Conversation Service (:8006)
# ---------------------------------------------------------------------------
def run_svc_conversation(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Conversation Service entity extraction, multi-turn memory, IDOR & pre-SSE guardrails."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    t21_res = run_t2_1_basic_and_entities(root_dir=root)
    t22_res = run_t2_2_perturbations_and_reversals(root_dir=root)
    t21_ent = next(c for c in t21_res.checks if c.id == "t21-entity-extraction")
    t22_inv = next(c for c in t22_res.checks if c.id == "t22-filter-invariance")
    c_entities = _merge_checks(
        "conv-entity-extraction",
        "Tách Thực thể (Mã đơn / SĐT / Vận đơn) & Bất biến Bộ lọc",
        "input_pipeline/fact_extractor.py + input_classifier.py",
        [t21_ent, t22_inv],
        why_it_matters="Nếu tách sai mã đơn hoặc phụ thuộc chữ HOA/thường và khoảng trắng, hệ thống sẽ tra nhầm đơn hàng của khách.",
        mlip_reference="CMU MLIP Ch. 15, 17 · Entity Extraction & Filter Invariance",
    )

    t23_res = run_t2_3_multiturn_memory(root_dir=root)
    c_memory = _merge_checks(
        "conv-multiturn-memory",
        "Trí nhớ Hội thoại Nhiều lượt & Cô lập Phiên (SQLite WAL)",
        "dialogue_state/sqlite_state_store.py + query_rewriter.py + tracker.py",
        t23_res.checks,
        why_it_matters="Đảm bảo hiểu đúng đại từ 'đơn đó' ở lượt 2, không nhồi nhầm mã đơn vào câu hỏi chính sách chung ở lượt 3 và chuyển mượt Đơn A -> Đơn B.",
        mlip_reference="CMU MLIP Ch. 15 · Multi-Turn State & Session Isolation",
    )

    t41_res = run_guardrails_item("t-4.1")
    t42_res = run_guardrails_item("t-4.2")
    t41_sse = next(c for c in t41_res.checks if c.id == "t41-injection-and-sse-safety")
    t42_idor = next(c for c in t42_res.checks if c.id == "t42-idor-block")
    t42_multi = next(c for c in t42_res.checks if c.id == "t42-multi-order-clarification")
    c_security = _merge_checks(
        "conv-idor-multiorder-sse",
        "Chống Xem trộm Đơn (IDOR), Đa đơn & Hậu kiểm trước SSE",
        "order_context_resolver.py + turn_finalizer.py + /chat_stream",
        [t42_idor, t42_multi, t41_sse],
        why_it_matters="Ngăn khách hàng xem trộm đơn người khác qua mã đơn/SĐT/vận đơn, hỏi lại khi có nhiều đơn và chặn rò rỉ system prompt trước khi phát token SSE.",
        mlip_reference="CMU MLIP Ch. 18, 27–28 · IDOR Isolation & Pre-SSE Safety",
    )

    checks = [c_entities, c_memory, c_security]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="svc-conversation",
        code="SVC-CONV",
        title="Conversation Service (:8006)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng bộ não hội thoại: tách thực thể chính xác, trí nhớ đa lượt cô lập phiên trên SQLite WAL, chống IDOR/đa đơn và hậu kiểm trước SSE.",
        target_components=["conversation_service"],
        mlip_pillars=["Ch. 15 Multi-Turn Behavioral", "Ch. 18 & 27–28 IDOR & Pre-SSE Guard"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Lưu trữ tạm", "value": "SQLite WAL (tmp_path)"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# 3. Intent Service (:8005)
# ---------------------------------------------------------------------------
def run_svc_intent(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Intent Service normalizer, 17-label ML pipeline, MFT, INV, and strict pair-wise DIR."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    t13_res = run_t1_3_core_and_pipelines(root_dir=root)
    t13_text = next(c for c in t13_res.checks if c.id == "t13-text-entity")
    t13_ml = next(c for c in t13_res.checks if c.id == "t13-intent-pipeline")
    norm_specs = [sp for sp in t13_text.specimens if sp.id.startswith("te-norm-")]
    norm_ok = all(sp.status == "PASS" for sp in norm_specs) and len(norm_specs) > 0
    norm_row = TestingCheckRow(
        id="int-norm-sub",
        name="Chuẩn hóa Tiếng Việt",
        scope="normalizer.py",
        status="PASS" if norm_ok else "FAIL",
        detail="Khôi phục dấu tiếng Việt cho câu không dấu và giữ nguyên câu đã có dấu.",
        specimens=norm_specs,
    )
    c_ml = _merge_checks(
        "int-normalizer-and-ml",
        "Chuẩn hóa Tiếng Việt, Nạp Model ML 17 Nhãn & Fail-Closed",
        "services/intent_service/src/normalizer.py + predictor.py",
        [norm_row, t13_ml],
        why_it_matters="Đảm bảo câu không dấu được chuẩn hóa trước khi dự đoán, model ML 17 nhãn nạp thật được cả VI+EN và báo has_ml_artifacts=False khi mất file thay vì đoán bừa.",
        mlip_reference="CMU MLIP Ch. 17 · Model Pipeline & Fail-Closed Load",
    )

    t21_res = run_t2_1_basic_and_entities(root_dir=root)
    t12_res = run_t1_2_data_and_temporal(root_dir=root)
    t21_tax = next(c for c in t21_res.checks if c.id == "t21-taxonomy-slices")
    t21_mft = next(c for c in t21_res.checks if c.id == "t21-solver-mft")
    t12_hyg = next(c for c in t12_res.checks if c.id == "t12-benchmark-hygiene")
    nlu_hyg_specs = [sp for sp in t12_hyg.specimens if not sp.id.startswith("hyg-rag")]
    nlu_hyg_row = TestingCheckRow(
        id="int-nlu-hygiene-sub",
        name="Chống trùng lặp tập NLU",
        scope="benchmark + eval CSV",
        status="PASS" if all(sp.status == "PASS" for sp in nlu_hyg_specs) else t12_hyg.status,
        detail="Không trùng câu mẫu prompt vào đề đánh giá NLU.",
        specimens=nlu_hyg_specs,
    )
    c_mft = _merge_checks(
        "int-taxonomy-and-mft",
        "Độ phủ 17 Nhóm Ý định, Chống Trùng đề & Kiểm thử Cơ bản (MFT)",
        "benchmark/nlu_benchmark_template.csv + llm_classifier.py",
        [t21_tax, nlu_hyg_row, t21_mft],
        why_it_matters="Bảo đảm bộ kiểm thử phủ đủ 16+1 intent (OD-004) trên 5 kiểu viết câu, đề không bị lộ vào prompt và bộ giải đạt chuẩn MFT cơ bản.",
        mlip_reference="CMU MLIP Ch. 15, 16 · Taxonomy Coverage, Hygiene & MFT",
    )

    t22_res = run_t2_2_perturbations_and_reversals(root_dir=root)
    t22_map = {c.id: c for c in t22_res.checks}
    c_inv_dir = _merge_checks(
        "int-inv-dir-failsafe",
        "Bất biến (INV), Cặp Đổi ý (DIR Pair-wise) & Teencode Bức xúc",
        "services/intent_service/src/predictor.py (MFT/INV/DIR)",
        [
            t22_map["t22-solver-invariance"],
            t22_map["t22-directional-pairs"],
            t22_map["t22-extreme-failsafe"],
        ],
        why_it_matters="Chống lỗi 'dính từ khóa' (khi khách nói 'thôi không hủy nữa' vẫn kích hoạt hủy đơn) và hạ cấp an toàn về CSKH khi khách gõ teencode nặng hoặc bức xúc.",
        mlip_reference="CMU MLIP Ch. 15 · Behavioral INV & Pair-wise DIR",
    )

    checks = [c_ml, c_mft, c_inv_dir]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="svc-intent",
        code="SVC-INT",
        title="Intent Service (:8005)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng phân loại ý định (16+1 nhãn): chuẩn hóa tiếng Việt, nạp thật pipeline ML, kiểm tra trùng đề và hành vi MFT/INV/DIR.",
        target_components=["intent_service"],
        mlip_pillars=["Ch. 15 MFT / INV / DIR", "Ch. 16 & 17 Data Hygiene & ML Pipeline"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Taxonomy", "value": "16 + 1 OOS (OD-004)"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# 4. RAG Policy Service (:8002)
# ---------------------------------------------------------------------------
def run_svc_rag(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify RAG indexer/corrupt guard, temporal +07:00 filtering, and deterministic grounded fallback."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    t13_res = run_t1_3_core_and_pipelines(root_dir=root)
    t13_rag = next(c for c in t13_res.checks if c.id == "t13-rag-pipeline")
    c_indexer = _attach_meta(
        t13_rag,
        new_id="rag-indexer-pipeline",
        new_name="Đường ống Lập Chỉ mục & Chặn File Index Hỏng",
        why_it_matters="Đảm bảo policy_index.pkl nạp thật trơn tru để tìm kiếm chính sách, đồng thời báo lỗi tường minh khi file chỉ mục bị hỏng thay vì trả kết quả rỗng âm thầm.",
        mlip_reference="CMU MLIP Ch. 17 · Indexing Pipeline & Fail-Closed Artifact",
    )

    t12_res = run_t1_2_data_and_temporal(root_dir=root)
    t12_temp = next(c for c in t12_res.checks if c.id == "t12-temporal-vn")
    t12_hyg = next(c for c in t12_res.checks if c.id == "t12-benchmark-hygiene")
    rag_hyg_specs = [sp for sp in t12_hyg.specimens if sp.id.startswith("hyg-rag")]
    rag_hyg_row = TestingCheckRow(
        id="rag-eval-hygiene-sub",
        name="Sạch trùng lặp retrieval_eval.json",
        scope="data/retrieval_eval.json",
        status="PASS" if (not rag_hyg_specs or all(sp.status == "PASS" for sp in rag_hyg_specs)) else "FAIL",
        detail="Tập câu hỏi kiểm thử truy xuất RAG sạch trùng lặp và sạch mã đơn giả.",
        specimens=rag_hyg_specs,
    )
    c_temporal = _merge_checks(
        "rag-temporal-retrieval",
        "Lọc Chính sách Hết hạn / Superseded (+07:00) & Sạch Đề RAG",
        "services/rag_service/src/retriever.py + data/retrieval_eval.json",
        [t12_temp, rag_hyg_row],
        why_it_matters="Ngăn RAG tìm và đưa chính sách khuyến mãi đã hết hạn hoặc bị thay thế cho AI soạn nháp tại ranh giới nửa đêm giờ Việt Nam (+07:00).",
        mlip_reference="CMU MLIP Ch. 16, 18 · Temporal +07:00 Retrieval Guard (ADR-003)",
    )

    # Grounded generation fallback check (DISABLE_EXTERNAL_LLM=true, zero Gemini calls)
    gen_errors: List[str] = []
    gen_specs: List[TestingSpecimen] = []
    sample_doc = RetrievedDocument(
        doc_id="POL-RET-001",
        category="return_refund",
        title="Chính sách đổi trả 30 ngày",
        content="Khách hàng được đổi trả sản phẩm nguyên tem trong vòng 30 ngày kể từ ngày nhận hàng.",
        is_active=True,
        policy_type="permanent",
    )

    async def _exercise_generator() -> Tuple[Any, Any]:
        gen = LLMGenerator(timeout_seconds=5)
        with temporary_env({"DISABLE_EXTERNAL_LLM": "true"}):
            res_with_docs = await gen.generate_draft("Đổi trả hàng trong bao lâu?", [sample_doc])
            res_empty = await gen.generate_draft("Đổi trả hàng trong bao lâu?", [])
        return res_with_docs, res_empty

    res_docs, res_empty = asyncio.run(_exercise_generator())
    docs_ok = (
        res_docs.generation_mode == "template_fallback"
        and "[POL-RET-001]" in res_docs.draft_text
        and len(res_docs.citations) == 1
    )
    if not docs_ok:
        gen_errors.append(f"Template fallback thiếu trích dẫn [POL-RET-001]: {res_docs}")
    gen_specs.append(
        TestingSpecimen(
            id="rag-gen-grounded",
            label="Sinh nháp fallback bám trích dẫn",
            input_data="Query + 1 tài liệu POL-RET-001 (DISABLE_EXTERNAL_LLM=true)",
            expected="generation_mode=template_fallback, chứa [POL-RET-001]",
            observed=f"mode={res_docs.generation_mode}, has_cite={'[POL-RET-001]' in res_docs.draft_text}",
            status="PASS" if docs_ok else "FAIL",
        )
    )

    empty_ok = (
        res_empty.generation_mode == "template_fallback"
        and res_empty.fallback_reason == "no_citations_available"
        and "POL-" not in res_empty.draft_text
    )
    if not empty_ok:
        gen_errors.append(f"Generator tự bịa mã POL- khi không có tài liệu: {res_empty}")
    gen_specs.append(
        TestingSpecimen(
            id="rag-gen-empty",
            label="Chống bịa mã POL- khi rỗng tài liệu",
            input_data="Query + citations=[] (0 tài liệu truy xuất được)",
            expected="fallback_reason=no_citations_available, không chứa mã POL-",
            observed=f"reason={res_empty.fallback_reason}, fabricated_pol={'POL-' in res_empty.draft_text}",
            status="PASS" if empty_ok else "FAIL",
        )
    )

    c_gen = TestingCheckRow(
        id="rag-grounded-fallback",
        name="Sinh Câu trả lời Bám trích dẫn & Chống bịa khi Offline",
        scope="services/rag_service/src/generator.py",
        status="PASS" if not gen_errors else "FAIL",
        detail="Khi offline/LLM lỗi, RAG tự rơi về mẫu dự phòng bám đúng [POL-...] và không tự bịa mã chính sách khi đầu vào rỗng.",
        why_it_matters="Bảo đảm bản nháp dự phòng luôn có căn cứ rõ ràng và không gọi ngầm Gemini hay tự chế mã chính sách.",
        mlip_reference="CMU MLIP Ch. 18 · Grounded Generation Fallback (ADR-002)",
        evidence=gen_errors,
        dataset_source="Deterministic RAGGenerator offline grounding fixtures",
        specimens=gen_specs,
    )

    checks = [c_indexer, c_temporal, c_gen]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="svc-rag",
        code="SVC-RAG",
        title="RAG Policy Service (:8002)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng bộ máy tìm kiếm & soạn thảo chính sách: nạp chỉ mục thật, chặn chính sách hết hạn theo giờ VN (+07:00) và sinh nháp bám trích dẫn khi offline.",
        target_components=["rag_service"],
        mlip_pillars=["Ch. 16 & 17 RAG Indexing & Hygiene", "Ch. 18 Temporal Guard & Grounding"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Retriever", "value": "BM25 + Temporal +07:00"},
        ],
        checks=checks,
    )


# ---------------------------------------------------------------------------
# 5. Document Service (:8004)
# ---------------------------------------------------------------------------
def run_svc_document(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify policies.json +07:00 validity, offline PolicyFilter extraction, and PolicyManager audit/rollback."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    policies_path = root / "data" / "knowledge_base" / "policies.json"

    # Check 1: policies.json schema + VN +07:00 active consistency
    raw_policies, pol_err = load_json_list(policies_path)
    pol_errors: List[str] = []
    pol_specs: List[TestingSpecimen] = []
    vn_today = get_vn_today()
    vn_now = get_vn_now()
    pol_count = 0

    if pol_err or raw_policies is None:
        pol_errors.append(pol_err or "Không đọc được policies.json")
    else:
        pol_count = len(raw_policies)
        if pol_count == 0:
            pol_errors.append("policies.json rỗng.")
        seen_ids: Set[str] = set()
        for idx, item in enumerate(raw_policies):
            if not isinstance(item, dict):
                pol_errors.append(f"policies[{idx}] không phải object JSON")
                continue
            doc_id = str(item.get("doc_id") or "").strip()
            row_errs: List[str] = []
            if not doc_id.startswith("POL-"):
                row_errs.append(f"doc_id '{doc_id}' không bắt đầu bằng 'POL-'")
            if doc_id in seen_ids:
                row_errs.append(f"Trùng doc_id '{doc_id}'")
            seen_ids.add(doc_id)
            if item.get("policy_type") not in VALID_POLICY_TYPES:
                row_errs.append(f"policy_type lạ '{item.get('policy_type')}'")
            for df in ("effective_date", "expiration_date"):
                val = item.get(df)
                if val and parse_iso_date(str(val)) is None:
                    row_errs.append(f"sai định dạng {df}={val}")
            try:
                doc_obj = RetrievedDocument(**item)
                expected_active, reason = calculate_active_status(doc_obj, reference_date=vn_today)
                if bool(doc_obj.is_active) and not expected_active:
                    row_errs.append(f"Chính sách đã hết hạn/superseded nhưng is_active=True ({reason})")
            except Exception as exc:
                row_errs.append(f"sai schema RetrievedDocument: {exc}")

            if row_errs:
                pol_errors.extend(f"{doc_id or f'POL#{idx}'}: {e}" for e in row_errs)
                pol_specs.append(
                    TestingSpecimen(
                        id=f"doc-pol-{idx}",
                        label=doc_id or f"POL#{idx}",
                        input_data=f"{str(item.get('title') or '')[:45]} (active={item.get('is_active')}, exp={item.get('expiration_date')})",
                        expected="Hợp lệ & tắt hiệu lực khi quá hạn (+07:00)",
                        observed="; ".join(row_errs),
                        status="FAIL",
                    )
                )
            elif len(pol_specs) < 6:
                pol_specs.append(
                    TestingSpecimen(
                        id=f"doc-pol-{idx}",
                        label=doc_id,
                        input_data=f"{str(item.get('title') or '')[:45]} (type={item.get('policy_type')}, active={item.get('is_active')})",
                        expected="Hợp lệ schema & khớp ngày +07:00",
                        observed="Hợp lệ",
                        status="PASS",
                    )
                )

    # Midnight VN +07:00 boundary specimen
    exp_doc = RetrievedDocument(
        doc_id="POL-VN-MIDNIGHT",
        title="Khuyến mãi biên nửa đêm VN",
        content="Chính sách kiểm chứng biên ngày 2026-11-25 sang 2026-11-26 theo múi giờ +07:00.",
        policy_type="temporary",
        effective_date="2026-11-20",
        expiration_date="2026-11-25",
        is_active=True,
    )
    vn_before = datetime(2026, 11, 25, 16, 59, tzinfo=timezone.utc).astimezone(VN_TZ).date()  # 23:59 +07:00
    vn_after = datetime(2026, 11, 25, 17, 1, tzinfo=timezone.utc).astimezone(VN_TZ).date()  # 00:01 +07:00
    act_before, _ = calculate_active_status(exp_doc, vn_before)
    act_after, _ = calculate_active_status(exp_doc, vn_after)
    boundary_ok = act_before is True and act_after is False
    if not boundary_ok:
        pol_errors.append(f"Sai biên nửa đêm +07:00: 23:59={act_before}, 00:01={act_after}")
    pol_specs.append(
        TestingSpecimen(
            id="doc-vn-midnight",
            label="Biên nửa đêm 23:59 -> 00:01 (+07:00)",
            input_data="exp=2026-11-25, kiểm tra 23:59 vs 00:01 giờ VN",
            expected="23:59 Active=True -> 00:01 Active=False",
            observed=f"23:59={act_before} -> 00:01={act_after}",
            status="PASS" if boundary_ok else "FAIL",
        )
    )

    c_schema = TestingCheckRow(
        id="doc-schema-and-vn-clock",
        name="Toàn vẹn Kho Chính sách & Đồng hồ Giờ VN (+07:00)",
        scope=f"{pol_count} policies • ADR-003",
        status="PASS" if not pol_errors else "FAIL",
        detail=(
            f"100% chính sách ({pol_count} mục) hợp lệ schema, không trùng mã và tự khóa đúng biên nửa đêm +07:00."
            if not pol_errors
            else f"Phát hiện {len(pol_errors)} lỗi dữ liệu/hiệu lực chính sách."
        ),
        why_it_matters="Ngăn chính sách hết hạn bị giữ nhầm trạng thái đang bật do lệch múi giờ UTC hay trùng mã doc_id.",
        mlip_reference="CMU MLIP Ch. 16 · Policy Data Quality & ADR-003 (+07:00)",
        evidence=pol_errors[:15],
        dataset_source=f"policies.json ({pol_count}) + VN +07:00 boundary",
        specimens=pol_specs[:10],
    )

    # Check 2: Offline PolicyFilter extraction (heuristic fallback, 0 external calls)
    pf_errors: List[str] = []
    pf_specs: List[TestingSpecimen] = []

    async def _run_filter_checks() -> Tuple[Any, Any]:
        with (
            temporary_env({"DISABLE_EXTERNAL_LLM": "true"}),
            patch.object(doc_policy_filter.policy_manager, "load_policies", return_value=[]),
        ):
            r_single = await doc_policy_filter.filter_raw_policy(
                RawPolicyFilterRequest(
                    raw_text=(
                        "Chính sách bảo hành mở rộng tạm thời 2099\n"
                        "Áp dụng bảo hành chính hãng 1 đổi 1 từ 01/01/2025 đến 31/12/2099 cho đơn hàng điện tử."
                    )
                )
            )
            r_bulk = await doc_policy_filter.filter_bulk_raw_policy(
                "1. Giao hàng nhanh\nThời gian giao hàng hỏa tốc trong 2 giờ nội thành.\n\n"
                "2. Hoàn tiền ví điện tử\nHoàn tiền vào ví điện tử trong 1-3 ngày làm việc."
            )
        return r_single, r_bulk

    r_single, r_bulk = asyncio.run(_run_filter_checks())
    single_ok = (
        r_single.extracted_policy.policy_type == "temporary"
        and r_single.extracted_policy.effective_date == "2025-01-01"
        and r_single.extracted_policy.expiration_date == "2099-12-31"
        and len(r_single.extracted_policy.content) >= 20
    )
    if not single_ok:
        pf_errors.append(f"PolicyFilter heuristic tách sai: {r_single}")
    pf_specs.append(
        TestingSpecimen(
            id="doc-pf-single",
            label="Bóc tách chính sách đơn lẻ offline",
            input_data="Văn bản thô chứa ngày 01/01/2025..31/12/2099 (DISABLE_EXTERNAL_LLM=true)",
            expected="policy_type=temporary, effective=2025-01-01, expiration=2099-12-31",
            observed=f"type={r_single.extracted_policy.policy_type}, eff={r_single.extracted_policy.effective_date}, exp={r_single.extracted_policy.expiration_date}",
            status="PASS" if single_ok else "FAIL",
        )
    )

    bulk_ok = isinstance(r_bulk, list) and len(r_bulk) >= 1 and all(bool(x.extracted_policy.title) for x in r_bulk)
    if not bulk_ok:
        pf_errors.append(f"PolicyFilter bulk trả kết quả rỗng: {r_bulk}")
    pf_specs.append(
        TestingSpecimen(
            id="doc-pf-bulk",
            label="Bóc tách danh sách nhiều chính sách offline",
            input_data="Văn bản 2 mục (Giao hàng nhanh + Hoàn tiền ví điện tử)",
            expected=">= 1 PolicyFilterResult có tiêu đề & nội dung hợp lệ",
            observed=f"extracted_count={len(r_bulk)}, first_title='{r_bulk[0].extracted_policy.title[:35]}'" if r_bulk else "0 items",
            status="PASS" if bulk_ok else "FAIL",
        )
    )

    c_filter = TestingCheckRow(
        id="doc-policy-filter-offline",
        name="Bóc tách & Chuẩn hóa Văn bản Chính sách Offline",
        scope="services/document_service/src/policy_filter.py",
        status="PASS" if not pf_errors else "FAIL",
        detail="PolicyFilter hoạt động an toàn khi tắt LLM ngoài, tự trích xuất ngày hiệu lực và danh mục bằng heuristic.",
        why_it_matters="Giúp nhân viên vẫn nhập và chuẩn hóa tài liệu chính sách mới ngay cả khi mất kết nối LLM bên ngoài.",
        mlip_reference="CMU MLIP Ch. 17 · Document Extraction Pipeline & Offline Fallback",
        evidence=pf_errors,
        dataset_source="Offline PolicyFilter extraction fixtures",
        specimens=pf_specs,
    )

    # Check 3: PolicyManager lifecycle & rollback on temp dir
    mgr_errors: List[str] = []
    mgr_specs: List[TestingSpecimen] = []

    async def _run_lifecycle() -> Tuple[bool, bool, str]:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            p_path = Path(tmp) / "policies.json"
            a_path = Path(tmp) / "audit.json"
            mgr = PolicyManager(policies_path=str(p_path), audit_logs_path=str(a_path))
            sync_mock = AsyncMock(return_value=None)
            with patch.object(mgr, "trigger_rag_sync", sync_mock):
                doc_init = RetrievedDocument(
                    doc_id="POL-TMP-01",
                    category="shipping",
                    title="Chính sách giao hàng gốc",
                    content="Giao hàng tiêu chuẩn trong 2 đến 3 ngày làm việc toàn quốc.",
                    policy_type="permanent",
                    is_active=True,
                )
                await mgr.create_policy(PolicyCreateRequest(policy=doc_init, performed_by="QA"))
                await mgr.update_policy(
                    "POL-TMP-01",
                    {"content": "Nội dung mới tạm thời cần hoàn tác.", "expiration_date": "2020-01-01", "policy_type": "temporary"},
                    performed_by="QA",
                )
                recompute_res = await mgr.recompute_all_active_statuses(trigger_rag_sync=True)
                logs = mgr.load_audit_logs()
                update_log = next((lg for lg in logs if lg.action == "UPDATE" and lg.doc_id == "POL-TMP-01"), None)
                restored = None
                if update_log:
                    restored = await mgr.rollback_policy(
                        PolicyRollbackRequest(log_id=update_log.log_id, performed_by="QA")
                    )
                logs_after = mgr.load_audit_logs()
                actions = [lg.action for lg in logs_after]
                lc_ok = (
                    recompute_res["total_policies"] == 1
                    and restored is not None
                    and restored.content == doc_init.content
                    and restored.is_active is True
                    and "CREATE" in actions
                    and "UPDATE" in actions
                    and "ROLLBACK" in actions
                )
                return lc_ok, sync_mock.await_count >= 3, ",".join(actions)

    lc_ok, sync_called, actions_summary = asyncio.run(_run_lifecycle())
    if not lc_ok:
        mgr_errors.append(f"Vòng đời CRUD/Rollback không khớp: actions={actions_summary}")
    mgr_specs.append(
        TestingSpecimen(
            id="doc-mgr-rollback",
            label="Tạo -> Sửa -> Audit -> Hoàn tác (Rollback)",
            input_data="POL-TMP-01 tạo mới, cập nhật nội dung lỗi rồi rollback về bản trước UPDATE",
            expected="Khôi phục nguyên vẹn nội dung gốc, is_active=True, đủ log CREATE/UPDATE/ROLLBACK",
            observed=f"restored_ok={lc_ok}, actions=[{actions_summary}]",
            status="PASS" if lc_ok else "FAIL",
        )
    )
    mgr_specs.append(
        TestingSpecimen(
            id="doc-mgr-sync-hook",
            label="Kích hoạt đồng bộ RAG sau sửa đổi",
            input_data="Mock trigger_rag_sync() khi tạo/sửa/rollback trong thư mục tạm",
            expected="trigger_rag_sync được gọi sau mỗi thao tác thay đổi KB (>= 3 lần)",
            observed=f"sync_hook_called={sync_called}",
            status="PASS" if sync_called else "FAIL",
        )
    )

    c_audit = TestingCheckRow(
        id="doc-audit-and-rollback",
        name="Vòng đời Chính sách, Nhật ký Audit & Hoàn tác (Rollback)",
        scope="services/document_service/src/policy_manager.py",
        status="PASS" if (lc_ok and sync_called) else "FAIL",
        detail="Ghi nhận đầy đủ snapshot trước/sau trong audit log, rollback khôi phục chuẩn bản gốc và tự kích hoạt sync sang RAG.",
        why_it_matters="Nếu cập nhật chính sách bị nhầm (ví dụ sai mức phí hoặc ngày hết hạn), nhân viên phải hoàn tác được ngay về phiên bản an toàn trước đó.",
        mlip_reference="CMU MLIP Ch. 24 · Knowledge Base Versioning, Audit & Rollback",
        evidence=mgr_errors,
        dataset_source="Isolated TemporaryDirectory PolicyManager lifecycle fixture",
        specimens=mgr_specs,
    )

    checks = [c_schema, c_filter, c_audit]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="svc-document",
        code="SVC-DOC",
        title="Document Service (:8004)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng quản lý vòng đời chính sách: kiểm tra dữ liệu & đồng hồ giờ VN (+07:00), bóc tách văn bản offline và nhật ký audit/rollback.",
        target_components=["document_service"],
        mlip_pillars=["Ch. 16 Policy Data & +07:00", "Ch. 17 Extraction", "Ch. 24 Versioning & Rollback"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Số chính sách", "value": f"{pol_count} mục"},
        ],
        checks=checks,
        metadata={
            "server_vn_now_iso": vn_now.isoformat(timespec="seconds"),
            "server_utc_epoch_ms": int(time.time() * 1000),
            "expected_utc_offset_minutes": 420,
        },
    )


# ---------------------------------------------------------------------------
# 6. Telemetry & Order DB (:8003)
# ---------------------------------------------------------------------------
def run_svc_telemetry(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify mock_orders integrity, atomic HITL OrderAction + cache invalidation, proactive delay & provenance/PII."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    orders_path = root / "data" / "mock_orders.json"

    # Check 1: mock_orders.json integrity + cancellation domain rules
    raw_orders, ord_err = load_json_list(orders_path)
    ord_errors: List[str] = []
    ord_specs: List[TestingSpecimen] = []
    ord_count = 0

    if ord_err or raw_orders is None:
        ord_errors.append(ord_err or "Không đọc được mock_orders.json")
    else:
        ord_count = len(raw_orders)
        if ord_count == 0:
            ord_errors.append("mock_orders.json rỗng.")
        seen_oids: Set[str] = set()
        for idx, order in enumerate(raw_orders):
            if not isinstance(order, dict):
                ord_errors.append(f"orders[{idx}] không phải object JSON")
                continue
            oid = str(order.get("order_id") or "").strip()
            row_errs: List[str] = []
            if not oid.startswith("ORD-"):
                row_errs.append(f"order_id '{oid}' không bắt đầu bằng 'ORD-'")
            if oid in seen_oids:
                row_errs.append(f"Trùng order_id '{oid}'")
            seen_oids.add(oid)
            amount = order.get("total_amount")
            if not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount <= 0:
                row_errs.append(f"total_amount không hợp lệ ({amount})")
            if not str(order.get("customer_id") or "").strip():
                row_errs.append("thiếu customer_id")
            items = order.get("items")
            if not isinstance(items, list) or len(items) == 0:
                row_errs.append("danh sách items rỗng")

            if row_errs:
                ord_errors.extend(f"{oid or f'ORD#{idx}'}: {e}" for e in row_errs)
                ord_specs.append(
                    TestingSpecimen(
                        id=f"tel-ord-{idx}",
                        label=oid or f"ORD#{idx}",
                        input_data=f"cust={order.get('customer_id')}, amount={amount}",
                        expected="order_id='ORD-*', total_amount > 0, đủ items",
                        observed="; ".join(row_errs),
                        status="FAIL",
                    )
                )
            elif len(ord_specs) < 4:
                ord_specs.append(
                    TestingSpecimen(
                        id=f"tel-ord-{idx}",
                        label=oid,
                        input_data=f"cust={order.get('customer_id')}, total={amount:,}đ",
                        expected="Không trùng mã, tiền > 0, đủ sản phẩm",
                        observed=f"Hợp lệ ({order.get('order_status', 'N/A')})",
                        status="PASS",
                    )
                )

    # Check domain cancel & eligibility rules on isolated SQLite
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db_path = Path(tmp) / "tel_orders.sqlite3"
        init_db(db_path, orders_path if orders_path.exists() else None)
        repo = TelemetryRepository(db_path, orders_path if orders_path.exists() else Path(tmp) / "unused.json")
        if orders_path.exists() and not ord_errors:
            shipping_ord = next((o for o in (raw_orders or []) if o.get("order_status") == "Shipping"), None)
            if shipping_ord:
                elig, reason = evaluate_order_action_eligibility("cancel_order", shipping_ord)
                ok_ship = elig is False
                if not ok_ship:
                    ord_errors.append(f"Cho phép hủy đơn đang Shipping {shipping_ord['order_id']}")
                ord_specs.append(
                    TestingSpecimen(
                        id="tel-rule-shipping",
                        label="Chặn hủy đơn đang giao (Shipping)",
                        input_data=f"{shipping_ord['order_id']} (status=Shipping)",
                        expected="eligible=False (chặn hủy)",
                        observed=f"eligible={elig} ({reason[:45]})",
                        status="PASS" if ok_ship else "FAIL",
                    )
                )
        elig_deliv, _ = evaluate_order_action_eligibility(
            "update_address", {"order_id": "ORD-FIX", "order_status": "Delivered", "can_cancel": False}
        )
        ok_deliv = elig_deliv is False
        if not ok_deliv:
            ord_errors.append("Cho phép đổi địa chỉ đơn đã Delivered")
        ord_specs.append(
            TestingSpecimen(
                id="tel-rule-delivered",
                label="Chặn đổi địa chỉ đơn đã giao (Delivered)",
                input_data="ORD-FIX (status=Delivered, action=update_address)",
                expected="eligible=False",
                observed=f"eligible={elig_deliv}",
                status="PASS" if ok_deliv else "FAIL",
            )
        )
        del repo

    c_orders = TestingCheckRow(
        id="tel-orders-integrity",
        name="Toàn vẹn Dữ liệu Đơn hàng & Quy tắc Nghiệp vụ Đơn",
        scope=f"mock_orders.json ({ord_count}) + order_actions.py",
        status="PASS" if not ord_errors else "FAIL",
        detail=(
            f"100% đơn hàng ({ord_count} đơn) đạt chuẩn dữ liệu; khóa đúng quy tắc không hủy/đổi địa chỉ khi đơn đang giao hoặc đã giao."
            if not ord_errors
            else f"Phát hiện {len(ord_errors)} lỗi toàn vẹn/quy tắc đơn hàng."
        ),
        why_it_matters="Chống sai lệch tiền bạc, trùng mã đơn và ngăn hệ thống cho hủy hoặc sửa địa chỉ những đơn đã xuất kho.",
        mlip_reference="CMU MLIP Ch. 16, 17 · Order Data Integrity & Domain Rules",
        evidence=ord_errors[:15],
        dataset_source=f"mock_orders.json ({ord_count}) + OrderAction eligibility matrix",
        specimens=ord_specs[:10],
    )

    # Check 2: Atomic HITL OrderActionProposal + LRU Cache Invalidation + Proactive Delay Scan
    hitl_errors: List[str] = []
    hitl_specs: List[TestingSpecimen] = []

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db_path = Path(tmp) / "tel_hitl.sqlite3"
        src_orders = orders_path if orders_path.exists() else Path(tmp) / "orders.json"
        if not orders_path.exists():
            import json
            src_orders.write_text(
                json.dumps(
                    [
                        {
                            "order_id": "ORD-1026",
                            "customer_id": "CUST-1026",
                            "customer_name": "Khách Demo",
                            "phone": "0901234567",
                            "order_status": "Processing",
                            "can_cancel": True,
                            "total_amount": 350000,
                            "shipping_address": "10 Lê Lợi, Q1",
                            "promised_delivery_date": "2026-11-18",
                            "items": [{"product_id": "P-1", "name": "Sản phẩm", "quantity": 1, "price": 350000}],
                        }
                    ]
                ),
                encoding="utf-8",
            )
        init_db(db_path, src_orders)
        repo = TelemetryRepository(db_path, src_orders)

        # Warm LRU cache on Processing order
        proc_order = repo.get_order("ORD-1026")
        if not proc_order or proc_order.get("order_status") != "Processing":
            # Fallback to any Processing order if ORD-1026 differs
            all_proc = [o for o in (raw_orders or []) if o.get("order_status") == "Processing" and o.get("can_cancel")]
            proc_order = repo.get_order(all_proc[0]["order_id"]) if all_proc else proc_order

        if proc_order:
            oid = proc_order["order_id"]
            prop = extract_order_action_proposal(
                customer_query=f"Tôi muốn hủy đơn {oid}",
                intent="cancel_order",
                order_data=proc_order,
                customer_id=proc_order["customer_id"],
                session_id="ses-tel-hitl",
                interaction_id="int-tel-hitl",
            )
            cache_ok = False
            if prop:
                repo.propose_order_action(prop)
                # Ensure cache is hot before approve
                _ = repo.get_order(oid)
                repo.decide_order_action(
                    prop.action_id,
                    OrderActionDecisionRequest(
                        decision="APPROVE",
                        reason="Khách xác nhận hủy trước khi đóng gói",
                        performed_by="QA Staff",
                    ),
                )
                fresh_after = repo.get_order(oid)
                cache_ok = bool(fresh_after and fresh_after.get("order_status") == "Cancelled")
                if not cache_ok:
                    hitl_errors.append(f"Cache không được làm mới sau APPROVE: {fresh_after}")
                hitl_specs.append(
                    TestingSpecimen(
                        id="tel-hitl-cache-invalidate",
                        label="Duyệt hủy đơn & vô hiệu hóa LRU Cache",
                        input_data=f"Warm cache {oid} (Processing) -> APPROVE hủy -> get_order({oid})",
                        expected="SQLite cập nhật Cancelled + lần đọc kế tiếp thấy ngay Cancelled (không đọc cache cũ)",
                        observed=f"fresh_status={fresh_after.get('order_status') if fresh_after else 'None'}",
                        status="PASS" if cache_ok else "FAIL",
                    )
                )
            else:
                hitl_errors.append("Không trích xuất được OrderActionProposal hủy đơn.")
        else:
            hitl_errors.append("Không tìm thấy đơn Processing để thử nghiệm OrderActionProposal.")

        # Proactive delay scan (>3 days on 2026-11-23) + idempotency
        if orders_path.exists():
            scan1 = repo.scan_overdue_shipping_orders(reference_date="2026-11-23", min_overdue_days=3)
            scan2 = repo.scan_overdue_shipping_orders(reference_date="2026-11-23", min_overdue_days=3)
            delay_ok = (
                scan1["total_overdue_matching"] == 3
                and scan1["newly_created_count"] == 3
                and scan2["newly_created_count"] == 0
            )
            if not delay_ok:
                hitl_errors.append(f"Proactive delay scan sai: scan1={scan1}, scan2={scan2}")
            hitl_specs.append(
                TestingSpecimen(
                    id="tel-proactive-delay",
                    label="Quét đơn trễ > 3 ngày & chống phát trùng voucher",
                    input_data="Quét 2 lần liên tiếp tại mốc 2026-11-23 (min_overdue_days=3)",
                    expected="Lần 1 phát hiện 3 đơn trễ; lần 2 tạo mới 0 thông báo trùng",
                    observed=f"scan1_new={scan1['newly_created_count']}, scan2_new={scan2['newly_created_count']}",
                    status="PASS" if delay_ok else "FAIL",
                )
            )
        del repo

    c_hitl = TestingCheckRow(
        id="tel-hitl-actions-and-delay",
        name="Thao tác Đơn HITL, Làm mới Cache & Tác nhân Giao Trễ",
        scope="services/telemetry_service/src/repository.py + cache.py",
        status="PASS" if not hitl_errors else "FAIL",
        detail="Duyệt thao tác đơn cập nhật SQLite nguyên tử và vô hiệu hóa LRU cache tức thì; tác nhân quét đơn trễ >3 ngày không phát trùng.",
        why_it_matters="Nếu duyệt hủy đơn mà không xóa LRU cache cũ, bot sẽ tiếp tục báo nhầm cho khách là đơn vẫn đang xử lý; quét đơn trễ phải idempotent để không tặng đúp voucher.",
        mlip_reference="CMU MLIP Ch. 17, 18 · Atomic State, Cache Invalidation & Proactive Agent",
        evidence=hitl_errors,
        dataset_source="Isolated SQLite OrderActionProposal + Proactive Delay fixtures",
        specimens=hitl_specs,
    )

    # Check 3: Model provenance + mixed timestamp sorting + PII redaction
    t43_res = run_guardrails_item("t-4.3")
    t43_map = {c.id: c for c in t43_res.checks}
    c_prov_pii = _merge_checks(
        "tel-provenance-time-pii",
        "Truy vết Model/Audit Log & Ẩn danh PII trong CSV",
        "telemetry_service/repository.py + contracts/continual_learning.py",
        [t43_map["t43-model-audit-provenance"], t43_map["t43-csv-pii-redaction"]],
        why_it_matters="Đảm bảo audit log ghi đúng model thật đã chạy (không ngụy trang fallback thành LLM) và che sạch SĐT/Email/CCCD khi xuất CSV học liên tục.",
        mlip_reference="CMU MLIP Ch. 18, 27–28 · Audit Provenance & PII Redaction",
    )

    checks = [c_orders, c_hitl, c_prov_pii]
    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="svc-telemetry",
        code="SVC-TEL",
        title="Telemetry & Order DB (:8003)",
        group_id=GROUP_ID,
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        purpose="Kiểm chứng kho đơn hàng & nhật ký vận hành: toàn vẹn mock_orders, thao tác duyệt đơn nguyên tử kèm làm mới LRU cache, quét đơn trễ và che PII.",
        target_components=["telemetry_service"],
        mlip_pillars=["Ch. 16 & 17 Order Data & Cache", "Ch. 18 & 27–28 Audit Provenance & PII"],
        summary_metrics=[
            {"label": "Kiểm tra đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Mẫu đối chứng", "value": f"{sum(len(c.specimens) for c in checks)} ca"},
            {"label": "Số đơn hàng", "value": f"{ord_count} đơn"},
        ],
        checks=checks,
    )


SERVICE_ITEM_SPECS: Dict[str, Tuple[str, Callable[[Optional[Path]], TestingItemResult]]] = {
    "svc-gateway": ("API Gateway (:8000)", run_svc_gateway),
    "svc-conversation": ("Conversation Service (:8006)", run_svc_conversation),
    "svc-intent": ("Intent Service (:8005)", run_svc_intent),
    "svc-rag": ("RAG Policy Service (:8002)", run_svc_rag),
    "svc-document": ("Document Service (:8004)", run_svc_document),
    "svc-telemetry": ("Telemetry & Order DB (:8003)", run_svc_telemetry),
}
