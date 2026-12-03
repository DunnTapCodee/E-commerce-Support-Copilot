"""T-1.1: Code Syntax, Security/Timezone Static Rules & API Contract Safety."""
from __future__ import annotations

import ast
from pathlib import Path
import re
import time
from typing import Dict, List, Optional, Set, Tuple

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
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult, TestingSpecimen
from evaluation.testing_suite.foundations.common import (
    SECRET_LITERAL_RE,
    aggregate_item_status,
    iter_python_files,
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


def run_t1_1_code_and_contracts(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Verify Python AST syntax, static security/timezone rules, and API DTO contracts."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    all_py = iter_python_files([root / "services", root / "contracts", root / "evaluation"])
    guard_py = iter_python_files([root / "services", root / "contracts"])
    guard_set = set(guard_py)

    syntax_errors: List[str] = []
    verify_false_hits: List[str] = []
    hours_12_hits: List[str] = []
    secret_hits: List[str] = []
    audited_meta: List[Tuple[str, int, bool]] = []

    for py_path in all_py:
        rel = str(py_path.relative_to(root)).replace("\\", "/")
        try:
            source = py_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel)
            audited_meta.append((rel, len(source.splitlines()), py_path in guard_set))
        except SyntaxError as exc:
            syntax_errors.append(f"{rel}:{exc.lineno} — {exc.msg}")
            continue
        except Exception as exc:
            syntax_errors.append(f"{rel} — {exc}")
            continue

        if py_path not in guard_set:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                        verify_false_hits.append(f"{rel}:{node.lineno}")
                    if kw.arg == "hours" and isinstance(kw.value, ast.Constant) and kw.value.value == 12:
                        hours_12_hits.append(f"{rel}:{node.lineno}")
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "DEFAULT_KEYS" and rel == "contracts/llm_failover.py":
                        secret_hits.append(f"{rel}:{node.lineno} (DEFAULT_KEYS)")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                m = SECRET_LITERAL_RE.search(node.value)
                if m:
                    masked = m.group(0)[:6] + "***"
                    secret_hits.append(f"{rel}:{node.lineno} (khóa cứng {masked})")

    priority_files = [
        "services/gateway/src/main.py",
        "contracts/llm_failover.py",
        "contracts/schemas.py",
        "contracts/safety.py",
        "services/intent_service/src/predictor.py",
        "services/conversation_service/src/main.py",
    ]
    meta_map = {rel: (lines, is_guard) for rel, lines, is_guard in audited_meta}
    ordered_rels = [r for r in priority_files if r in meta_map] + [
        rel for rel, _, _ in audited_meta if rel not in priority_files
    ]

    syntax_specimens = [
        TestingSpecimen(
            id=f"ast-err-{i}",
            label="Lỗi cú pháp",
            input_data=err.split(" — ")[0],
            expected="Cú pháp Python hợp lệ",
            observed=err,
            status="FAIL",
        )
        for i, err in enumerate(syntax_errors[:10])
    ] + [
        TestingSpecimen(
            id=f"ast-ok-{i}",
            label="Python AST",
            input_data=f"{rel} ({meta_map[rel][0]} dòng)",
            expected="Không lỗi cú pháp Python",
            observed="Hợp lệ",
            status="PASS",
        )
        for i, rel in enumerate(ordered_rels[:8])
    ]

    sec_fail_specs: List[TestingSpecimen] = []
    for i, hit in enumerate(verify_false_hits[:8]):
        sec_fail_specs.append(
            TestingSpecimen(
                id=f"sec-tls-{i}",
                label="TLS verify=False",
                input_data=hit,
                expected="Bật xác thực chứng chỉ TLS mặc định (ADR-004)",
                observed=f"Phát hiện verify=False tại {hit}",
                status="FAIL",
            )
        )
    for i, hit in enumerate(hours_12_hits[:8]):
        sec_fail_specs.append(
            TestingSpecimen(
                id=f"sec-tz-{i}",
                label="Cộng lệch +12h",
                input_data=hit,
                expected="Dùng giờ chuẩn VN +07:00, không cộng hours=12 (ADR-003)",
                observed=f"Phát hiện hours=12 tại {hit}",
                status="FAIL",
            )
        )
    for i, hit in enumerate(secret_hits[:8]):
        sec_fail_specs.append(
            TestingSpecimen(
                id=f"sec-key-{i}",
                label="Khóa API cứng",
                input_data=hit,
                expected="Không lưu API key cứng trong mã nguồn",
                observed=hit,
                status="FAIL",
            )
        )

    sec_ok_specs = [
        TestingSpecimen(
            id="sec-ok-tls",
            label="Bảo mật HTTPS/TLS",
            input_data=f"Quét {len(guard_py)} tệp sản phẩm (services/, contracts/)",
            expected="0 lệnh tắt xác thực TLS (verify=False)",
            observed=f"{len(verify_false_hits)} vi phạm",
            status="PASS" if not verify_false_hits else "FAIL",
        ),
        TestingSpecimen(
            id="sec-ok-tz",
            label="Quy chuẩn giờ VN",
            input_data=f"Quét {len(guard_py)} tệp sản phẩm (services/, contracts/)",
            expected="0 lệnh cộng lệch thủ công hours=12",
            observed=f"{len(hours_12_hits)} vi phạm",
            status="PASS" if not hours_12_hits else "FAIL",
        ),
        TestingSpecimen(
            id="sec-ok-secret",
            label="Chống lộ khóa API",
            input_data=f"Quét mẫu sk-..., AIza..., ghp_..., DEFAULT_KEYS trên {len(guard_py)} tệp",
            expected="0 khóa bí mật viết cứng trong code",
            observed=f"{len(secret_hits)} vi phạm",
            status="PASS" if not secret_hits else "FAIL",
        ),
    ]

    all_sec_hits = verify_false_hits + hours_12_hits + secret_hits
    checks: List[TestingCheckRow] = [
        TestingCheckRow(
            id="t11-syntax",
            name="Cú pháp Mã nguồn Python (AST)",
            scope=f"{len(all_py)} tệp Python",
            status="PASS" if not syntax_errors else "FAIL",
            detail=(
                f"Đã kiểm tra toàn bộ {len(all_py)} tệp Python trong services/, contracts/, evaluation/ — 0 lỗi cú pháp."
                if not syntax_errors
                else f"Phát hiện {len(syntax_errors)} tệp lỗi cú pháp Python."
            ),
            evidence=syntax_errors[:10],
            dataset_source=f"services/, contracts/, evaluation/ ({len(all_py)} tệp .py)",
            specimens=syntax_specimens,
        ),
        TestingCheckRow(
            id="t11-security-rules",
            name="Quy tắc Bảo mật & Múi giờ (TLS, Chống lộ Key, Giờ VN)",
            scope=f"{len(guard_py)} tệp sản phẩm",
            status="PASS" if not all_sec_hits else "FAIL",
            detail=(
                f"0 vi phạm: không tắt verify=False, không cộng +12h, không để lộ khóa API cứng trong {len(guard_py)} tệp."
                if not all_sec_hits
                else f"Phát hiện {len(all_sec_hits)} vi phạm bảo mật / múi giờ trong mã nguồn."
            ),
            evidence=all_sec_hits[:15],
            dataset_source=f"services/ & contracts/ ({len(guard_py)} tệp sản phẩm)",
            specimens=sec_fail_specs + sec_ok_specs,
        ),
    ]

    # 3. API Contracts (Pydantic DTO + optional FE parity when frontend/ is present locally)
    dto_errors: List[str] = []
    contract_specimens: List[TestingSpecimen] = []

    try:
        req = QueryRequest(query="Kiểm tra đơn ORD-1001", customer_id="CUST-1001")
        intent = IntentPredictionResponse(intent="track_order", confidence=0.92, is_in_scope=True)
        guard = GuardrailResult(allow_llm=True, action_type="ALLOW", reason="OK")
        gw = GatewayResponse(
            interaction_id="int-test",
            intent=intent,
            guardrail=guard,
            draft_text="Đơn ORD-1001 đang giao.",
            generation_mode="RAG_GROUNDED",
        )
        act = OrderActionProposal(
            action_id="act-1",
            order_id="ORD-1001",
            customer_id="CUST-1001",
            action_type="cancel_order",
        )
        contract_specimens.extend(
            [
                TestingSpecimen(
                    id="dto-req",
                    label="QueryRequest",
                    input_data=f"query='{req.query}', customer_id='{req.customer_id}'",
                    expected="Khởi tạo hợp lệ",
                    observed="Hợp lệ",
                    status="PASS",
                ),
                TestingSpecimen(
                    id="dto-gw",
                    label="GatewayResponse",
                    input_data=f"intent={intent.intent} ({intent.confidence}), action={gw.guardrail.action_type}",
                    expected="Khởi tạo hợp lệ",
                    observed=f"Hợp lệ (mode={gw.generation_mode})",
                    status="PASS",
                ),
                TestingSpecimen(
                    id="dto-act",
                    label="OrderActionProposal",
                    input_data=f"order_id={act.order_id}, action={act.action_type}",
                    expected="Khởi tạo hợp lệ",
                    observed=f"Hợp lệ (status={act.status})",
                    status="PASS",
                ),
            ]
        )
        try:
            IntentPredictionResponse(intent="track_order", confidence=1.25, is_in_scope=True)
            msg = "IntentPredictionResponse không chặn confidence=1.25 (> 1.0)."
            dto_errors.append(msg)
            contract_specimens.append(
                TestingSpecimen(
                    id="dto-bnd",
                    label="Chặn giá trị sai",
                    input_data="IntentPredictionResponse(intent='track_order', confidence=1.25)",
                    expected="Bắt buộc từ chối (ValidationError)",
                    observed=msg,
                    status="FAIL",
                )
            )
        except ValidationError:
            contract_specimens.append(
                TestingSpecimen(
                    id="dto-bnd",
                    label="Chặn giá trị sai",
                    input_data="IntentPredictionResponse(intent='track_order', confidence=1.25)",
                    expected="Từ chối confidence > 1.0 bằng ValidationError",
                    observed="Đã chặn đúng thiết kế",
                    status="PASS",
                )
            )
    except Exception as exc:
        dto_errors.append(str(exc))

    ts_types_path = root / "frontend" / "src" / "types" / "index.ts"
    parity_checked = 0
    if ts_types_path.exists():
        ts_text = ts_types_path.read_text(encoding="utf-8")
        mapping = [
            ("RetrievedDocument", RetrievedDocument),
            ("IntentPredictionResponse", IntentPredictionResponse),
            ("GuardrailResult", GuardrailResult),
            ("GatewayResponse", GatewayResponse),
            ("PolicyAuditLogEntry", PolicyAuditLogEntry),
        ]
        for ts_name, model_cls in mapping:
            parity_checked += 1
            ts_fields = _extract_ts_interface_fields(ts_text, ts_name)
            if ts_fields is None:
                msg = f"Thiếu interface '{ts_name}' trong frontend/src/types/index.ts"
                dto_errors.append(msg)
                contract_specimens.append(
                    TestingSpecimen(
                        id=f"parity-{ts_name}",
                        label=f"BE ↔ FE: {ts_name}",
                        input_data=ts_name,
                        expected="Có mặt ở cả Backend & Frontend",
                        observed=msg,
                        status="FAIL",
                    )
                )
                continue
            pydantic_fields: Set[str] = set(model_cls.model_fields.keys())
            required_ts = {name for name, req_flag in ts_fields.items() if req_flag}
            missing = sorted(required_ts - pydantic_fields)
            if missing:
                msg = f"{ts_name} thiếu trường trên Backend: {', '.join(missing)}"
                dto_errors.append(msg)
                contract_specimens.append(
                    TestingSpecimen(
                        id=f"parity-{ts_name}",
                        label=f"BE ↔ FE: {ts_name}",
                        input_data=f"{len(required_ts)} trường bắt buộc ở FE",
                        expected="100% có mặt trên Backend Pydantic",
                        observed=msg,
                        status="FAIL",
                    )
                )
            else:
                contract_specimens.append(
                    TestingSpecimen(
                        id=f"parity-{ts_name}",
                        label=f"BE ↔ FE: {ts_name}",
                        input_data=f"{len(required_ts)} trường bắt buộc ở FE",
                        expected="Khớp 100% với Backend Pydantic",
                        observed=f"Khớp {len(required_ts)}/{len(required_ts)} trường",
                        status="PASS",
                    )
                )

    detail_suffix = (
        f" và khớp 100% {parity_checked} kiểu dữ liệu BE ↔ FE."
        if parity_checked > 0
        else " (chạy trong container Backend nên bỏ qua đọc file Frontend — Frontend được CI Offline kiểm tra riêng)."
    )
    checks.append(
        TestingCheckRow(
            id="t11-api-contracts",
            name="Khuôn Dữ liệu API (Pydantic DTO & Hợp đồng trường)",
            scope="contracts/schemas.py" + (" ↔ frontend types" if parity_checked else ""),
            status="PASS" if not dto_errors else "FAIL",
            detail=(
                f"Các khuôn dữ liệu API hợp lệ, chặn đúng giá trị sai biên (confidence=1.25){detail_suffix}"
                if not dto_errors
                else f"Phát hiện {len(dto_errors)} lỗi hợp đồng dữ liệu API."
            ),
            evidence=dto_errors,
            dataset_source="contracts/schemas.py" + (f" + frontend/src/types/index.ts ({parity_checked} DTO)" if parity_checked else ""),
            specimens=contract_specimens,
        )
    )

    status = aggregate_item_status(checks)
    passed_checks = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-1.1",
        code="T-1.1",
        title="Mã nguồn & Hợp đồng API",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Tệp Python đã quét", "value": str(len(all_py))},
            {"label": "Hạng mục đạt", "value": f"{passed_checks}/{len(checks)}"},
            {"label": "Vi phạm bảo mật", "value": str(len(all_sec_hits))},
        ],
        checks=checks,
    )
