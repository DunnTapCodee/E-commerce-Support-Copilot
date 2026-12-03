"""T-09: Indexing & Training Pipeline Sanity Smoke Testing in isolated temp directories."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import time
from typing import List, Optional

from contracts.schemas import RetrievedDocument, get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    load_json_list,
    resolve_root,
)


def run_t09_pipeline_smoke(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Run end-to-end RAG indexing and mini ML intent training smoke pipelines in temp dirs."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks: List[TestingCheckRow] = []

    try:
        import joblib
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        from services.rag_service.src.indexer import PolicyVectorIndexer
        from services.rag_service.src.retriever import PolicyRetriever
    except ModuleNotFoundError as exc:
        missing_pkg = exc.name or "joblib/scikit-learn"
        return TestingItemResult(
            item_id="t-09",
            code="T-09",
            title="Indexing & Training Smoke",
            group_id="t-foundations",
            status="WARN",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            executed_at=get_system_now(),
            summary_metrics=[
                {"label": "Môi trường ML", "value": f"Thiếu {missing_pkg}"},
            ],
            checks=[
                TestingCheckRow(
                    id="t09-ml-env",
                    name="Môi trường thư viện ML (joblib / scikit-learn)",
                    scope="Gateway Runtime",
                    status="WARN",
                    detail=(
                        f"Môi trường đang chạy Gateway thiếu gói '{missing_pkg}' "
                        "(container Gateway chỉ cài dependency nhẹ; hãy chạy Gateway local bằng python run_dev.py hoặc chạy pytest để chạy smoke pipeline)."
                    ),
                )
            ],
        )

    # 1. RAG Indexing + Reload + Active-Only Retrieval Smoke
    policies_path = root / "data" / "knowledge_base" / "policies.json"
    raw_policies, pol_err = load_json_list(policies_path)
    rag_method = "bm25" if importlib.util.find_spec("rank_bm25") is not None else "tfidf"
    rag_hits_count = 0

    if pol_err or not raw_policies:
        checks.append(
            TestingCheckRow(
                id="t09-rag-smoke",
                name=f"RAG Indexing & Retrieval Smoke ({rag_method})",
                scope="services/rag_service/src/",
                status="FAIL",
                detail=pol_err or "policies.json rỗng, không chạy được smoke indexing.",
            )
        )
    else:
        rag_errors: List[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            tmp_index = Path(tmp) / "smoke_policy_index.pkl"
            try:
                docs = [RetrievedDocument(**item) for item in raw_policies]
                indexer = PolicyVectorIndexer()
                indexer.fit_and_save(docs, tmp_index)
                if not tmp_index.exists() or tmp_index.stat().st_size == 0:
                    rag_errors.append("Không tạo được file smoke_policy_index.pkl tạm.")

                reloaded = PolicyVectorIndexer()
                reloaded.load(tmp_index)
                retriever = PolicyRetriever(reloaded, method=rag_method)
                hits = retriever.retrieve("chính sách đổi trả hàng", top_k=3, filter_active_only=True)
                rag_hits_count = len(hits)
                if rag_hits_count == 0:
                    rag_errors.append("Truy vấn smoke trả về 0 tài liệu.")
                inactive_leaks = [d.doc_id for d in hits if not d.is_active]
                if inactive_leaks:
                    rag_errors.append(f"Lọt policy không hiệu lực vào kết quả smoke: {inactive_leaks}")
            except Exception as exc:
                rag_errors.append(str(exc))

        checks.append(
            TestingCheckRow(
                id="t09-rag-smoke",
                name=f"RAG Indexing & Retrieval Smoke ({rag_method})",
                scope="Temp index -> reload -> retrieve",
                status="PASS" if not rag_errors else "FAIL",
                detail=(
                    f"Lập chỉ mục {len(raw_policies)} policy -> nạp lại -> truy xuất trả {rag_hits_count} tài liệu active sạch."
                    if not rag_errors
                    else f"Lỗi smoke pipeline RAG: {len(rag_errors)} vấn đề."
                ),
                evidence=rag_errors,
            )
        )

    # 2. ML Intent Training -> Persist -> Reload -> Predict Smoke (12-sample toy set)
    ml_errors: List[str] = []
    predicted_label = ""
    predicted_conf = 0.0
    toy_texts = [
        "đơn hàng ORD-1001 đang giao tới đâu rồi",
        "kiểm tra tiến độ đơn ORD-2002 giúp tôi",
        "xem trạng thái vận chuyển đơn hàng của tôi",
        "theo dõi kiện hàng đã đặt hôm qua",
        "tôi muốn hủy đơn hàng này ngay",
        "làm sao để cancel đơn vừa đặt",
        "hủy giúp mình đơn ORD-1005 với",
        "không mua nữa, yêu cầu hủy đơn",
        "chính sách đổi trả hàng quy định thế nào",
        "mua hàng bị lỗi thì đổi trả trong bao lâu",
        "điều kiện hoàn trả sản phẩm là gì",
        "quy định đổi size giày dép ra sao",
    ]
    toy_labels = ["track_order"] * 4 + ["cancel_order"] * 4 + ["return_policy"] * 4

    with tempfile.TemporaryDirectory() as tmp:
        tmp_model = Path(tmp) / "smoke_intent_pipeline.joblib"
        try:
            pipe = Pipeline([
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
                ("clf", LogisticRegression(max_iter=200, random_state=42)),
            ])
            pipe.fit(toy_texts, toy_labels)
            joblib.dump(pipe, tmp_model)

            loaded_pipe = joblib.load(tmp_model)
            probe_q = "kiểm tra giúp tôi đơn hàng đang tới đâu"
            predicted_label = str(loaded_pipe.predict([probe_q])[0])
            probs = loaded_pipe.predict_proba([probe_q])[0]
            predicted_conf = float(max(probs))
            if predicted_label not in set(toy_labels):
                ml_errors.append(f"Nhãn dự đoán không thuộc tập nhãn hợp lệ: {predicted_label}")
            if not (0.0 <= predicted_conf <= 1.0):
                ml_errors.append(f"Xác suất dự đoán ngoài [0, 1]: {predicted_conf}")
        except Exception as exc:
            ml_errors.append(str(exc))

    checks.append(
        TestingCheckRow(
            id="t09-ml-smoke",
            name="ML Mini-Training -> Save -> Reload Smoke",
            scope="TF-IDF + LogisticRegression (12 mẫu)",
            status="PASS" if not ml_errors else "FAIL",
            detail=(
                f"Train -> lưu joblib tạm -> nạp lại -> dự đoán '{predicted_label}' ({predicted_conf:.2f})."
                if not ml_errors
                else f"Lỗi smoke pipeline ML: {len(ml_errors)} vấn đề."
            ),
            evidence=ml_errors,
        )
    )

    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-09",
        code="T-09",
        title="Indexing & Training Smoke",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Pipeline chạy thông", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Chế độ RAG", "value": rag_method.upper()},
            {"label": "Smoke ML predict", "value": predicted_label or "ERR"},
        ],
        checks=checks,
    )
