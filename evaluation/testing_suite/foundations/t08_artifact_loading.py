"""T-08: Artifact Loading, Version Compatibility & Corrupted Fail-Closed Testing."""
from __future__ import annotations

from pathlib import Path
import tempfile
import time
from typing import List, Optional
import warnings

from contracts.schemas import get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    load_json_list,
    resolve_root,
)


def run_t08_artifact_loading(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify RAG vector index loading, ML artifact status/version warnings, and corrupted fail-closed."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks: List[TestingCheckRow] = []

    try:
        import joblib
        from services.rag_service.src.indexer import PolicyVectorIndexer
    except ModuleNotFoundError as exc:
        missing_pkg = exc.name or "joblib/scikit-learn"
        return TestingItemResult(
            item_id="t-08",
            code="T-08",
            title="Artifact Loading & Repro",
            group_id="t-foundations",
            status="WARN",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            executed_at=get_system_now(),
            summary_metrics=[
                {"label": "Môi trường ML", "value": f"Thiếu {missing_pkg}"},
            ],
            checks=[
                TestingCheckRow(
                    id="t08-ml-env",
                    name="Môi trường thư viện ML (joblib / scikit-learn)",
                    scope="Gateway Runtime",
                    status="WARN",
                    detail=(
                        f"Môi trường đang chạy Gateway thiếu gói '{missing_pkg}' "
                        "(container Gateway chỉ cài dependency nhẹ; hãy chạy Gateway local bằng python run_dev.py hoặc chạy pytest để kiểm tra nạp artifact)."
                    ),
                )
            ],
        )

    # 1. Vector Store Artifact (policy_index.pkl)
    index_path = root / "artifacts" / "vector_store" / "policy_index.pkl"
    policies_path = root / "data" / "knowledge_base" / "policies.json"
    raw_policies, _ = load_json_list(policies_path)
    expected_pol_count = len(raw_policies) if raw_policies is not None else 0
    indexed_doc_count = 0

    if not index_path.exists():
        checks.append(
            TestingCheckRow(
                id="t08-rag-index",
                name="RAG Vector Index Artifact (policy_index.pkl)",
                scope="artifacts/vector_store/policy_index.pkl",
                status="FAIL",
                detail="Không tìm thấy policy_index.pkl.",
            )
        )
    else:
        try:
            indexer = PolicyVectorIndexer()
            indexer.load(index_path)
            indexed_doc_count = len(indexer.documents)
            if indexed_doc_count == 0 or indexer.doc_matrix is None:
                checks.append(
                    TestingCheckRow(
                        id="t08-rag-index",
                        name="RAG Vector Index Artifact (policy_index.pkl)",
                        scope="artifacts/vector_store/policy_index.pkl",
                        status="FAIL",
                        detail="policy_index.pkl rỗng hoặc thiếu doc_matrix.",
                    )
                )
            else:
                checks.append(
                    TestingCheckRow(
                        id="t08-rag-index",
                        name="RAG Vector Index Artifact (policy_index.pkl)",
                        scope=f"{indexed_doc_count} docs indexed",
                        status="PASS",
                        detail=f"Nạp thành công policy_index.pkl ({indexed_doc_count} tài liệu; policies.json có {expected_pol_count} mục).",
                    )
                )
        except Exception as exc:
            checks.append(
                TestingCheckRow(
                    id="t08-rag-index",
                    name="RAG Vector Index Artifact (policy_index.pkl)",
                    scope="artifacts/vector_store/policy_index.pkl",
                    status="FAIL",
                    detail=f"Lỗi khi nạp policy_index.pkl: {exc}",
                )
            )

    # 2. ML Intent Artifacts (Module 1 artifacts/models/intent vs legacy ML-model/)
    intent_dir = root / "artifacts" / "models" / "intent"
    legacy_dir = root / "ML-model"
    module1_models = (
        [
            p
            for p in intent_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in {".pkl", ".joblib"}
        ]
        if intent_dir.exists()
        else []
    )
    legacy_files = [
        legacy_dir / name
        for name in ("model_intent_full.pkl", "tfidf_vectorizer_full.pkl", "label_encoder_full.pkl")
        if (legacy_dir / name).exists()
    ]

    ml_evidence: List[str] = []
    version_warnings: List[str] = []
    for lf in legacy_files:
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                joblib.load(lf)
            for w in caught:
                msg = f"{lf.name}: {w.category.__name__} — {w.message}"
                if msg not in version_warnings:
                    version_warnings.append(msg)
        except Exception as exc:
            ml_evidence.append(f"Lỗi nạp {lf.name}: {exc}")

    if module1_models and not version_warnings and not ml_evidence:
        checks.append(
            TestingCheckRow(
                id="t08-ml-artifacts",
                name="ML Intent Artifacts & Sklearn Version Compatibility",
                scope="artifacts/models/intent/",
                status="PASS",
                detail=f"Đã nạp sạch {len(module1_models)} artifact Module 1, không có cảnh báo lệch version.",
            )
        )
    else:
        reasons: List[str] = []
        if not module1_models:
            reasons.append("Thư mục chuẩn artifacts/models/intent/ chưa có model đã train (OD-002).")
        if version_warnings:
            reasons.append(f"ML-model/ cũ phát sinh {len(version_warnings)} cảnh báo lệch phiên bản scikit-learn.")
        checks.append(
            TestingCheckRow(
                id="t08-ml-artifacts",
                name="ML Intent Artifacts & Sklearn Version Compatibility",
                scope="artifacts/models/intent/ + ML-model/",
                status="WARN",
                detail=" ".join(reasons) if reasons else "Chưa đầy đủ artifact ML.",
                evidence=(ml_evidence + version_warnings)[:10],
            )
        )

    # 3. Corrupted Artifact Fail-Closed Check (strictly in TemporaryDirectory)
    fail_closed_ok = False
    fail_closed_msg = ""
    with tempfile.TemporaryDirectory() as tmp:
        corrupted_path = Path(tmp) / "corrupted_policy_index.pkl"
        corrupted_path.write_bytes(b"THIS_IS_CORRUPTED_PICKLE_BYTES_0000")
        try:
            PolicyVectorIndexer().load(corrupted_path)
            fail_closed_msg = "PolicyVectorIndexer.load không báo lỗi khi gặp tệp hỏng!"
        except Exception as exc:
            fail_closed_ok = True
            fail_closed_msg = f"Fail-closed tường minh ({type(exc).__name__}): {exc}"

    checks.append(
        TestingCheckRow(
            id="t08-corrupted",
            name="Corrupted Artifact Fail-Closed Behavior",
            scope="Temp corrupted .pkl fixture",
            status="PASS" if fail_closed_ok else "FAIL",
            detail=fail_closed_msg,
        )
    )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-08",
        code="T-08",
        title="Artifact Loading & Repro",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Docs trong RAG Index", "value": str(indexed_doc_count)},
            {"label": "Model Module 1", "value": str(len(module1_models))},
            {"label": "Cảnh báo version cũ", "value": str(len(version_warnings))},
        ],
        checks=checks,
    )
