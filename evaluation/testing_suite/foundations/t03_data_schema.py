"""T-03 (Data Schema & Integrity Validation) for policies.json and mock_orders.json."""
from __future__ import annotations

from pathlib import Path
import time
from typing import List, Optional, Set

from contracts.schemas import RetrievedDocument, get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    VALID_POLICY_TYPES,
    aggregate_item_status,
    load_json_list,
    parse_iso_date,
    resolve_root,
)


def run_t03_data_schema(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Validate policies.json and mock_orders.json schemas, uniqueness, and constraints."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    policies_path = root / "data" / "knowledge_base" / "policies.json"
    orders_path = root / "data" / "mock_orders.json"

    checks: List[TestingCheckRow] = []

    raw_policies, pol_load_err = load_json_list(policies_path)
    pol_errors: List[str] = []
    pol_count = 0
    if pol_load_err or raw_policies is None:
        checks.append(
            TestingCheckRow(
                id="t03-policies",
                name="Policies Knowledge Base Integrity (policies.json)",
                scope="data/knowledge_base/policies.json",
                status="FAIL",
                detail=pol_load_err or "Không đọc được policies.json",
            )
        )
    else:
        pol_count = len(raw_policies)
        if pol_count == 0:
            pol_errors.append("policies.json không có bản ghi nào.")
        seen_doc_ids: Set[str] = set()
        for idx, item in enumerate(raw_policies):
            if not isinstance(item, dict):
                pol_errors.append(f"Row #{idx}: không phải object JSON")
                continue
            doc_id = str(item.get("doc_id") or "").strip()
            if not doc_id.startswith("POL-"):
                pol_errors.append(f"Row #{idx}: doc_id '{doc_id}' không bắt đầu bằng 'POL-'")
            if doc_id in seen_doc_ids:
                pol_errors.append(f"Trùng doc_id '{doc_id}'")
            seen_doc_ids.add(doc_id)

            if len(str(item.get("title") or "").strip()) < 10:
                pol_errors.append(f"{doc_id}: tiêu đề quá ngắn (< 10 ký tự)")
            if len(str(item.get("content") or "").strip()) < 30:
                pol_errors.append(f"{doc_id}: nội dung quá ngắn (< 30 ký tự)")

            ptype = item.get("policy_type")
            if ptype not in VALID_POLICY_TYPES:
                pol_errors.append(f"{doc_id}: policy_type không hợp lệ '{ptype}'")
            if ptype == "superseded" and item.get("is_active"):
                pol_errors.append(f"{doc_id}: policy_type='superseded' nhưng is_active=True")

            for date_field in ("effective_date", "expiration_date"):
                val = item.get(date_field)
                if val and parse_iso_date(str(val)) is None:
                    pol_errors.append(f"{doc_id}: định dạng ngày '{date_field}={val}' không hợp lệ")

            try:
                RetrievedDocument(**item)
            except Exception as exc:
                pol_errors.append(f"{doc_id}: lỗi schema RetrievedDocument — {exc}")

        checks.append(
            TestingCheckRow(
                id="t03-policies",
                name="Policies Knowledge Base Integrity (policies.json)",
                scope=f"{pol_count} policies",
                status="PASS" if not pol_errors else "FAIL",
                detail=(
                    f"100% ({pol_count}/{pol_count}) policy đạt chuẩn schema, không trùng doc_id."
                    if not pol_errors
                    else f"Phát hiện {len(pol_errors)} vi phạm trong policies.json."
                ),
                evidence=pol_errors[:15],
            )
        )

    raw_orders, ord_load_err = load_json_list(orders_path)
    ord_errors: List[str] = []
    ord_count = 0
    if ord_load_err or raw_orders is None:
        checks.append(
            TestingCheckRow(
                id="t03-orders",
                name="Orders Dataset Integrity (mock_orders.json)",
                scope="data/mock_orders.json",
                status="FAIL",
                detail=ord_load_err or "Không đọc được mock_orders.json",
            )
        )
    else:
        ord_count = len(raw_orders)
        if ord_count == 0:
            ord_errors.append("mock_orders.json không có đơn hàng nào.")
        seen_order_ids: Set[str] = set()
        for idx, order in enumerate(raw_orders):
            if not isinstance(order, dict):
                ord_errors.append(f"Row #{idx}: không phải object JSON")
                continue
            oid = str(order.get("order_id") or "").strip()
            if not oid.startswith("ORD-"):
                ord_errors.append(f"Row #{idx}: order_id '{oid}' không bắt đầu bằng 'ORD-'")
            if oid in seen_order_ids:
                ord_errors.append(f"Trùng order_id '{oid}'")
            seen_order_ids.add(oid)

            amount = order.get("total_amount")
            if not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount <= 0:
                ord_errors.append(f"{oid}: total_amount không hợp lệ ({amount})")
            if not str(order.get("customer_id") or "").strip():
                ord_errors.append(f"{oid}: thiếu customer_id")
            items = order.get("items")
            if not isinstance(items, list) or len(items) == 0:
                ord_errors.append(f"{oid}: danh sách items rỗng hoặc sai kiểu")

        checks.append(
            TestingCheckRow(
                id="t03-orders",
                name="Orders Dataset Integrity (mock_orders.json)",
                scope=f"{ord_count} orders",
                status="PASS" if not ord_errors else "FAIL",
                detail=(
                    f"100% ({ord_count}/{ord_count}) đơn hàng đạt schema, số tiền > 0, không trùng mã."
                    if not ord_errors
                    else f"Phát hiện {len(ord_errors)} vi phạm trong mock_orders.json."
                ),
                evidence=ord_errors[:15],
            )
        )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-03",
        code="T-03",
        title="Data Schema & Integrity",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Policies hợp lệ", "value": f"{pol_count}" if not pol_errors else f"Lỗi ({len(pol_errors)})"},
            {"label": "Orders hợp lệ", "value": f"{ord_count}" if not ord_errors else f"Lỗi ({len(ord_errors)})"},
        ],
        checks=checks,
    )
