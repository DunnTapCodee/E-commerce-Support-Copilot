"""T-04 (Temporal & Timezone Policy Validation +07:00)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import time
from typing import List, Optional

from contracts.schemas import VN_TZ, get_vn_now, get_vn_today
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    load_json_list,
    parse_iso_date,
    resolve_root,
)


def _sortable_vn_timestamp(ts: str) -> datetime:
    cleaned = (ts or "").strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def run_t04_temporal_timezone(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Validate +07:00 timezone standard, active/expired policy audit, and midnight boundaries."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    vn_now = get_vn_now()
    vn_today = get_vn_today()
    vn_iso = vn_now.isoformat(timespec="seconds")
    utc_epoch_ms = int(vn_now.timestamp() * 1000)

    checks: List[TestingCheckRow] = []

    offset = vn_now.utcoffset()
    offset_ok = offset == timedelta(hours=7) and "+07:00" in vn_iso
    checks.append(
        TestingCheckRow(
            id="t04-tz-standard",
            name="Chuẩn múi giờ hệ thống Asia/Ho_Chi_Minh (+07:00)",
            scope="contracts/schemas.py (ADR-003)",
            status="PASS" if offset_ok else "FAIL",
            detail=(
                f"Giờ hệ thống chuẩn: {vn_iso} (UTC offset +07:00)."
                if offset_ok
                else f"Sai lệch múi giờ hệ thống: {vn_iso} (offset={offset})."
            ),
        )
    )

    policies_path = root / "data" / "knowledge_base" / "policies.json"
    raw_policies, pol_err = load_json_list(policies_path)
    active_count = 0
    expired_count = 0
    superseded_count = 0
    temporal_violations: List[str] = []

    if pol_err or raw_policies is None:
        checks.append(
            TestingCheckRow(
                id="t04-policy-audit",
                name="Kiểm tra hiệu lực chính sách theo ngày VN hiện tại",
                scope="data/knowledge_base/policies.json",
                status="FAIL",
                detail=pol_err or "Không đọc được policies.json",
            )
        )
    else:
        for item in raw_policies:
            if not isinstance(item, dict):
                continue
            doc_id = str(item.get("doc_id") or "DOC")
            ptype = str(item.get("policy_type") or "permanent").lower()
            is_active = bool(item.get("is_active"))
            eff_date = parse_iso_date(item.get("effective_date"))
            exp_date = parse_iso_date(item.get("expiration_date"))

            if ptype == "superseded":
                superseded_count += 1
                if is_active:
                    temporal_violations.append(f"{doc_id}: đã bị thay thế (superseded) nhưng is_active=True")
            elif exp_date and vn_today > exp_date:
                expired_count += 1
                if is_active:
                    temporal_violations.append(
                        f"{doc_id}: đã quá hạn {exp_date.isoformat()} (hôm nay {vn_today.isoformat()}) nhưng is_active=True"
                    )
            elif eff_date and vn_today < eff_date:
                if is_active:
                    temporal_violations.append(
                        f"{doc_id}: chưa tới ngày hiệu lực {eff_date.isoformat()} nhưng is_active=True"
                    )
            elif is_active:
                active_count += 1

        checks.append(
            TestingCheckRow(
                id="t04-policy-audit",
                name="Kiểm tra hiệu lực chính sách theo ngày VN hiện tại",
                scope=f"Ngày chuẩn VN: {vn_today.isoformat()}",
                status="PASS" if not temporal_violations else "FAIL",
                detail=(
                    f"Đang hiệu lực: {active_count} • Hết hạn: {expired_count} • Superseded: {superseded_count} (0 chính sách quá hạn bị bật)."
                    if not temporal_violations
                    else f"Phát hiện {len(temporal_violations)} chính sách quá hạn/superseded vẫn đang active."
                ),
                evidence=temporal_violations[:15],
            )
        )

    boundary_errors: List[str] = []
    before_midnight = datetime(2026, 12, 2, 23, 59, 59, tzinfo=VN_TZ)
    after_midnight = datetime(2026, 12, 3, 0, 0, 1, tzinfo=VN_TZ)
    if before_midnight.date() != date(2026, 12, 2) or after_midnight.date() != date(2026, 12, 3):
        boundary_errors.append("Ranh giới nửa đêm 23:59:59 -> 00:00:01 (+07:00) chuyển ngày sai.")
    if before_midnight.astimezone(timezone.utc).date() != after_midnight.astimezone(timezone.utc).date():
        boundary_errors.append("Kiểm tra đối chiếu UTC thất bại.")

    mixed_samples = [
        ("t_late_vn", "2026-12-02T23:59:59+07:00"),
        ("t_naive_mid", "2026-12-03T00:05:00"),
        ("t_utc_prev", "2026-12-02T16:30:00Z"),
    ]
    sorted_ids = [label for label, _ in sorted(mixed_samples, key=lambda pair: _sortable_vn_timestamp(pair[1]))]
    if sorted_ids != ["t_utc_prev", "t_late_vn", "t_naive_mid"]:
        boundary_errors.append(f"Sắp xếp lẫn UTC/naive/+07:00 sai thứ tự: {sorted_ids}")

    checks.append(
        TestingCheckRow(
            id="t04-boundary",
            name="Ca biên nửa đêm (23:59 -> 00:01 +07:00) & Sắp xếp hỗn hợp",
            scope="UTC vs Naive vs +07:00",
            status="PASS" if not boundary_errors else "FAIL",
            detail=(
                "Ranh giới chuyển ngày 23:59:59 -> 00:00:01 (+07:00) và sắp xếp lẫn timestamp đều chính xác."
                if not boundary_errors
                else "Lỗi xử lý ranh giới nửa đêm hoặc sắp xếp timestamp."
            ),
            evidence=boundary_errors,
        )
    )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-04",
        code="T-04",
        title="Temporal & Timezone (+07:00)",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=vn_iso,
        summary_metrics=[
            {"label": "Giờ chuẩn VN", "value": vn_iso},
            {"label": "Policy hiệu lực", "value": str(active_count)},
            {"label": "Hết hạn / Superseded", "value": f"{expired_count} / {superseded_count}"},
        ],
        checks=checks,
        metadata={
            "server_vn_now_iso": vn_iso,
            "server_utc_epoch_ms": utc_epoch_ms,
            "expected_utc_offset_minutes": 420,
        },
    )
