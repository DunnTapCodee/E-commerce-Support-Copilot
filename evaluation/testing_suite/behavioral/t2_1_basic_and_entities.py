"""T-2.1: Basic Intent Understanding (MFT) & Deterministic Entity Extraction."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import time
from typing import Dict, List, Optional

from contracts.schemas import get_system_now
from evaluation.testing_suite.behavioral.common import (
    CANONICAL_SURFACE_SLICES,
    load_nlu_benchmark,
    load_offline_ml_predictor,
    predict_offline,
)
from evaluation.testing_suite.contracts import (
    TestingCheckRow,
    TestingCheckStatus,
    TestingItemResult,
    TestingSpecimen,
)
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    extract_few_shot_examples,
    normalize_text,
    resolve_root,
)
from services.conversation_service.src.input_pipeline.fact_extractor import extract_surface_entities
from services.intent_service.src.pipeline.dataset import OOS_LABEL, TARGET_INTENTS


def run_t2_1_basic_and_entities(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Run T-2.1: MFT coverage & deterministic entity extraction + offline ML solver sanity check."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    rows, src_label, load_err = load_nlu_benchmark(root)

    if load_err or not rows:
        return TestingItemResult(
            item_id="t-2.1",
            code="T-2.1",
            title="Hiểu Câu hỏi Cơ bản & Tách Thông tin",
            group_id="t-behavioral",
            status="FAIL",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            executed_at=get_system_now(),
            summary_metrics=[{"label": "Dataset", "value": "Lỗi / Thiếu"}],
            checks=[
                TestingCheckRow(
                    id="t21-load",
                    name="Nạp tập Benchmark NLU",
                    scope=src_label,
                    status="FAIL",
                    detail=load_err or "Không có dữ liệu benchmark.",
                    dataset_source=src_label,
                )
            ],
        )

    checks: List[TestingCheckRow] = []
    mft_rows = [r for r in rows if r.test_type == "MFT"]
    expected_classes = list(TARGET_INTENTS) + [OOS_LABEL]

    # 1. Độ phủ 17 nhóm ý định, 5 kiểu viết & chống trùng câu mẫu trong prompt
    intent_counts = Counter(r.expected_intent for r in mft_rows)
    slice_counts = Counter(r.surface_slice for r in mft_rows)
    missing_intents = [lbl for lbl in expected_classes if intent_counts[lbl] == 0]
    missing_slices = [sl for sl in CANONICAL_SURFACE_SLICES if slice_counts[sl] == 0]

    few_shot_phrases = extract_few_shot_examples(
        root / "services" / "intent_service" / "src" / "llm_classifier.py"
    )
    few_shot_norm_map: Dict[str, str] = {
        normalize_text(ph, strip_accents_flag=True): ph for ph in few_shot_phrases
    }

    memorized_hits: List[str] = []
    cov_specimens: List[TestingSpecimen] = []
    for r in mft_rows:
        norm_no_acc = normalize_text(r.user_input, strip_accents_flag=True)
        if norm_no_acc in few_shot_norm_map:
            hit_str = f"{r.sample_id}: '{r.user_input}' == '{few_shot_norm_map[norm_no_acc]}'"
            memorized_hits.append(hit_str)
            cov_specimens.append(
                TestingSpecimen(
                    id=f"cov-mem-{r.sample_id}",
                    label="Trùng prompt",
                    input_data=f"[{r.sample_id}] {r.user_input}",
                    expected="Không trùng câu mẫu trong prompt",
                    observed=f"Trùng không dấu với '{few_shot_norm_map[norm_no_acc]}'",
                    status="WARN",
                )
            )

    for lbl in expected_classes:
        cnt = intent_counts[lbl]
        cov_specimens.append(
            TestingSpecimen(
                id=f"cov-int-{lbl}",
                label="Nhóm ý định",
                input_data=f"{lbl} ({'Ngoài phạm vi' if lbl == OOS_LABEL else 'Trong phạm vi'})",
                expected=">= 1 mẫu cơ bản",
                observed=f"{cnt} mẫu",
                status="PASS" if cnt > 0 else "FAIL",
            )
        )
    for sl in CANONICAL_SURFACE_SLICES:
        cnt = slice_counts[sl]
        cov_specimens.append(
            TestingSpecimen(
                id=f"cov-sl-{sl}",
                label="Kiểu câu",
                input_data=sl,
                expected=">= 1 mẫu cơ bản",
                observed=f"{cnt} mẫu",
                status="PASS" if cnt > 0 else "FAIL",
            )
        )

    if missing_intents or missing_slices:
        cov_status: TestingCheckStatus = "FAIL"
        cov_detail = (
            f"Thiếu độ phủ cơ bản: nhóm ý định thiếu={missing_intents or '0'}, kiểu câu thiếu={missing_slices or '0'}."
        )
    elif memorized_hits:
        cov_status = "WARN"
        cov_detail = (
            f"Đủ 17/17 nhóm ý định & 5/5 kiểu câu ({len(mft_rows)} mẫu), "
            f"nhưng có {len(memorized_hits)} câu trùng ví dụ trong prompt."
        )
    else:
        cov_status = "PASS"
        cov_detail = f"Đủ 17/17 nhóm ý định, 5/5 kiểu viết trên {len(mft_rows)} mẫu cơ bản, 0 trùng prompt."

    checks.append(
        TestingCheckRow(
            id="t21-taxonomy-slices",
            name="Nhánh A: Độ phủ 17 Nhóm Ý định & 5 Kiểu câu",
            scope=f"{len(mft_rows)} mẫu cơ bản • 17 nhóm",
            status=cov_status,
            detail=cov_detail,
            evidence=memorized_hits + ([f"Thiếu intent: {missing_intents}"] if missing_intents else []),
            dataset_source=f"{src_label} (lọc test_type=MFT: {len(mft_rows)} dòng)",
            specimens=cov_specimens,
        )
    )

    # 2. Tách thực thể tất định 100% (Order / SĐT / Mã vận đơn)
    ent_mismatches: List[str] = []
    ent_fail_specs: List[TestingSpecimen] = []
    ent_pass_specs: List[TestingSpecimen] = []
    ent_matched = 0

    for r in rows:
        got = extract_surface_entities(r.user_input)
        exp = r.expected_entities
        ok = (
            got.get("order_id") == exp.get("order_id")
            and got.get("phone") == exp.get("phone")
            and got.get("tracking_code") == exp.get("tracking_code")
        )
        has_any_entity = any(exp.values()) or any(got.values())
        if ok:
            ent_matched += 1
            if has_any_entity or len(ent_pass_specs) < 6:
                ent_pass_specs.append(
                    TestingSpecimen(
                        id=f"ent-{r.sample_id}",
                        label=f"{r.sample_id} • {r.test_type}",
                        input_data=r.user_input,
                        expected=f"order={exp.get('order_id')}, phone={exp.get('phone')}, trk={exp.get('tracking_code')}",
                        observed=f"order={got.get('order_id')}, phone={got.get('phone')}, trk={got.get('tracking_code')}",
                        status="PASS",
                    )
                )
        else:
            ent_mismatches.append(f"{r.sample_id}: expected={exp}, got={got}")
            ent_fail_specs.append(
                TestingSpecimen(
                    id=f"ent-{r.sample_id}",
                    label=f"{r.sample_id} • {r.test_type}",
                    input_data=r.user_input,
                    expected=f"order={exp.get('order_id')}, phone={exp.get('phone')}, trk={exp.get('tracking_code')}",
                    observed=f"order={got.get('order_id')}, phone={got.get('phone')}, trk={got.get('tracking_code')}",
                    status="FAIL",
                )
            )

    checks.append(
        TestingCheckRow(
            id="t21-entity-extraction",
            name="Nhánh A: Tách Mã đơn / SĐT / Mã vận đơn (Tất định 100%)",
            scope=f"fact_extractor.py trên {len(rows)} câu",
            status="PASS" if not ent_mismatches else "FAIL",
            detail=(
                f"Tách đúng 100% ({ent_matched}/{len(rows)}) thông tin mã đơn, SĐT và vận đơn."
                if not ent_mismatches
                else f"Lệch {len(ent_mismatches)}/{len(rows)} câu tách thông tin."
            ),
            evidence=ent_mismatches[:15],
            dataset_source=f"{src_label} (toàn bộ {len(rows)} câu)",
            specimens=(ent_fail_specs + ent_pass_specs)[:20],
        )
    )

    # 3. Bộ giải ML offline trên câu cơ bản (MFT)
    predictor, pred_err = load_offline_ml_predictor(root)
    mft_acc = 0.0
    mft_correct = 0
    if predictor is None:
        checks.append(
            TestingCheckRow(
                id="t21-solver-mft",
                name="Nhánh B: Nhận diện Câu hỏi Cơ bản (Bộ giải Offline 17 nhãn)",
                scope=f"{len(mft_rows)} mẫu cơ bản",
                status="WARN",
                detail=f"Chưa chạy được bộ giải ML offline: {pred_err}",
                dataset_source=f"{src_label} (MFT: {len(mft_rows)} mẫu)",
            )
        )
    else:
        solver_miss_specs: List[TestingSpecimen] = []
        solver_pass_specs: List[TestingSpecimen] = []
        miss_evidence: List[str] = []

        for r in mft_rows:
            pred = predict_offline(predictor, r.user_input)
            if pred.intent == r.expected_intent:
                mft_correct += 1
                solver_pass_specs.append(
                    TestingSpecimen(
                        id=f"mft-{r.sample_id}",
                        label=f"{r.sample_id} • {r.surface_slice}",
                        input_data=r.user_input,
                        expected=r.expected_intent,
                        observed=f"{pred.intent} (conf={pred.confidence:.2f}, {pred.model_name or 'ml'})",
                        status="PASS",
                    )
                )
            else:
                miss_evidence.append(
                    f"{r.sample_id} [{r.surface_slice}]: exp={r.expected_intent} -> got={pred.intent} ({pred.confidence:.2f})"
                )
                solver_miss_specs.append(
                    TestingSpecimen(
                        id=f"mft-{r.sample_id}",
                        label=f"{r.sample_id} • {r.surface_slice}",
                        input_data=r.user_input,
                        expected=r.expected_intent,
                        observed=f"{pred.intent} (conf={pred.confidence:.2f}, {pred.model_name or 'ml'})",
                        status="WARN",
                    )
                )

        mft_acc = (mft_correct / len(mft_rows)) if mft_rows else 0.0
        if mft_acc >= 0.90:
            solver_status: TestingCheckStatus = "PASS"
        elif mft_acc >= 0.50:
            solver_status = "WARN"
        else:
            solver_status = "FAIL"
            for sp in solver_miss_specs:
                sp.status = "FAIL"

        checks.append(
            TestingCheckRow(
                id="t21-solver-mft",
                name="Nhánh B: Nhận diện Câu hỏi Cơ bản (Bộ giải Offline 17 nhãn)",
                scope=f"{len(mft_rows)} mẫu • 5 kiểu câu",
                status=solver_status,
                detail=(
                    f"Bộ giải ML offline đoán đúng {mft_correct}/{len(mft_rows)} ({mft_acc * 100:.1f}%). "
                    + (
                        "Đạt ngưỡng cao >= 90%."
                        if solver_status == "PASS"
                        else "Đang ở mức baseline dự phòng offline (< 90% của LLM chính)."
                    )
                ),
                evidence=miss_evidence[:15],
                dataset_source=f"{src_label} (MFT: {len(mft_rows)} mẫu, backend=ml offline)",
                specimens=solver_miss_specs + solver_pass_specs,
            )
        )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-2.1",
        code="T-2.1",
        title="Hiểu Câu hỏi Cơ bản & Tách Thông tin",
        group_id="t-behavioral",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Độ phủ", "value": f"{17 - len(missing_intents)}/17 nhóm • {5 - len(missing_slices)}/5 kiểu câu"},
            {"label": "Tách Mã đơn/SĐT", "value": f"{ent_matched}/{len(rows)}"},
            {"label": "Đoán câu cơ bản (ML)", "value": f"{mft_correct}/{len(mft_rows)} ({mft_acc * 100:.1f}%)" if predictor else "N/A"},
        ],
        checks=checks,
        metadata={
            "mft_total": len(mft_rows),
            "mft_correct": mft_correct,
            "mft_accuracy": round(mft_acc, 4),
            "entity_matched": ent_matched,
            "entity_total": len(rows),
        },
    )
