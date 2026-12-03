"""T-1.2: Data Schema Integrity, Vietnam Timezone (+07:00) & Active Benchmark Hygiene."""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import time
from typing import Dict, List, Optional, Sequence, Set, Tuple

from contracts.schemas import RetrievedDocument, VN_TZ, get_vn_now, get_vn_today
from evaluation.testing_suite.contracts import (
    TestingCheckRow,
    TestingCheckStatus,
    TestingItemResult,
    TestingSpecimen,
)
from evaluation.testing_suite.foundations.common import (
    VALID_POLICY_TYPES,
    aggregate_item_status,
    extract_few_shot_examples,
    load_json_list,
    normalize_text,
    parse_iso_date,
    resolve_root,
    token_jaccard,
)


def _sortable_vn_timestamp(ts: str) -> datetime:
    cleaned = (ts or "").strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def _read_csv_queries(csv_path: Path, candidate_cols: Sequence[str] = ("user_input", "text", "query", "customer_query")) -> List[str]:
    if not csv_path.exists():
        return []
    queries: List[str] = []
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return []
        col = next((c for c in candidate_cols if c in reader.fieldnames), None)
        if not col:
            return []
        for row in reader:
            val = str(row.get(col) or "").strip()
            if val:
                queries.append(val)
    return queries


def _read_retrieval_json_queries(json_path: Path) -> List[str]:
    raw, err = load_json_list(json_path)
    if err or raw is None:
        return []
    return [
        str(item.get("query") or "").strip()
        for item in raw
        if isinstance(item, dict) and str(item.get("query") or "").strip()
    ]


def _compare_pools(
    train_texts: Sequence[str],
    eval_texts: Sequence[str],
    jaccard_threshold: float = 0.85,
) -> Tuple[List[str], List[str], List[Tuple[str, float, str]]]:
    train_norm = [
        (normalize_text(t), normalize_text(t, strip_accents_flag=True), t)
        for t in train_texts
        if normalize_text(t)
    ]
    train_exact_map: Dict[str, str] = {}
    for norm, norm_no_acc, raw in train_norm:
        train_exact_map.setdefault(norm, raw)
        train_exact_map.setdefault(norm_no_acc, raw)

    exact_hits: List[str] = []
    near_hits: List[str] = []
    clean_samples: List[Tuple[str, float, str]] = []

    for eval_raw in eval_texts:
        ev_norm = normalize_text(eval_raw)
        ev_no_acc = normalize_text(eval_raw, strip_accents_flag=True)
        if not ev_norm:
            continue
        if ev_norm in train_exact_map:
            exact_hits.append(f"Trùng khớp: '{eval_raw}' == '{train_exact_map[ev_norm]}'")
            continue
        if ev_no_acc in train_exact_map:
            exact_hits.append(f"Trùng không dấu: '{eval_raw}' == '{train_exact_map[ev_no_acc]}'")
            continue

        best_sim = 0.0
        best_ref = ""
        near_matched = False
        for _tr_norm, tr_no_acc, tr_raw in train_norm:
            if len(ev_no_acc.split()) < 4 or len(tr_no_acc.split()) < 4:
                continue
            sim = token_jaccard(ev_no_acc, tr_no_acc)
            if sim > best_sim:
                best_sim = sim
                best_ref = tr_raw
            if sim >= jaccard_threshold:
                near_hits.append(f"Gần trùng ({sim:.2f}): '{eval_raw}' ~ '{tr_raw}'")
                near_matched = True
                break
        if not near_matched and len(clean_samples) < 6:
            clean_samples.append((eval_raw, best_sim, best_ref))

    return exact_hits, near_hits, clean_samples


def run_t1_2_data_and_temporal(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Validate policies/orders integrity, +07:00 effective policies, and active benchmark hygiene."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    policies_path = root / "data" / "knowledge_base" / "policies.json"
    orders_path = root / "data" / "mock_orders.json"
    checks: List[TestingCheckRow] = []

    # ------------------------------------------------------------------
    # 1. Kho dữ liệu gốc (policies.json + mock_orders.json)
    # ------------------------------------------------------------------
    raw_policies, pol_err = load_json_list(policies_path)
    raw_orders, ord_err = load_json_list(orders_path)

    schema_errors: List[str] = []
    schema_fail_specs: List[TestingSpecimen] = []
    schema_pass_specs: List[TestingSpecimen] = []
    pol_count = 0
    ord_count = 0

    if pol_err or raw_policies is None:
        schema_errors.append(pol_err or "Không đọc được policies.json")
    else:
        pol_count = len(raw_policies)
        if pol_count == 0:
            schema_errors.append("policies.json rỗng.")
        seen_doc_ids: Set[str] = set()
        for idx, item in enumerate(raw_policies):
            if not isinstance(item, dict):
                schema_errors.append(f"policies[{idx}]: không phải object JSON")
                continue
            row_errs: List[str] = []
            doc_id = str(item.get("doc_id") or "").strip()
            if not doc_id.startswith("POL-"):
                row_errs.append(f"doc_id '{doc_id}' không bắt đầu bằng 'POL-'")
            if doc_id in seen_doc_ids:
                row_errs.append(f"Trùng doc_id '{doc_id}'")
            seen_doc_ids.add(doc_id)

            title_str = str(item.get("title") or "").strip()
            content_str = str(item.get("content") or "").strip()
            if len(title_str) < 10:
                row_errs.append(f"tiêu đề ngắn ({len(title_str)} < 10 ký tự)")
            if len(content_str) < 30:
                row_errs.append(f"nội dung ngắn ({len(content_str)} < 30 ký tự)")

            ptype = item.get("policy_type")
            if ptype not in VALID_POLICY_TYPES:
                row_errs.append(f"policy_type lạ '{ptype}'")
            if ptype == "superseded" and item.get("is_active"):
                row_errs.append("policy_type='superseded' nhưng is_active=True")

            for date_field in ("effective_date", "expiration_date"):
                val = item.get(date_field)
                if val and parse_iso_date(str(val)) is None:
                    row_errs.append(f"sai định dạng {date_field}={val}")

            try:
                RetrievedDocument(**item)
            except Exception as exc:
                row_errs.append(f"sai schema RetrievedDocument: {exc}")

            if row_errs:
                for re_msg in row_errs:
                    schema_errors.append(f"{doc_id or f'POL#{idx}'}: {re_msg}")
                schema_fail_specs.append(
                    TestingSpecimen(
                        id=f"sch-pol-{idx}",
                        label=doc_id or f"POL#{idx}",
                        input_data=f"{title_str[:45]} (type={ptype}, active={item.get('is_active')})",
                        expected="Đạt chuẩn RetrievedDocument, không trùng ID",
                        observed="; ".join(row_errs),
                        status="FAIL",
                    )
                )
            elif len(schema_pass_specs) < 6:
                schema_pass_specs.append(
                    TestingSpecimen(
                        id=f"sch-pol-{idx}",
                        label=doc_id,
                        input_data=f"{title_str[:48]} (type={ptype}, active={item.get('is_active')})",
                        expected="Đạt chuẩn RetrievedDocument",
                        observed="Hợp lệ",
                        status="PASS",
                    )
                )

    if ord_err or raw_orders is None:
        schema_errors.append(ord_err or "Không đọc được mock_orders.json")
    else:
        ord_count = len(raw_orders)
        if ord_count == 0:
            schema_errors.append("mock_orders.json rỗng.")
        seen_order_ids: Set[str] = set()
        ord_pass_added = 0
        for idx, order in enumerate(raw_orders):
            if not isinstance(order, dict):
                schema_errors.append(f"orders[{idx}]: không phải object JSON")
                continue
            row_errs = []
            oid = str(order.get("order_id") or "").strip()
            if not oid.startswith("ORD-"):
                row_errs.append(f"order_id '{oid}' không bắt đầu bằng 'ORD-'")
            if oid in seen_order_ids:
                row_errs.append(f"Trùng order_id '{oid}'")
            seen_order_ids.add(oid)

            amount = order.get("total_amount")
            if not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount <= 0:
                row_errs.append(f"total_amount không hợp lệ ({amount})")
            cust_id = str(order.get("customer_id") or "").strip()
            if not cust_id:
                row_errs.append("thiếu customer_id")
            items = order.get("items")
            if not isinstance(items, list) or len(items) == 0:
                row_errs.append("danh sách items rỗng")

            if row_errs:
                for re_msg in row_errs:
                    schema_errors.append(f"{oid or f'ORD#{idx}'}: {re_msg}")
                schema_fail_specs.append(
                    TestingSpecimen(
                        id=f"sch-ord-{idx}",
                        label=oid or f"ORD#{idx}",
                        input_data=f"cust={cust_id or 'NULL'}, amount={amount}",
                        expected="order_id='ORD-*', total_amount > 0, đủ customer_id & items",
                        observed="; ".join(row_errs),
                        status="FAIL",
                    )
                )
            elif ord_pass_added < 6:
                ord_pass_added += 1
                schema_pass_specs.append(
                    TestingSpecimen(
                        id=f"sch-ord-{idx}",
                        label=oid,
                        input_data=f"cust={cust_id}, total={amount:,}đ, items={len(items)}",
                        expected="Không trùng mã, tiền > 0, đủ sản phẩm",
                        observed=f"Hợp lệ ({order.get('order_status', 'N/A')})",
                        status="PASS",
                    )
                )

    checks.append(
        TestingCheckRow(
            id="t12-schema",
            name="Toàn vẹn Kho Chính sách & Đơn hàng",
            scope=f"{pol_count} policies • {ord_count} orders",
            status="PASS" if not schema_errors else "FAIL",
            detail=(
                f"100% dữ liệu đạt chuẩn ({pol_count} chính sách, {ord_count} đơn hàng): không trùng mã, không âm tiền."
                if not schema_errors
                else f"Phát hiện {len(schema_errors)} lỗi toàn vẹn dữ liệu."
            ),
            evidence=schema_errors[:15],
            dataset_source=f"policies.json ({pol_count}) + mock_orders.json ({ord_count})",
            specimens=(schema_fail_specs + schema_pass_specs)[:14],
        )
    )

    # ------------------------------------------------------------------
    # 2. Giờ Việt Nam (+07:00) & Hiệu lực Chính sách
    # ------------------------------------------------------------------
    vn_now = get_vn_now()
    vn_today = get_vn_today()
    vn_iso = vn_now.isoformat(timespec="seconds")
    utc_epoch_ms = int(vn_now.timestamp() * 1000)

    temporal_errors: List[str] = []
    temp_fail_specs: List[TestingSpecimen] = []
    temp_pass_specs: List[TestingSpecimen] = []

    offset = vn_now.utcoffset()
    offset_ok = offset == timedelta(hours=7) and "+07:00" in vn_iso
    if not offset_ok:
        temporal_errors.append(f"Sai múi giờ hệ thống: {vn_iso} (offset={offset})")
    temp_pass_specs.append(
        TestingSpecimen(
            id="tz-sys",
            label="Múi giờ +07:00",
            input_data="get_vn_now()",
            expected="UTC offset == +07:00",
            observed=f"{vn_iso} (offset={offset})",
            status="PASS" if offset_ok else "FAIL",
        )
    )

    active_count = 0
    expired_count = 0
    superseded_count = 0
    if raw_policies is not None:
        for idx, item in enumerate(raw_policies):
            if not isinstance(item, dict):
                continue
            doc_id = str(item.get("doc_id") or "DOC")
            ptype = str(item.get("policy_type") or "permanent").lower()
            is_active = bool(item.get("is_active"))
            eff_date = parse_iso_date(item.get("effective_date"))
            exp_date = parse_iso_date(item.get("expiration_date"))

            violation: Optional[str] = None
            if ptype == "superseded":
                superseded_count += 1
                if is_active:
                    violation = f"{doc_id}: đã bị thay thế (superseded) nhưng is_active=True"
            elif exp_date and vn_today > exp_date:
                expired_count += 1
                if is_active:
                    violation = f"{doc_id}: hết hạn {exp_date.isoformat()} nhưng is_active=True"
            elif eff_date and vn_today < eff_date:
                if is_active:
                    violation = f"{doc_id}: chưa đến ngày hiệu lực {eff_date.isoformat()} nhưng is_active=True"
            elif is_active:
                active_count += 1

            date_window = f"{eff_date.isoformat() if eff_date else '∞'} .. {exp_date.isoformat() if exp_date else '∞'}"
            if violation:
                temporal_errors.append(violation)
                temp_fail_specs.append(
                    TestingSpecimen(
                        id=f"tz-pol-{idx}",
                        label=doc_id,
                        input_data=f"type={ptype}, [{date_window}], active={is_active}",
                        expected=f"Chặn hiệu lực ngoài ngày {vn_today.isoformat()}",
                        observed=violation,
                        status="FAIL",
                    )
                )
            elif len(temp_pass_specs) < 8:
                temp_pass_specs.append(
                    TestingSpecimen(
                        id=f"tz-pol-{idx}",
                        label=doc_id,
                        input_data=f"type={ptype}, [{date_window}], active={is_active}",
                        expected="Trạng thái khớp ngày VN",
                        observed=f"Hợp lệ tại {vn_today.isoformat()}",
                        status="PASS",
                    )
                )

    before_midnight = datetime(2026, 12, 2, 23, 59, 59, tzinfo=VN_TZ)
    after_midnight = datetime(2026, 12, 3, 0, 0, 1, tzinfo=VN_TZ)
    midnight_ok = before_midnight.date() == date(2026, 12, 2) and after_midnight.date() == date(2026, 12, 3)
    if not midnight_ok:
        temporal_errors.append("Chuyển ngày nửa đêm 23:59 -> 00:01 (+07:00) sai.")
    mixed_samples = [
        ("t_late_vn", "2026-12-02T23:59:59+07:00"),
        ("t_naive_mid", "2026-12-03T00:05:00"),
        ("t_utc_prev", "2026-12-02T16:30:00Z"),
    ]
    sorted_ids = [lbl for lbl, _ in sorted(mixed_samples, key=lambda p: _sortable_vn_timestamp(p[1]))]
    sort_ok = sorted_ids == ["t_utc_prev", "t_late_vn", "t_naive_mid"]
    if not sort_ok:
        temporal_errors.append(f"Sắp xếp lẫn UTC/Naive/+07:00 sai: {sorted_ids}")

    temp_pass_specs.append(
        TestingSpecimen(
            id="tz-midnight-sort",
            label="Nửa đêm & Sắp xếp",
            input_data="23:59+07 -> 00:01+07 & [UTC, Naive, +07:00]",
            expected="Đổi ngày đúng & xếp đúng thứ tự thời gian thực",
            observed=f"midnight_ok={midnight_ok}, order={sorted_ids}",
            status="PASS" if (midnight_ok and sort_ok) else "FAIL",
        )
    )

    checks.append(
        TestingCheckRow(
            id="t12-temporal-vn",
            name="Giờ Chuẩn Việt Nam (+07:00) & Chặn Chính sách Hết hạn",
            scope=f"Ngày VN: {vn_today.isoformat()}",
            status="PASS" if not temporal_errors else "FAIL",
            detail=(
                f"Chuẩn +07:00 ({vn_iso}) • Hiệu lực: {active_count} • Đã khóa (hết hạn/thay thế): {expired_count + superseded_count} • Ca biên nửa đêm đạt."
                if not temporal_errors
                else f"Phát hiện {len(temporal_errors)} vi phạm thời gian / chính sách hết hạn."
            ),
            evidence=temporal_errors[:15],
            dataset_source=f"contracts/schemas.py + policies.json ({vn_today.isoformat()})",
            specimens=(temp_fail_specs + temp_pass_specs)[:12],
        )
    )

    # ------------------------------------------------------------------
    # 3. Chống trùng lặp đề kiểm thử (chỉ kiểm tra bộ dữ liệu có thật)
    # ------------------------------------------------------------------
    few_shot_queries = extract_few_shot_examples(
        root / "services" / "intent_service" / "src" / "llm_classifier.py"
    )
    cl_queries = _read_csv_queries(
        root / "data" / "continual_learning_dataset.csv",
        ("customer_query", "query", "text"),
    )
    train_pool = few_shot_queries + cl_queries

    active_benchmarks: List[Tuple[str, str, List[str], bool]] = []
    rag_queries = _read_retrieval_json_queries(root / "data" / "retrieval_eval.json")
    if rag_queries:
        active_benchmarks.append(("rag-eval", "data/retrieval_eval.json", rag_queries, True))

    nlu_tpl_queries = _read_csv_queries(root / "benchmark" / "nlu_benchmark_template.csv")
    if nlu_tpl_queries:
        active_benchmarks.append(("nlu-tpl", "benchmark/nlu_benchmark_template.csv", nlu_tpl_queries, False))

    for csv_name in ("nlu_benchmark.csv", "real_vi_handwritten.csv"):
        extra_q = _read_csv_queries(root / "data" / "eval" / csv_name)
        if extra_q:
            active_benchmarks.append((csv_name, f"data/eval/{csv_name}", extra_q, True))

    hard_leaks: List[str] = []
    warn_leaks: List[str] = []
    hygiene_specs: List[TestingSpecimen] = []

    for bid, blabel, eval_queries, is_strict in active_benchmarks:
        ex, nr, clean_samples = _compare_pools(train_pool, eval_queries)
        leaked = ex + nr
        if leaked:
            if is_strict:
                hard_leaks.extend([f"[{blabel}] {h}" for h in leaked])
            else:
                warn_leaks.extend([f"[{blabel}] {h}" for h in leaked])
            for idx, hit in enumerate(leaked[:6]):
                hygiene_specs.append(
                    TestingSpecimen(
                        id=f"hyg-{bid}-hit-{idx}",
                        label=blabel,
                        input_data=hit,
                        expected="0 câu trùng mẫu trong prompt/log",
                        observed=hit,
                        status="FAIL" if is_strict else "WARN",
                    )
                )
        for idx, (q, sim, ref) in enumerate(clean_samples[:4]):
            hygiene_specs.append(
                TestingSpecimen(
                    id=f"hyg-{bid}-ok-{idx}",
                    label=blabel,
                    input_data=q,
                    expected="Không trùng Exact & Jaccard < 0.85",
                    observed=f"Sạch (max Jaccard={sim:.2f}" + (f" vs '{ref[:30]}')" if ref else ")"),
                    status="PASS",
                )
            )

    if not active_benchmarks:
        hygiene_status: TestingCheckStatus = "WARN"
        hygiene_detail = "Chưa tìm thấy tệp câu hỏi đánh giá nào có dữ liệu trên đĩa."
    elif hard_leaks:
        hygiene_status = "FAIL"
        hygiene_detail = f"Phát hiện {len(hard_leaks)} câu trùng lặp trong tập đánh giá chính thức."
    elif warn_leaks:
        hygiene_status = "WARN"
        hygiene_detail = (
            f"Đã quét {sum(len(x[2]) for x in active_benchmarks)} câu trên {len(active_benchmarks)} bộ đề thật: "
            f"0 rò rỉ trên bộ chính thức, nhưng có {len(warn_leaks)} câu trong benchmark/nlu_benchmark_template.csv trùng ví dụ prompt."
        )
    else:
        hygiene_status = "PASS"
        hygiene_detail = (
            f"Sạch 100%: 0 câu trùng lặp giữa {len(train_pool)} câu nguồn prompt/log và "
            f"{sum(len(x[2]) for x in active_benchmarks)} câu đánh giá đang có."
        )

    checks.append(
        TestingCheckRow(
            id="t12-benchmark-hygiene",
            name="Chống Trùng lặp Đề kiểm thử (Benchmark Hygiene)",
            scope=f"{len(active_benchmarks)} bộ đề đang có vs {len(train_pool)} câu nguồn",
            status=hygiene_status,
            detail=hygiene_detail,
            evidence=(hard_leaks + warn_leaks)[:15],
            dataset_source=", ".join(x[1] for x in active_benchmarks) if active_benchmarks else "Chưa có bộ đề",
            specimens=hygiene_specs,
        )
    )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-1.2",
        code="T-1.2",
        title="Dữ liệu & Giờ Việt Nam (+07:00)",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=vn_iso,
        summary_metrics=[
            {"label": "Giờ chuẩn VN", "value": vn_iso},
            {"label": "Kho chính sách / đơn", "value": f"{pol_count} / {ord_count}"},
            {"label": "Câu trùng lặp đề", "value": str(len(hard_leaks) + len(warn_leaks))},
        ],
        checks=checks,
        metadata={
            "server_vn_now_iso": vn_iso,
            "server_utc_epoch_ms": utc_epoch_ms,
            "expected_utc_offset_minutes": 420,
            "active_policies": active_count,
            "expired_policies": expired_count,
            "superseded_policies": superseded_count,
        },
    )
