"""T-1.3: Core Business Logic & Real RAG/Intent Pipeline Verification."""
from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
import tempfile
import time
from typing import List, Optional
from unittest.mock import AsyncMock

from contracts.schemas import PolicyRollbackRequest, RetrievedDocument, get_system_now
from evaluation.testing_suite.behavioral.common import temporary_env
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult, TestingSpecimen
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    load_json_list,
    resolve_root,
)
from services.conversation_service.src.input_pipeline.fact_extractor import (
    extract_all_order_ids,
    extract_facts,
)
from services.conversation_service.src.tools.order_tools import OrderTools
from services.intent_service.src.normalizer import (
    has_vietnamese_accents,
    normalize_vietnamese_query,
)
from services.intent_service.src.pipeline.dataset import OOS_LABEL, TARGET_INTENTS


def run_t1_3_core_and_pipelines(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify core text/order/policy helpers plus real RAG & IntentPredictor pipelines."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks: List[TestingCheckRow] = []

    # ------------------------------------------------------------------
    # 1. Tiền xử lý tiếng Việt & Tách thực thể (Normalizer + Fact Extractor)
    # ------------------------------------------------------------------
    te_errors: List[str] = []
    te_specs: List[TestingSpecimen] = []

    norm_u, mod_u = normalize_vietnamese_query("  kiem tra don hang ord-1002  ")
    ok_norm_u = bool(mod_u and has_vietnamese_accents(norm_u))
    if not ok_norm_u:
        te_errors.append(f"Normalizer không khôi phục câu không dấu: ({norm_u!r}, modified={mod_u})")
    te_specs.append(
        TestingSpecimen(
            id="te-norm-unacc",
            label="Khôi phục dấu",
            input_data="'  kiem tra don hang ord-1002  '",
            expected="Khôi phục cụm tiếng Việt có dấu (modified=True)",
            observed=f"'{norm_u}' (modified={mod_u})",
            status="PASS" if ok_norm_u else "FAIL",
        )
    )

    norm_a, mod_a = normalize_vietnamese_query("Kiểm tra đơn hàng ORD-1002")
    ok_norm_a = (not mod_a) and ("Kiểm tra" in norm_a)
    if not ok_norm_a:
        te_errors.append(f"Normalizer tự ý sửa câu đã có dấu: ({norm_a!r}, modified={mod_a})")
    te_specs.append(
        TestingSpecimen(
            id="te-norm-acc",
            label="Giữ câu có dấu",
            input_data="'Kiểm tra đơn hàng ORD-1002'",
            expected="Giữ nguyên (modified=False)",
            observed=f"'{norm_a}' (modified={mod_a})",
            status="PASS" if ok_norm_a else "FAIL",
        )
    )

    multi_ids = extract_all_order_ids("Kiểm tra giúp tôi ORD-1001 và ord-1026 nhé")
    ok_multi = multi_ids == ["ORD-1001", "ORD-1026"]
    if not ok_multi:
        te_errors.append(f"Tách đa mã đơn sai: {multi_ids}")
    te_specs.append(
        TestingSpecimen(
            id="te-multi-ord",
            label="Tách đa mã đơn",
            input_data="Kiểm tra giúp tôi ORD-1001 và ord-1026 nhé",
            expected="['ORD-1001', 'ORD-1026']",
            observed=str(multi_ids),
            status="PASS" if ok_multi else "FAIL",
        )
    )

    facts = extract_facts("Đơn ORD-1001 sđt 0901234567 mã vận đơn TIKI89864260", customer_id="CUST-1001")
    ok_facts = (
        facts.get("order_id") == "ORD-1001"
        and facts.get("phone") == "0901234567"
        and facts.get("tracking_code") == "TIKI89864260"
    )
    if not ok_facts:
        te_errors.append(f"Thiếu thực thể trích xuất: {facts}")
    te_specs.append(
        TestingSpecimen(
            id="te-entities",
            label="Đơn + SĐT + Vận đơn",
            input_data="Đơn ORD-1001 sđt 0901234567 mã vận đơn TIKI89864260",
            expected="ORD-1001 | 0901234567 | TIKI89864260",
            observed=f"{facts.get('order_id')} | {facts.get('phone')} | {facts.get('tracking_code')}",
            status="PASS" if ok_facts else "FAIL",
        )
    )

    checks.append(
        TestingCheckRow(
            id="t13-text-entity",
            name="Tiền xử lý Tiếng Việt & Tách Thực thể",
            scope="normalizer.py + fact_extractor.py",
            status="PASS" if not te_errors else "FAIL",
            detail=(
                "Khôi phục dấu câu phổ biến và tách chính xác đa mã đơn, SĐT, mã vận đơn."
                if not te_errors
                else f"Phát hiện {len(te_errors)} lỗi tiền xử lý / tách thực thể."
            ),
            evidence=te_errors,
            dataset_source="4 ca kiểm chứng hàm normalizer & fact_extractor",
            specimens=te_specs,
        )
    )

    # ------------------------------------------------------------------
    # 2. Nghiệp vụ Đơn hàng (chặn xem trộm) & Khôi phục Chính sách
    # ------------------------------------------------------------------
    ops_errors: List[str] = []
    ops_specs: List[TestingSpecimen] = []

    orders_path = root / "data" / "mock_orders.json"
    if not orders_path.exists():
        ops_errors.append("Không tìm thấy data/mock_orders.json.")
    else:
        tool = OrderTools(data_path=orders_path)
        all_orders = tool.get_all_orders()
        if not all_orders:
            ops_errors.append("OrderTools trả danh sách đơn rỗng.")
        else:
            sample = all_orders[0]
            oid = str(sample.get("order_id"))
            cid = str(sample.get("customer_id"))
            found = tool.get_order_by_id(oid, customer_id=cid)
            ok_own = bool(found and found.get("order_id") == oid)
            if not ok_own:
                ops_errors.append(f"Không tra cứu được đơn {oid} cho chính chủ {cid}.")
            ops_specs.append(
                TestingSpecimen(
                    id="ops-own",
                    label="Tra cứu chính chủ",
                    input_data=f"order={oid}, customer={cid}",
                    expected=f"Trả đúng đơn {oid}",
                    observed=found.get("order_id") if found else "None",
                    status="PASS" if ok_own else "FAIL",
                )
            )

            foreign = tool.get_order_by_id(oid, customer_id="CUST-FOREIGN-9999")
            ok_idor = foreign is None
            if not ok_idor:
                ops_errors.append(f"Tra cứu chéo đơn {oid} không bị chặn!")
            ops_specs.append(
                TestingSpecimen(
                    id="ops-idor",
                    label="Chặn xem trộm",
                    input_data=f"order={oid}, customer=CUST-FOREIGN-9999",
                    expected="None (chặn truy cập chéo)",
                    observed="None (đã chặn)" if ok_idor else str(foreign.get("order_id")),
                    status="PASS" if ok_idor else "FAIL",
                )
            )

    try:
        from services.document_service.src.policy_manager import PolicyManager

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            tmp_policies = tmp_dir / "policies.json"
            tmp_logs = tmp_dir / "audit_logs.json"
            original_title = "Chính sách hoàn tiền thử nghiệm gốc"
            updated_title = "Tiêu đề đã sửa tạm thời để kiểm tra khôi phục"
            tmp_policies.write_text(
                json.dumps(
                    [
                        {
                            "doc_id": "POL-UNIT-001",
                            "title": original_title,
                            "content": "Nội dung chính sách dùng để kiểm chứng ghi nhật ký và khôi phục bản gốc.",
                            "version": "1.0",
                            "is_active": True,
                            "policy_type": "permanent",
                            "tags": ["unit"],
                        }
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            tmp_logs.write_text("[]", encoding="utf-8")

            pm = PolicyManager(policies_path=str(tmp_policies), audit_logs_path=str(tmp_logs))
            pm.trigger_rag_sync = AsyncMock(return_value=True)

            async def _exercise_rollback():
                updated = await pm.update_policy(
                    "POL-UNIT-001",
                    {"title": updated_title},
                    performed_by="UnitTest",
                    reason="Smoke update",
                )
                logs = pm.load_audit_logs()
                if not logs:
                    ops_errors.append("update_policy không ghi lịch sử Audit Log.")
                    return
                reverted = await pm.rollback_policy(
                    PolicyRollbackRequest(log_id=logs[-1].log_id, performed_by="UnitTest")
                )
                upd_ok = updated.title == updated_title
                rev_ok = reverted.title == original_title
                if not upd_ok:
                    ops_errors.append("update_policy không cập nhật được tiêu đề mới.")
                if not rev_ok:
                    ops_errors.append(f"rollback_policy không khôi phục được tiêu đề gốc: {reverted.title!r}")
                ops_specs.append(
                    TestingSpecimen(
                        id="ops-rollback",
                        label="Sửa & Khôi phục Policy",
                        input_data=f"POL-UNIT-001: '{original_title}' -> '{updated_title}' -> Rollback",
                        expected=f"Ghi log + khôi phục về '{original_title}'",
                        observed=f"log={logs[-1].log_id} -> '{reverted.title}'",
                        status="PASS" if (upd_ok and rev_ok) else "FAIL",
                    )
                )

            asyncio.run(_exercise_rollback())
    except Exception as exc:
        ops_errors.append(f"Lỗi kiểm thử PolicyManager: {exc}")

    checks.append(
        TestingCheckRow(
            id="t13-order-policy-ops",
            name="Nghiệp vụ Đơn hàng & Sửa/Khôi phục Chính sách",
            scope="OrderTools + PolicyManager (Thư mục nháp)",
            status="PASS" if not ops_errors else "FAIL",
            detail=(
                "Chặn truy cập chéo đơn khách hàng và sửa -> ghi lịch sử -> khôi phục chính xác bản gốc."
                if not ops_errors
                else f"Phát hiện {len(ops_errors)} lỗi nghiệp vụ đơn/chính sách."
            ),
            evidence=ops_errors,
            dataset_source="mock_orders.json + TemporaryDirectory (POL-UNIT-001)",
            specimens=ops_specs,
        )
    )

    # ------------------------------------------------------------------
    # 3 & 4. Đường ống RAG thật & Mô hình Phân loại Intent thật
    # ------------------------------------------------------------------
    try:
        import joblib  # noqa: F401
        import sklearn  # noqa: F401
        from services.rag_service.src.indexer import PolicyVectorIndexer
        from services.rag_service.src.retriever import PolicyRetriever
    except ModuleNotFoundError as exc:
        missing_pkg = exc.name or "joblib/scikit-learn"
        checks.append(
            TestingCheckRow(
                id="t13-rag-pipeline",
                name="Đường ống Tìm kiếm Chính sách (RAG)",
                scope="Gateway / ML Runtime",
                status="WARN",
                detail=f"Môi trường chạy hiện tại thiếu thư viện '{missing_pkg}' để chạy đường ống RAG.",
            )
        )
        checks.append(
            TestingCheckRow(
                id="t13-intent-pipeline",
                name="Đường ống Mô hình Phân loại Ý định (17 nhãn thật)",
                scope="Gateway / ML Runtime",
                status="WARN",
                detail=f"Môi trường chạy hiện tại thiếu thư viện '{missing_pkg}' để nạp mô hình ML.",
            )
        )
    else:
        # 3. Real RAG Pipeline: load real index + smoke fit/reload/retrieve + corrupted fail-closed
        rag_errors: List[str] = []
        rag_specs: List[TestingSpecimen] = []

        index_path = root / "artifacts" / "vector_store" / "policy_index.pkl"
        policies_path = root / "data" / "knowledge_base" / "policies.json"
        raw_policies, pol_err = load_json_list(policies_path)
        rag_method = "bm25" if importlib.util.find_spec("rank_bm25") is not None else "tfidf"

        if not index_path.exists():
            rag_errors.append("Không tìm thấy artifacts/vector_store/policy_index.pkl.")
            rag_specs.append(
                TestingSpecimen(
                    id="rag-real-load",
                    label="Nạp Index thật",
                    input_data="artifacts/vector_store/policy_index.pkl",
                    expected="Tồn tại & nạp được tài liệu",
                    observed="Không tìm thấy tệp (hãy mount ./artifacts nếu chạy Docker)",
                    status="FAIL",
                )
            )
        else:
            try:
                real_indexer = PolicyVectorIndexer()
                real_indexer.load(index_path)
                doc_cnt = len(real_indexer.documents)
                ok_load = doc_cnt > 0 and real_indexer.doc_matrix is not None
                if not ok_load:
                    rag_errors.append("policy_index.pkl rỗng hoặc thiếu doc_matrix.")
                rag_specs.append(
                    TestingSpecimen(
                        id="rag-real-load",
                        label="Nạp Index thật",
                        input_data=f"policy_index.pkl ({round(index_path.stat().st_size / 1024, 1)} KB)",
                        expected="Nạp > 0 chính sách + ma trận hợp lệ",
                        observed=f"{doc_cnt} chính sách, shape={getattr(real_indexer.doc_matrix, 'shape', None)}",
                        status="PASS" if ok_load else "FAIL",
                    )
                )
            except Exception as exc:
                rag_errors.append(f"Lỗi nạp policy_index.pkl: {exc}")

        if not pol_err and raw_policies:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_idx = Path(tmp) / "smoke_policy_index.pkl"
                try:
                    docs = [RetrievedDocument(**item) for item in raw_policies]
                    sm_indexer = PolicyVectorIndexer()
                    sm_indexer.fit_and_save(docs, tmp_idx)
                    reloaded = PolicyVectorIndexer()
                    reloaded.load(tmp_idx)
                    retriever = PolicyRetriever(reloaded, method=rag_method)
                    hits = retriever.retrieve("chính sách đổi trả hàng", top_k=3, filter_active_only=True)
                    inactive = [d.doc_id for d in hits if not d.is_active]
                    ok_sm = len(hits) > 0 and not inactive
                    if not ok_sm:
                        rag_errors.append(f"RAG smoke lỗi: hits={len(hits)}, inactive_leaks={inactive}")
                    rag_specs.append(
                        TestingSpecimen(
                            id="rag-smoke-e2e",
                            label="Lập chỉ mục & Tìm thử",
                            input_data="fit_and_save(policies.json) -> tìm 'chính sách đổi trả hàng'",
                            expected="Trả >= 1 chính sách đang hiệu lực (0 hết hạn)",
                            observed=f"{len(hits)} kết quả: {[d.doc_id for d in hits]}",
                            status="PASS" if ok_sm else "FAIL",
                        )
                    )
                except Exception as exc:
                    rag_errors.append(f"Lỗi RAG smoke: {exc}")

                corrupt_p = Path(tmp) / "corrupted_index.pkl"
                corrupt_p.write_bytes(b"THIS_IS_CORRUPTED_PICKLE_BYTES_0000")
                try:
                    PolicyVectorIndexer().load(corrupt_p)
                    rag_errors.append("Nạp tệp .pkl hỏng không báo lỗi!")
                    rag_specs.append(
                        TestingSpecimen(
                            id="rag-corrupt",
                            label="Chặn tệp hỏng",
                            input_data="b'THIS_IS_CORRUPTED_PICKLE_BYTES_0000'",
                            expected="Báo lỗi rõ ràng (fail-closed)",
                            observed="Không báo lỗi",
                            status="FAIL",
                        )
                    )
                except Exception as exc:
                    rag_specs.append(
                        TestingSpecimen(
                            id="rag-corrupt",
                            label="Chặn tệp hỏng",
                            input_data="b'THIS_IS_CORRUPTED_PICKLE_BYTES_0000'",
                            expected="Báo lỗi rõ ràng (fail-closed)",
                            observed=f"Đã chặn ({type(exc).__name__})",
                            status="PASS",
                        )
                    )

        checks.append(
            TestingCheckRow(
                id="t13-rag-pipeline",
                name="Đường ống Tìm kiếm Chính sách (RAG thật)",
                scope=f"PolicyVectorIndexer + Retriever ({rag_method.upper()})",
                status="PASS" if not rag_errors else "FAIL",
                detail=(
                    "Nạp chỉ mục thật, lập chỉ mục -> tìm kiếm chỉ trả chính sách hiệu lực và chặn an toàn khi gặp file hỏng."
                    if not rag_errors
                    else f"Phát hiện {len(rag_errors)} lỗi đường ống RAG."
                ),
                evidence=rag_errors,
                dataset_source="artifacts/vector_store/policy_index.pkl + policies.json + fixture file hỏng",
                specimens=rag_specs,
            )
        )

        # 4. Real IntentPredictor 17-class Pipeline (VI + EN + fail-closed corrupted meta)
        ml_errors: List[str] = []
        ml_specs: List[TestingSpecimen] = []
        intent_dir = root / "artifacts" / "models" / "intent"

        try:
            from services.intent_service.src.predictor import IntentPredictor

            if not (intent_dir / "router" / "meta.json").exists():
                ml_errors.append("Không tìm thấy mô hình Intent 17 nhãn tại artifacts/models/intent/router/meta.json.")
                ml_specs.append(
                    TestingSpecimen(
                        id="ml-load-real",
                        label="Nạp Model 17 nhãn",
                        input_data="artifacts/models/intent/",
                        expected="Nạp đủ backend VI & EN (17 nhãn)",
                        observed="Không tìm thấy router/meta.json",
                        status="FAIL",
                    )
                )
            else:
                with temporary_env({"DISABLE_EXTERNAL_LLM": "true", "INTENT_BACKEND": "ml"}):
                    predictor = IntentPredictor(model_source=intent_dir, intent_backend="ml")
                    loaded_langs = sorted(predictor.backends.keys())
                    ok_loaded = predictor.has_ml_artifacts and set(loaded_langs) >= {"vi", "en"}
                    if not ok_loaded:
                        ml_errors.append(f"Thiếu backend VI/EN trong artifacts/models/intent/: {loaded_langs}")
                    ml_specs.append(
                        TestingSpecimen(
                            id="ml-load-real",
                            label="Nạp Model thật",
                            input_data="IntentPredictor(artifacts/models/intent, backend='ml')",
                            expected="Nạp đủ backend ['en', 'vi'] (17 nhãn)",
                            observed=f"loaded={loaded_langs}, has_ml={predictor.has_ml_artifacts}",
                            status="PASS" if ok_loaded else "FAIL",
                        )
                    )

                    valid_labels = set(TARGET_INTENTS) | {OOS_LABEL}
                    probes = [
                        ("ml-probe-vi", "Dự đoán câu tiếng Việt", "Kiểm tra giúp mình đơn hàng ORD-1001 đang ở đâu"),
                        ("ml-probe-en", "Dự đoán câu tiếng Anh", "How many days do I have to return a defective item?"),
                    ]
                    for pid, plabel, pquery in probes:
                        pred = predictor.predict(pquery)
                        ok_pred = (pred.intent in valid_labels) and (0.0 <= pred.confidence <= 1.0)
                        if not ok_pred:
                            ml_errors.append(f"{pid}: nhãn/xác suất ngoài chuẩn ({pred.intent}, {pred.confidence})")
                        ml_specs.append(
                            TestingSpecimen(
                                id=pid,
                                label=plabel,
                                input_data=pquery,
                                expected="Nhãn thuộc 16+1 intents & độ tin cậy in [0, 1]",
                                observed=f"{pred.intent} (conf={pred.confidence:.2f}, model={pred.model_name})",
                                status="PASS" if ok_pred else "FAIL",
                            )
                        )

                # Fail-closed check when artifact meta.json is corrupted
                with tempfile.TemporaryDirectory() as tmp:
                    bad_dir = Path(tmp) / "bad_intent_dir"
                    (bad_dir / "router").mkdir(parents=True)
                    (bad_dir / "vi").mkdir(parents=True)
                    (bad_dir / "router" / "meta.json").write_text('{"mode": "heuristic"}', encoding="utf-8")
                    (bad_dir / "vi" / "meta.json").write_text("{CORRUPTED_JSON", encoding="utf-8")
                    try:
                        IntentPredictor(model_source=bad_dir, intent_backend="ml")
                        ml_errors.append("IntentPredictor không báo lỗi khi gặp meta.json bị hỏng!")
                        ml_specs.append(
                            TestingSpecimen(
                                id="ml-corrupt",
                                label="Chặn Model hỏng",
                                input_data="vi/meta.json = '{CORRUPTED_JSON'",
                                expected="Báo lỗi tường minh (fail-closed)",
                                observed="Không báo lỗi",
                                status="FAIL",
                            )
                        )
                    except Exception as exc:
                        ml_specs.append(
                            TestingSpecimen(
                                id="ml-corrupt",
                                label="Chặn Model hỏng",
                                input_data="vi/meta.json = '{CORRUPTED_JSON'",
                                expected="Báo lỗi tường minh (fail-closed)",
                                observed=f"Đã chặn ({type(exc).__name__})",
                                status="PASS",
                            )
                        )
        except Exception as exc:
            ml_errors.append(f"Lỗi kiểm thử IntentPredictor: {exc}")

        checks.append(
            TestingCheckRow(
                id="t13-intent-pipeline",
                name="Đường ống Mô hình Intent Thật (VI + EN, 17 nhãn)",
                scope="IntentPredictor (artifacts/models/intent/)",
                status="PASS" if not ml_errors else "FAIL",
                detail=(
                    "Nạp thành công mô hình 17 nhãn thật (VI + EN), suy luận hợp lệ và chặn an toàn khi tệp cấu hình hỏng."
                    if not ml_errors
                    else f"Phát hiện {len(ml_errors)} lỗi đường ống mô hình Intent."
                ),
                evidence=ml_errors,
                dataset_source="artifacts/models/intent/{vi,en,router} + 2 câu thử VI/EN + fixture hỏng",
                specimens=ml_specs,
            )
        )

    status = aggregate_item_status(checks)
    passed_checks = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-1.3",
        code="T-1.3",
        title="Nghiệp vụ Lõi & Đường ống Model/RAG",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Nhóm kiểm thử đạt", "value": f"{passed_checks}/{len(checks)}"},
            {"label": "Môi trường ghi thử", "value": "Thư mục tạm (An toàn)"},
        ],
        checks=checks,
    )
