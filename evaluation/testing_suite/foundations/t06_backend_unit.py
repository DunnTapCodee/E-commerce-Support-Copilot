"""T-06: Backend Unit Testing for core isolated helpers and policy rollback."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import tempfile
import time
from typing import List, Optional
from unittest.mock import AsyncMock

from contracts.schemas import PolicyRollbackRequest, get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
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


def run_t06_backend_unit(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Run deterministic unit checks on normalizer, fact extractor, order tools, and policy rollback."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks: List[TestingCheckRow] = []

    # 1. Normalizer
    norm_errors: List[str] = []
    if not has_vietnamese_accents("đơn hàng giao trễ"):
        norm_errors.append("has_vietnamese_accents trả False cho chuỗi có dấu.")
    if has_vietnamese_accents("kiem tra don hang ord-1002"):
        norm_errors.append("has_vietnamese_accents trả True cho chuỗi không dấu.")
    norm_unaccented, modified_unaccented = normalize_vietnamese_query("  kiem tra don hang ord-1002  ")
    if not modified_unaccented or not has_vietnamese_accents(norm_unaccented):
        norm_errors.append(f"Chuẩn hóa câu không dấu thất bại: ({norm_unaccented!r}, modified={modified_unaccented})")
    norm_accented, modified_accented = normalize_vietnamese_query("Kiểm tra đơn hàng ORD-1002")
    if modified_accented or "Kiểm tra" not in norm_accented:
        norm_errors.append(f"Chuẩn hóa câu đã có dấu bị sửa ngoài ý muốn: ({norm_accented!r}, modified={modified_accented})")

    checks.append(
        TestingCheckRow(
            id="t06-normalizer",
            name="Vietnamese Query Normalizer",
            scope="services/intent_service/src/normalizer.py",
            status="PASS" if not norm_errors else "FAIL",
            detail=(
                "Phân biệt đúng có dấu / không dấu và khôi phục cụm từ tiếng Việt không dấu."
                if not norm_errors
                else f"Phát hiện {len(norm_errors)} lỗi normalizer."
            ),
            evidence=norm_errors,
        )
    )

    # 2. Fact Extractor
    fact_errors: List[str] = []
    multi_ids = extract_all_order_ids("Kiểm tra giúp tôi ORD-1001 và ord-1026 nhé")
    if multi_ids != ["ORD-1001", "ORD-1026"]:
        fact_errors.append(f"extract_all_order_ids trả về {multi_ids}, kỳ vọng ['ORD-1001', 'ORD-1026']")
    facts = extract_facts("Đơn ORD-1001 sđt 0901234567", customer_id="CUST-1001")
    if facts.get("order_id") != "ORD-1001" or facts.get("phone") != "0901234567":
        fact_errors.append(f"extract_facts thiếu order_id/phone: {facts}")

    checks.append(
        TestingCheckRow(
            id="t06-fact-extractor",
            name="Entity & Multi-Order Fact Extractor",
            scope="services/conversation_service/.../fact_extractor.py",
            status="PASS" if not fact_errors else "FAIL",
            detail=(
                "Tách chính xác đa mã đơn (ORD-1001, ORD-1026) và số điện thoại."
                if not fact_errors
                else f"Phát hiện {len(fact_errors)} lỗi trích xuất thực thể."
            ),
            evidence=fact_errors,
        )
    )

    # 3. Order Tools (read-only against mock_orders.json)
    order_errors: List[str] = []
    orders_path = root / "data" / "mock_orders.json"
    if not orders_path.exists():
        checks.append(
            TestingCheckRow(
                id="t06-order-tools",
                name="Order Lookup & Customer Isolation",
                scope="services/conversation_service/src/tools/order_tools.py",
                status="FAIL",
                detail=f"Không tìm thấy {orders_path.name}.",
            )
        )
    else:
        tool = OrderTools(data_path=orders_path)
        all_orders = tool.get_all_orders()
        if not all_orders:
            order_errors.append("OrderTool.get_all_orders() trả danh sách rỗng.")
        else:
            sample = all_orders[0]
            oid = str(sample.get("order_id"))
            cid = str(sample.get("customer_id"))
            found = tool.get_order_by_id(oid, customer_id=cid)
            if not found or found.get("order_id") != oid:
                order_errors.append(f"Không tra cứu được đơn {oid} cho chủ sở hữu {cid}.")
            foreign = tool.get_order_by_id(oid, customer_id="CUST-FOREIGN-9999")
            if foreign is not None:
                order_errors.append(f"Tra cứu chéo đơn {oid} cho khách khác không bị chặn!")
            if tool.get_order_by_id("ORD-NOT-EXIST") is not None:
                order_errors.append("Mã đơn không tồn tại vẫn trả về dữ liệu.")

        checks.append(
            TestingCheckRow(
                id="t06-order-tools",
                name="Order Lookup & Customer Isolation",
                scope=f"OrderTools ({len(all_orders)} orders)",
                status="PASS" if not order_errors else "FAIL",
                detail=(
                    "Tra cứu đúng chủ đơn và trả None khi tra chéo customer_id hoặc sai mã đơn."
                    if not order_errors
                    else f"Phát hiện {len(order_errors)} lỗi OrderTools."
                ),
                evidence=order_errors,
            )
        )

    # 4. Policy Update & Rollback (strictly isolated in TemporaryDirectory)
    rollback_errors: List[str] = []
    try:
        from services.document_service.src.policy_manager import PolicyManager

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            tmp_policies = tmp_dir / "policies.json"
            tmp_logs = tmp_dir / "audit_logs.json"
            original_title = "Chính sách hoàn tiền kiểm thử đơn vị gốc"
            tmp_policies.write_text(
                json.dumps(
                    [
                        {
                            "doc_id": "POL-UNIT-001",
                            "title": original_title,
                            "content": "Nội dung chính sách gốc dùng để kiểm chứng audit log và rollback.",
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
                    {"title": "Tiêu đề đã sửa tạm thời để kiểm tra rollback"},
                    performed_by="UnitTest",
                    reason="Smoke update",
                )
                logs = pm.load_audit_logs()
                if not logs:
                    rollback_errors.append("update_policy không ghi bản ghi audit log.")
                    return
                reverted = await pm.rollback_policy(
                    PolicyRollbackRequest(log_id=logs[-1].log_id, performed_by="UnitTest")
                )
                if updated.title == original_title:
                    rollback_errors.append("update_policy không cập nhật title.")
                if reverted.title != original_title:
                    rollback_errors.append(f"rollback_policy không khôi phục title gốc: {reverted.title!r}")

            asyncio.run(_exercise_rollback())
    except Exception as exc:
        rollback_errors.append(str(exc))

    checks.append(
        TestingCheckRow(
            id="t06-policy-rollback",
            name="Policy Audit & Rollback (Temp Dir Isolated)",
            scope="services/document_service/src/policy_manager.py",
            status="PASS" if not rollback_errors else "FAIL",
            detail=(
                "Cập nhật -> ghi Audit Log -> Rollback khôi phục chính xác bản gốc trong thư mục tạm."
                if not rollback_errors
                else f"Lỗi kiểm thử Policy Rollback: {len(rollback_errors)} vấn đề."
            ),
            evidence=rollback_errors,
        )
    )

    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-06",
        code="T-06",
        title="Backend Unit Testing",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Cụm hàm lõi đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Môi trường ghi thử", "value": "Temp Dir (Isolated)"},
        ],
        checks=checks,
    )
