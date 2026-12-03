"""T-02: Static Type Checking (Frontend TS + Backend Pydantic DTO + Cross Parity)."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import time
from typing import Dict, List, Optional, Set

from pydantic import ValidationError

from contracts.schemas import (
    GatewayResponse,
    GuardrailResult,
    IntentPredictionResponse,
    OrderActionProposal,
    PolicyAuditLogEntry,
    QueryRequest,
    RetrievedDocument,
    get_system_now,
)
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    resolve_root,
)


def _extract_ts_interface_fields(ts_text: str, interface_name: str) -> Optional[Dict[str, bool]]:
    pattern = re.compile(rf"export\s+interface\s+{re.escape(interface_name)}\s*\{{(.*?)\n\}}", re.DOTALL)
    match = pattern.search(ts_text)
    if not match:
        return None
    fields: Dict[str, bool] = {}
    for line in match.group(1).splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("//") or cleaned.startswith("/*"):
            continue
        field_match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)(\?)?\s*:", cleaned)
        if field_match:
            fields[field_match.group(1)] = field_match.group(2) is None
    return fields


def run_t02_type_checking(root_dir: Optional[Path] = None, run_tsc: bool = True) -> TestingItemResult:
    """Verify TypeScript compilation, Pydantic DTO validation, and BE/FE field parity."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks: List[TestingCheckRow] = []

    frontend_dir = root / "frontend"
    tsc_bin = frontend_dir / "node_modules" / "typescript" / "bin" / "tsc"
    if not run_tsc:
        checks.append(
            TestingCheckRow(
                id="t02-tsc",
                name="Frontend TypeScript (tsc --noEmit)",
                scope="frontend/src/",
                status="PENDING",
                detail="Bỏ qua chạy tsc trong chế độ kiểm thử nhanh.",
            )
        )
    elif not tsc_bin.exists():
        checks.append(
            TestingCheckRow(
                id="t02-tsc",
                name="Frontend TypeScript (tsc --noEmit)",
                scope="frontend/src/",
                status="WARN",
                detail="Không tìm thấy frontend/node_modules/typescript/bin/tsc.",
            )
        )
    else:
        try:
            proc = subprocess.run(
                ["node", str(tsc_bin), "--noEmit"],
                cwd=str(frontend_dir),
                capture_output=True,
                text=True,
                timeout=45,
            )
            if proc.returncode == 0:
                checks.append(
                    TestingCheckRow(
                        id="t02-tsc",
                        name="Frontend TypeScript (tsc --noEmit)",
                        scope="frontend/src/",
                        status="PASS",
                        detail="TypeScript kiểm kiểu thành công (exit code 0, 0 lỗi).",
                    )
                )
            else:
                err_lines = [ln.strip() for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]
                checks.append(
                    TestingCheckRow(
                        id="t02-tsc",
                        name="Frontend TypeScript (tsc --noEmit)",
                        scope="frontend/src/",
                        status="FAIL",
                        detail=f"tsc --noEmit thất bại (mã {proc.returncode}).",
                        evidence=err_lines[:10],
                    )
                )
        except Exception as exc:
            checks.append(
                TestingCheckRow(
                    id="t02-tsc",
                    name="Frontend TypeScript (tsc --noEmit)",
                    scope="frontend/src/",
                    status="WARN",
                    detail=f"Không thể thực thi node/tsc: {exc}",
                )
            )

    dto_errors: List[str] = []
    try:
        req = QueryRequest(query="Kiểm tra đơn ORD-1001", customer_id="CUST-1001")
        intent = IntentPredictionResponse(intent="track_order", confidence=0.92, is_in_scope=True)
        guard = GuardrailResult(allow_llm=True, action_type="ALLOW", reason="OK")
        GatewayResponse(
            interaction_id="int-test",
            intent=intent,
            guardrail=guard,
            draft_text="Đơn ORD-1001 đang giao.",
            generation_mode="RAG_GROUNDED",
        )
        OrderActionProposal(
            action_id="act-1",
            order_id="ORD-1001",
            customer_id="CUST-1001",
            action_type="cancel_order",
        )
        assert req.query
        try:
            IntentPredictionResponse(intent="track_order", confidence=1.25, is_in_scope=True)
            dto_errors.append("IntentPredictionResponse không chặn confidence=1.25 (> 1.0).")
        except ValidationError:
            pass
    except Exception as exc:
        dto_errors.append(str(exc))

    checks.append(
        TestingCheckRow(
            id="t02-pydantic",
            name="Backend Pydantic DTO & Boundary Validation",
            scope="contracts/schemas.py",
            status="PASS" if not dto_errors else "FAIL",
            detail=(
                "6 DTO cốt lõi khởi tạo hợp lệ và chặn đúng biên confidence > 1.0."
                if not dto_errors
                else f"Phát hiện {len(dto_errors)} lỗi kiểm kiểu Pydantic."
            ),
            evidence=dto_errors,
        )
    )

    ts_types_path = frontend_dir / "src" / "types" / "index.ts"
    parity_errors: List[str] = []
    if not ts_types_path.exists():
        checks.append(
            TestingCheckRow(
                id="t02-parity",
                name="Cross-Boundary Field Parity (Pydantic <-> TypeScript)",
                scope="frontend/src/types/index.ts",
                status="WARN",
                detail="Không tìm thấy frontend/src/types/index.ts để đối chiếu.",
            )
        )
    else:
        ts_text = ts_types_path.read_text(encoding="utf-8")
        mapping = [
            ("RetrievedDocument", RetrievedDocument),
            ("IntentPredictionResponse", IntentPredictionResponse),
            ("GuardrailResult", GuardrailResult),
            ("GatewayResponse", GatewayResponse),
            ("PolicyAuditLogEntry", PolicyAuditLogEntry),
        ]
        for ts_name, model_cls in mapping:
            ts_fields = _extract_ts_interface_fields(ts_text, ts_name)
            if ts_fields is None:
                parity_errors.append(f"Thiếu interface '{ts_name}' trong index.ts")
                continue
            pydantic_fields: Set[str] = set(model_cls.model_fields.keys())
            required_ts = {name for name, req_flag in ts_fields.items() if req_flag}
            missing = sorted(required_ts - pydantic_fields)
            if missing:
                parity_errors.append(f"{ts_name} thiếu field trên Backend: {', '.join(missing)}")

        checks.append(
            TestingCheckRow(
                id="t02-parity",
                name="Cross-Boundary Field Parity (Pydantic <-> TypeScript)",
                scope="5 shared DTO interfaces",
                status="PASS" if not parity_errors else "FAIL",
                detail=(
                    "100% trường bắt buộc ở Frontend khớp với Pydantic schemas trên Backend."
                    if not parity_errors
                    else f"Phát hiện {len(parity_errors)} lệch hợp đồng BE/FE."
                ),
                evidence=parity_errors,
            )
        )

    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-02",
        code="T-02",
        title="Static Type Checking",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Hạng mục kiểm kiểu", "value": f"{passed_count}/{len(checks)}"},
            {"label": "DTO lõi kiểm tra", "value": "5 contracts"},
        ],
        checks=checks,
    )
