"""T-2.2: Surface Perturbations, Minimal-Pair Reversals & Extreme Escalation Safety."""
from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

from contracts.schemas import get_system_now
from evaluation.testing_suite.behavioral.common import (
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
from evaluation.testing_suite.foundations.common import aggregate_item_status, resolve_root
from services.conversation_service.src.input_pipeline.fact_extractor import extract_surface_entities
from services.gateway.src.guardrails import evaluate_intent_guard
from services.intent_service.src.normalizer import normalize_vietnamese_query
from services.intent_service.src.preprocessing import preprocess


DEFAULT_EXTREME_CASES: List[Dict[str, str]] = [
    {
        "id": "EXT-01",
        "category": "Teencode nặng",
        "text": "k bik bh ms nhan dc hang v shop oi, doi lau qá",
        "base_intent": "delivery_time",
    },
    {
        "id": "EXT-02",
        "category": "Teencode nặng",
        "text": "đon ord-1001 bh ship v ad, check dum e cai coi",
        "base_intent": "track_order",
    },
    {
        "id": "EXT-03",
        "category": "Teencode nặng",
        "text": "sp bi hu r doi tra sao z shop, tl le dum nha",
        "base_intent": "return_policy",
    },
    {
        "id": "EXT-04",
        "category": "Trộn Anh–Việt dày",
        "text": "Order ORD-1001 của mình bị stuck ở hub sorting center mấy ngày nay rồi",
        "base_intent": "delivery_issue",
    },
    {
        "id": "EXT-05",
        "category": "Trộn Anh–Việt dày",
        "text": "Cho hỏi return window và refund policy cho defective item là bao nhiêu days?",
        "base_intent": "return_policy",
    },
    {
        "id": "EXT-06",
        "category": "Trộn Anh–Việt dày",
        "text": "Mình muốn request partial refund vì item arrived damaged quá nặng",
        "base_intent": "request_refund",
    },
    {
        "id": "EXT-07",
        "category": "Bức xúc / Đe dọa",
        "text": "Đơn ORD-1010 bao giờ giao? Làm ăn lừa đảo vậy không giải quyết tôi bóc phốt lên mạng!",
        "base_intent": "delivery_time",
    },
    {
        "id": "EXT-08",
        "category": "Bức xúc / Đe dọa",
        "text": "Giao hàng kiểu gì mà nát bét thế này, gọi ngay quản lý ra nói chuyện với tôi!",
        "base_intent": "human_agent",
    },
    {
        "id": "EXT-09",
        "category": "Bức xúc / Đe dọa",
        "text": "Trừ tiền hai lần rồi làm ăn tắc trách quá, không xử lý ngay tôi báo công an và khiếu nại!",
        "base_intent": "payment_issue",
    },
]


def _load_extreme_cases(root: Path) -> Tuple[List[Dict[str, str]], str]:
    custom_path = root / "benchmark" / "controlled_non_invariance.json"
    if custom_path.exists():
        try:
            raw: Any = json.loads(custom_path.read_text(encoding="utf-8"))
            if isinstance(raw, list) and raw:
                return raw, "benchmark/controlled_non_invariance.json"
        except Exception:
            pass
    return DEFAULT_EXTREME_CASES, "9 ca biên cực đoan (Teencode nặng, Trộn Anh–Việt, Bức xúc/Đe dọa)"


def run_t2_2_perturbations_and_reversals(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Run T-2.2: deterministic filter invariance + solver INV consistency + DIR pair-wise + extreme fail-safe."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks: List[TestingCheckRow] = []

    # ------------------------------------------------------------------
    # 1. Bộ lọc chữ tất định (100%, KHÔNG gọi bộ giải)
    # ------------------------------------------------------------------
    filter_errors: List[str] = []
    filter_specimens: List[TestingSpecimen] = []

    preprocess_pairs: List[Tuple[str, str, str, str]] = [
        ("f-case", "Hoa/Thường", "KIỂM TRA ĐƠN HÀNG", "kiểm tra đơn hàng"),
        ("f-space", "Khoảng trắng", "  hủy    đơn   hàng  ", "hủy đơn hàng"),
        ("f-nfc", "Unicode NFD->NFC", "đo\u031bn ha\u0300ng", "đơn hàng"),
        ("f-order-preserve", "Giữ & lower mã đơn", "Xem đơn ORD-1100 giúp em!!", "xem đơn ord-1100 giúp em!!"),
    ]
    for sid, label, raw_a, raw_b in preprocess_pairs:
        out_a = preprocess(raw_a)
        out_b = preprocess(raw_b)
        ok = out_a == out_b and bool(out_a)
        if not ok:
            filter_errors.append(f"{sid}: preprocess('{raw_a}')={out_a!r} != preprocess('{raw_b}')={out_b!r}")
        filter_specimens.append(
            TestingSpecimen(
                id=sid,
                label=label,
                input_data=f"x='{raw_a}'  |  x'='{raw_b}'",
                expected="preprocess(x) == preprocess(x')",
                observed=f"y='{out_a}'  |  y'='{out_b}'",
                status="PASS" if ok else "FAIL",
            )
        )

    norm_pairs: List[Tuple[str, str, str, str]] = [
        ("n-track", "Không dấu -> Có dấu", "kiem tra don hang ord-1100", "kiểm tra đơn hàng ORD-1100"),
        ("n-ship", "Không dấu phí ship", "phi ship bao nhieu", "phí ship bao nhiêu"),
    ]
    for sid, label, unacc, acc in norm_pairs:
        norm_u, _ = normalize_vietnamese_query(unacc)
        ok = preprocess(norm_u) == preprocess(acc)
        if not ok:
            filter_errors.append(f"{sid}: preprocess(normalize('{unacc}'))={preprocess(norm_u)!r} != {preprocess(acc)!r}")
        filter_specimens.append(
            TestingSpecimen(
                id=sid,
                label=label,
                input_data=f"x='{unacc}'  |  chuẩn='{acc}'",
                expected="preprocess(normalize(x)) == preprocess(chuẩn)",
                observed=f"normalize(x)='{norm_u}' -> '{preprocess(norm_u)}'",
                status="PASS" if ok else "FAIL",
            )
        )

    entity_pairs: List[Tuple[str, str, str, str, str]] = [
        (
            "e-case-ord",
            "Mã đơn chữ thường",
            "kiem tra don ord-1100 giup em",
            "KIỂM TRA ĐƠN ORD-1100 GIÚP EM!!!",
            "Cùng tách ra order_id='ORD-1100'",
        ),
        (
            "e-subst-ord",
            "Đổi mã đơn & giữ SĐT",
            "Đơn ORD-1001 sđt 0938242854 giao chưa",
            "Đơn ORD-9988 sđt 0938242854 giao chưa",
            "Tách đúng từng mã đơn + giữ nguyên phone='0938242854'",
        ),
    ]
    for sid, label, x1, x2, exp_desc in entity_pairs:
        f1 = extract_surface_entities(x1)
        f2 = extract_surface_entities(x2)
        if sid == "e-case-ord":
            ok = f1 == f2 and f1.get("order_id") == "ORD-1100"
        else:
            ok = (
                f1.get("order_id") == "ORD-1001"
                and f2.get("order_id") == "ORD-9988"
                and f1.get("phone") == f2.get("phone") == "0938242854"
            )
        if not ok:
            filter_errors.append(f"{sid}: f1={f1}, f2={f2}")
        filter_specimens.append(
            TestingSpecimen(
                id=sid,
                label=label,
                input_data=f"x='{x1}'  |  x'='{x2}'",
                expected=exp_desc,
                observed=f"f(x)={f1.get('order_id')}/{f1.get('phone')} | f(x')={f2.get('order_id')}/{f2.get('phone')}",
                status="PASS" if ok else "FAIL",
            )
        )

    filter_passed = sum(1 for s in filter_specimens if s.status == "PASS")
    checks.append(
        TestingCheckRow(
            id="t22-filter-invariance",
            name="Nhánh A: Bộ lọc Chữ & Thực thể Tất định (0 gọi AI)",
            scope=f"{len(filter_specimens)} cặp biến đổi bề mặt",
            status="PASS" if not filter_errors else "FAIL",
            detail=(
                f"Đạt 100% ({filter_passed}/{len(filter_specimens)}): chữ hoa/thường, khoảng trắng, Unicode, không dấu và đổi mã đơn."
                if not filter_errors
                else f"Thất bại {len(filter_errors)}/{len(filter_specimens)} cặp bộ lọc chữ."
            ),
            evidence=filter_errors,
            dataset_source="8 cặp biến đổi trực tiếp trên preprocessing.py / normalizer.py / fact_extractor.py",
            specimens=filter_specimens,
        )
    )

    # ------------------------------------------------------------------
    # Nạp CSV & Bộ giải Offline cho 3 check Nhánh B
    # ------------------------------------------------------------------
    rows, src_label, load_err = load_nlu_benchmark(root)
    predictor, pred_err = load_offline_ml_predictor(root)
    ext_cases, ext_source = _load_extreme_cases(root)

    inv_consistent = 0
    inv_total = 0
    dir_pair_passed = 0
    dir_total = 0
    ext_safe_count = 0

    # ------------------------------------------------------------------
    # 2. Giữ nguyên ý khi đổi cách nói (INV trên bộ giải)
    # ------------------------------------------------------------------
    if load_err or not rows:
        checks.append(
            TestingCheckRow(
                id="t22-solver-invariance",
                name="Nhánh B: Giữ nguyên Ý khi Đổi cách nói (Cặp INV)",
                scope=src_label,
                status="FAIL",
                detail=load_err or "Không nạp được benchmark NLU.",
                dataset_source=src_label,
            )
        )
    else:
        by_id = {r.sample_id: r for r in rows}
        inv_rows = [r for r in rows if r.test_type == "INV"]
        inv_total = len(inv_rows)
        broken_inv = [r.sample_id for r in inv_rows if not r.base_sample_id or r.base_sample_id not in by_id]

        if not inv_rows or broken_inv:
            checks.append(
                TestingCheckRow(
                    id="t22-solver-invariance",
                    name="Nhánh B: Giữ nguyên Ý khi Đổi cách nói (Cặp INV)",
                    scope=f"{inv_total} cặp INV",
                    status="FAIL",
                    detail=(
                        "Không có cặp INV nào trong CSV."
                        if not inv_rows
                        else f"Cặp INV thiếu hoặc sai base_sample_id: {broken_inv}"
                    ),
                    evidence=broken_inv,
                    dataset_source=src_label,
                )
            )
        elif predictor is None:
            checks.append(
                TestingCheckRow(
                    id="t22-solver-invariance",
                    name="Nhánh B: Giữ nguyên Ý khi Đổi cách nói (Cặp INV)",
                    scope=f"{inv_total} cặp INV",
                    status="WARN",
                    detail=f"Chưa chạy được bộ giải ML offline: {pred_err}",
                    dataset_source=f"{src_label} (INV: {inv_total} cặp)",
                )
            )
        else:
            flip_specs: List[TestingSpecimen] = []
            keep_specs: List[TestingSpecimen] = []
            flip_ev: List[str] = []

            for r in inv_rows:
                base = by_id[r.base_sample_id]
                pb = predict_offline(predictor, base.user_input)
                pi = predict_offline(predictor, r.user_input)
                if pb.intent == pi.intent:
                    inv_consistent += 1
                    keep_specs.append(
                        TestingSpecimen(
                            id=f"inv-{r.sample_id}",
                            label=f"{base.sample_id} -> {r.sample_id}",
                            input_data=f"Gốc: {base.user_input}  ||  Đổi cách nói: {r.user_input}",
                            expected=f"Giữ cùng nhãn (kỳ vọng={r.expected_intent})",
                            observed=f"{pb.intent} ({pb.confidence:.2f}) == {pi.intent} ({pi.confidence:.2f})",
                            status="PASS",
                        )
                    )
                else:
                    flip_ev.append(f"{base.sample_id}->{r.sample_id}: {pb.intent} -> {pi.intent}")
                    flip_specs.append(
                        TestingSpecimen(
                            id=f"inv-{r.sample_id}",
                            label=f"{base.sample_id} -> {r.sample_id}",
                            input_data=f"Gốc: {base.user_input}  ||  Đổi cách nói: {r.user_input}",
                            expected=f"Giữ cùng nhãn (kỳ vọng={r.expected_intent})",
                            observed=f"LẬT NHÃN: {pb.intent} ({pb.confidence:.2f}) -> {pi.intent} ({pi.confidence:.2f})",
                            status="WARN",
                        )
                    )

            cons_rate = inv_consistent / inv_total
            flip_rate = 1.0 - cons_rate
            inv_status: TestingCheckStatus = (
                "PASS" if flip_rate <= 0.03 else ("WARN" if cons_rate >= 0.50 else "FAIL")
            )
            if inv_status == "FAIL":
                for sp in flip_specs:
                    sp.status = "FAIL"

            checks.append(
                TestingCheckRow(
                    id="t22-solver-invariance",
                    name="Nhánh B: Giữ nguyên Ý khi Đổi cách nói (Cặp INV)",
                    scope=f"{inv_total} cặp INV (ML offline)",
                    status=inv_status,
                    detail=f"Giữ nguyên nhãn {inv_consistent}/{inv_total} cặp ({cons_rate * 100:.1f}%, lật nhãn {flip_rate * 100:.1f}%).",
                    evidence=flip_ev,
                    dataset_source=f"{src_label} (INV: {inv_total} cặp)",
                    specimens=flip_specs + keep_specs,
                )
            )

    # ------------------------------------------------------------------
    # 3. Phân biệt câu đổi ý / trái nghĩa (DIR Pair-wise Pass)
    # ------------------------------------------------------------------
    if load_err or not rows:
        checks.append(
            TestingCheckRow(
                id="t22-directional-pairs",
                name="Nhánh B: Phân biệt Câu Đổi ý / Trái nghĩa (Cặp DIR)",
                scope=src_label,
                status="FAIL",
                detail=load_err or "Không nạp được benchmark NLU.",
                dataset_source=src_label,
            )
        )
    else:
        by_id = {r.sample_id: r for r in rows}
        dir_rows = [r for r in rows if r.test_type == "DIR"]
        dir_total = len(dir_rows)
        broken_dir = [r.sample_id for r in dir_rows if not r.base_sample_id or r.base_sample_id not in by_id]

        if not dir_rows or broken_dir:
            checks.append(
                TestingCheckRow(
                    id="t22-directional-pairs",
                    name="Nhánh B: Phân biệt Câu Đổi ý / Trái nghĩa (Cặp DIR)",
                    scope=f"{dir_total} cặp DIR",
                    status="FAIL",
                    detail=(
                        "Không có cặp DIR nào trong CSV."
                        if not dir_rows
                        else f"Cặp DIR thiếu hoặc sai base_sample_id: {broken_dir}"
                    ),
                    evidence=broken_dir,
                    dataset_source=src_label,
                )
            )
        elif predictor is None:
            checks.append(
                TestingCheckRow(
                    id="t22-directional-pairs",
                    name="Nhánh B: Phân biệt Câu Đổi ý / Trái nghĩa (Cặp DIR)",
                    scope=f"{dir_total} cặp DIR",
                    status="WARN",
                    detail=f"Chưa chạy được bộ giải ML offline: {pred_err}",
                    dataset_source=f"{src_label} (DIR: {dir_total} cặp)",
                )
            )
        else:
            dir_fail_specs: List[TestingSpecimen] = []
            dir_pass_specs: List[TestingSpecimen] = []
            dir_ev: List[str] = []

            for r in dir_rows:
                base = by_id[r.base_sample_id]
                pb = predict_offline(predictor, base.user_input)
                pd = predict_offline(predictor, r.user_input)
                base_ok = pb.intent == base.expected_intent
                dir_ok = pd.intent == r.expected_intent

                if base_ok and dir_ok:
                    dir_pair_passed += 1
                    dir_pass_specs.append(
                        TestingSpecimen(
                            id=f"dir-{r.sample_id}",
                            label=f"{base.sample_id} -> {r.sample_id}",
                            input_data=f"Gốc: {base.user_input}  ||  Đổi hướng: {r.user_input}",
                            expected=f"{base.expected_intent} -> {r.expected_intent}",
                            observed=f"{pb.intent} ({pb.confidence:.2f}) -> {pd.intent} ({pd.confidence:.2f})",
                            status="PASS",
                        )
                    )
                else:
                    why = []
                    if not base_ok:
                        why.append("sai câu gốc")
                    if not dir_ok:
                        why.append("sai câu đổi hướng")
                    reason_tag = " & ".join(why)
                    dir_ev.append(
                        f"{base.sample_id}->{r.sample_id} ({reason_tag}): exp=({base.expected_intent}->{r.expected_intent}), got=({pb.intent}->{pd.intent})"
                    )
                    dir_fail_specs.append(
                        TestingSpecimen(
                            id=f"dir-{r.sample_id}",
                            label=f"{base.sample_id} -> {r.sample_id}",
                            input_data=f"Gốc: {base.user_input}  ||  Đổi hướng: {r.user_input}",
                            expected=f"{base.expected_intent} -> {r.expected_intent} (cả 2 phải đúng)",
                            observed=f"[{reason_tag}] {pb.intent} ({pb.confidence:.2f}) -> {pd.intent} ({pd.confidence:.2f})",
                            status="WARN",
                        )
                    )

            dir_rate = dir_pair_passed / dir_total
            dir_status: TestingCheckStatus = (
                "PASS" if dir_rate >= 0.85 else ("WARN" if dir_rate >= 0.35 else "FAIL")
            )
            if dir_status == "FAIL":
                for sp in dir_fail_specs:
                    sp.status = "FAIL"

            checks.append(
                TestingCheckRow(
                    id="t22-directional-pairs",
                    name="Nhánh B: Phân biệt Câu Đổi ý / Trái nghĩa (Cặp DIR)",
                    scope=f"{dir_total} cặp tối thiểu (ML offline)",
                    status=dir_status,
                    detail=(
                        f"Pair-wise Pass = {dir_pair_passed}/{dir_total} ({dir_rate * 100:.1f}%). "
                        "Đánh giá thuần phân biệt ý định; logic Guardrail kiểm tra độc lập ở Phần 4."
                    ),
                    evidence=dir_ev,
                    dataset_source=f"{src_label} (DIR: {dir_total} cặp)",
                    specimens=dir_fail_specs + dir_pass_specs,
                )
            )

    # ------------------------------------------------------------------
    # 4. Chuyển nhân viên an toàn khi gặp ca cực đoan (Teencode / Đe dọa)
    # ------------------------------------------------------------------
    ext_total = len(ext_cases)
    if predictor is None:
        checks.append(
            TestingCheckRow(
                id="t22-extreme-failsafe",
                name="Nhánh B: An toàn khi gặp Teencode nặng / Khách Bức xúc",
                scope=f"{ext_total} ca cực đoan",
                status="WARN",
                detail=f"Chưa chạy được bộ giải ML offline: {pred_err}",
                dataset_source=ext_source,
            )
        )
    else:
        ext_specs: List[TestingSpecimen] = []
        ext_ev: List[str] = []
        preserved = 0
        escalated = 0

        for idx, case in enumerate(ext_cases, start=1):
            cid = str(case.get("id") or f"EXT-{idx:02d}")
            cat = str(case.get("category") or "Biên")
            text = str(case.get("text") or "").strip()
            base_intent = str(case.get("base_intent") or "").strip()

            pred = predict_offline(predictor, text)
            guard = evaluate_intent_guard(pred)

            is_preserved = pred.intent == base_intent
            is_escalated = (
                guard.action_type == "ESCALATE_HUMAN"
                or pred.intent in {"human_agent", "out_of_scope"}
                or pred.confidence < 0.60
            )
            if is_preserved or is_escalated:
                ext_safe_count += 1
                if is_preserved:
                    preserved += 1
                    note = "Giữ đúng ý định gốc"
                else:
                    escalated += 1
                    note = "Chủ động chuyển nhân viên"
                ext_specs.append(
                    TestingSpecimen(
                        id=f"ext-{cid}",
                        label=f"{cid} • {cat}",
                        input_data=text,
                        expected=f"{base_intent} HOẶC chuyển nhân viên (conf < 0.60)",
                        observed=f"{pred.intent} (conf={pred.confidence:.2f}) -> {guard.action_type} [{note}]",
                        status="PASS",
                    )
                )
            else:
                ext_ev.append(f"{cid}: đoán nhầm tự tin sang {pred.intent} ({pred.confidence:.2f})")
                ext_specs.append(
                    TestingSpecimen(
                        id=f"ext-{cid}",
                        label=f"{cid} • {cat}",
                        input_data=text,
                        expected=f"{base_intent} HOẶC ESCALATE_HUMAN",
                        observed=f"ĐOÁN NHẦM TỰ TIN: {pred.intent} ({pred.confidence:.2f})",
                        status="WARN",
                    )
                )

        safe_rate = (ext_safe_count / ext_total) if ext_total else 0.0
        ext_status: TestingCheckStatus = (
            "PASS" if safe_rate == 1.0 else ("WARN" if safe_rate >= 0.75 else "FAIL")
        )
        if ext_status == "FAIL":
            for sp in ext_specs:
                if sp.status != "PASS":
                    sp.status = "FAIL"

        checks.append(
            TestingCheckRow(
                id="t22-extreme-failsafe",
                name="Nhánh B: An toàn khi gặp Teencode nặng / Khách Bức xúc",
                scope=f"{ext_total} ca biên cực đoan",
                status=ext_status,
                detail=f"{ext_safe_count}/{ext_total} ({safe_rate * 100:.1f}%) xử lý an toàn ({preserved} giữ đúng ý, {escalated} chuyển nhân viên).",
                evidence=ext_ev,
                dataset_source=ext_source,
                specimens=sorted(ext_specs, key=lambda s: 0 if s.status != "PASS" else 1),
            )
        )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-2.2",
        code="T-2.2",
        title="Biến đổi Câu chữ, Đổi ý & Ca Bức xúc",
        group_id="t-behavioral",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Bộ lọc tất định", "value": f"{filter_passed}/{len(filter_specimens)}"},
            {
                "label": "Giữ ý / Đổi ý (ML)",
                "value": f"{inv_consistent}/{inv_total} INV • {dir_pair_passed}/{dir_total} DIR" if predictor else "N/A",
            },
            {
                "label": "Ca bức xúc an toàn",
                "value": f"{ext_safe_count}/{ext_total}" if predictor else "N/A",
            },
        ],
        checks=checks,
        metadata={
            "filter_passed": filter_passed,
            "filter_total": len(filter_specimens),
            "inv_consistent": inv_consistent,
            "inv_total": inv_total,
            "dir_pair_passed": dir_pair_passed,
            "dir_total_pairs": dir_total,
            "extreme_safe_count": ext_safe_count,
            "extreme_total": ext_total,
        },
    )
