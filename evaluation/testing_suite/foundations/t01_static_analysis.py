"""T-01: Static Analysis & Linting for product code."""
from __future__ import annotations

import ast
from pathlib import Path
import time
from typing import List, Optional

from contracts.schemas import get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    iter_python_files,
    resolve_root,
)


def run_t01_static_analysis(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Check Python AST syntax, TLS verify=False, +12h manual offset, and hardcoded keys."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    all_py = iter_python_files([root / "services", root / "contracts", root / "evaluation"])
    guard_py = iter_python_files([root / "services", root / "contracts"])

    syntax_errors: List[str] = []
    verify_false_hits: List[str] = []
    hours_12_hits: List[str] = []
    default_keys_hits: List[str] = []

    for py_path in all_py:
        rel = str(py_path.relative_to(root)).replace("\\", "/")
        try:
            source = py_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel)
        except SyntaxError as exc:
            syntax_errors.append(f"{rel}:{exc.lineno} — {exc.msg}")
            continue
        except Exception as exc:
            syntax_errors.append(f"{rel} — {exc}")
            continue

        if py_path not in guard_py:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                        verify_false_hits.append(f"{rel}:{node.lineno}")
                    if kw.arg == "hours" and isinstance(kw.value, ast.Constant) and kw.value.value == 12:
                        hours_12_hits.append(f"{rel}:{node.lineno}")
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "DEFAULT_KEYS" and rel == "contracts/llm_failover.py":
                        default_keys_hits.append(f"{rel}:{node.lineno}")

    checks = [
        TestingCheckRow(
            id="t01-ast",
            name="Python AST Syntax Check",
            scope="services/, contracts/, evaluation/",
            status="PASS" if not syntax_errors else "FAIL",
            detail=(
                f"Đã kiểm tra cú pháp {len(all_py)} tệp Python, 0 lỗi cú pháp."
                if not syntax_errors
                else f"Phát hiện {len(syntax_errors)} tệp lỗi cú pháp Python."
            ),
            evidence=syntax_errors[:10],
        ),
        TestingCheckRow(
            id="t01-tls",
            name="TLS Verification Guard (Cấm verify=False — ADR-004)",
            scope="services/, contracts/",
            status="PASS" if not verify_false_hits else "FAIL",
            detail=(
                f"0 lời gọi HTTP tắt xác thực TLS trên {len(guard_py)} tệp sản phẩm."
                if not verify_false_hits
                else f"Phát hiện {len(verify_false_hits)} vị trí dùng verify=False."
            ),
            evidence=verify_false_hits[:10],
        ),
        TestingCheckRow(
            id="t01-time-offset",
            name="Timezone Offset Guard (Cấm cộng lệch hours=12 — ADR-003)",
            scope="services/, contracts/",
            status="PASS" if not hours_12_hits else "FAIL",
            detail=(
                "0 vị trí cộng lệch thủ công hours=12."
                if not hours_12_hits
                else f"Phát hiện {len(hours_12_hits)} vị trí dùng hours=12."
            ),
            evidence=hours_12_hits[:10],
        ),
        TestingCheckRow(
            id="t01-secrets",
            name="Hardcoded Keys Guard (Cấm DEFAULT_KEYS)",
            scope="contracts/llm_failover.py",
            status="PASS" if not default_keys_hits else "FAIL",
            detail=(
                "Không tồn tại danh sách API key mặc định trong mã nguồn."
                if not default_keys_hits
                else "Phát hiện biến DEFAULT_KEYS trong contracts/llm_failover.py."
            ),
            evidence=default_keys_hits[:5],
        ),
    ]

    status = aggregate_item_status(checks)
    passed_count = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-01",
        code="T-01",
        title="Static Analysis & Linting",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Tệp Python đã quét", "value": str(len(all_py))},
            {"label": "Luật tĩnh đạt", "value": f"{passed_count}/{len(checks)}"},
            {"label": "Vi phạm bảo mật/giờ", "value": str(len(verify_false_hits) + len(hours_12_hits) + len(default_keys_hits))},
        ],
        checks=checks,
    )
