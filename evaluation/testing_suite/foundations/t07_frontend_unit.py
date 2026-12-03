"""T-07: Frontend Unit Testing runner wrapping Node test suites."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import time
from typing import List, Optional

from contracts.schemas import get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    resolve_root,
)


def run_t07_frontend_unit(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Execute frontend Node unit tests (`chat-helpers.test.mjs`, `qa-catalog.test.mjs`)."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    frontend_dir = root / "frontend"
    test_dir = frontend_dir / "src" / "lib" / "__tests__"
    test_files = [
        "src/lib/__tests__/chat-helpers.test.mjs",
        "src/lib/__tests__/qa-catalog.test.mjs",
    ]
    existing_files = [rel for rel in test_files if (frontend_dir / rel).exists()]

    if not test_dir.exists() or not existing_files:
        checks = [
            TestingCheckRow(
                id="t07-env",
                name="Frontend Node Unit Suites",
                scope="frontend/src/lib/__tests__/",
                status="WARN",
                detail="Không tìm thấy thư mục test Frontend (thường xảy ra nếu Gateway đang chạy trong Docker container chỉ copy backend).",
            )
        ]
        return TestingItemResult(
            item_id="t-07",
            code="T-07",
            title="Frontend Unit Testing",
            group_id="t-foundations",
            status="WARN",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            executed_at=get_system_now(),
            summary_metrics=[
                {"label": "Tệp test tìm thấy", "value": "0"},
                {"label": "Trạng thái môi trường", "value": "Thiếu frontend/"},
            ],
            checks=checks,
        )

    checks: List[TestingCheckRow] = []
    total_passed = 0
    total_failed = 0

    try:
        proc = subprocess.run(
            ["node", "--test", *existing_files],
            cwd=str(frontend_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        combined = proc.stdout + "\n" + proc.stderr
        passed_names: List[str] = []
        failed_names: List[str] = []
        for raw_line in combined.splitlines():
            line = raw_line.strip()
            if line.startswith(("✔ ", "ok ")) and not line.startswith("ok - "):
                passed_names.append(re.sub(r"^✔\s+", "", line))
            elif line.startswith(("✖ ", "not ok ")):
                failed_names.append(re.sub(r"^✖\s+", "", line))

        # Parse Node test summary counters if present (e.g. "ℹ pass 8")
        m_pass = re.search(r"pass\s+(\d+)", combined)
        m_fail = re.search(r"fail\s+(\d+)", combined)
        total_passed = int(m_pass.group(1)) if m_pass else len(passed_names)
        total_failed = int(m_fail.group(1)) if m_fail else len(failed_names)

        if proc.returncode == 0 and total_failed == 0:
            checks.append(
                TestingCheckRow(
                    id="t07-node-suite",
                    name="Frontend Helper & QA Catalog Suites",
                    scope=", ".join(Path(f).name for f in existing_files),
                    status="PASS",
                    detail=f"{total_passed}/{total_passed} unit tests Frontend đạt (exit code 0).",
                    evidence=passed_names,
                )
            )
        else:
            checks.append(
                TestingCheckRow(
                    id="t07-node-suite",
                    name="Frontend Helper & QA Catalog Suites",
                    scope=", ".join(Path(f).name for f in existing_files),
                    status="FAIL",
                    detail=f"Có {total_failed} ca lỗi trên tổng {total_passed + total_failed} test Frontend.",
                    evidence=(failed_names or [ln for ln in combined.splitlines() if ln.strip()])[:15],
                )
            )
    except FileNotFoundError:
        checks.append(
            TestingCheckRow(
                id="t07-node-suite",
                name="Frontend Helper & QA Catalog Suites",
                scope="node --test",
                status="WARN",
                detail="Máy chủ hiện tại không có runtime `node` để thực thi unit test Frontend.",
            )
        )
    except Exception as exc:
        checks.append(
            TestingCheckRow(
                id="t07-node-suite",
                name="Frontend Helper & QA Catalog Suites",
                scope="node --test",
                status="FAIL",
                detail=f"Lỗi khi chạy unit test Frontend: {exc}",
            )
        )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-07",
        code="T-07",
        title="Frontend Unit Testing",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Test cases đạt", "value": str(total_passed)},
            {"label": "Test cases lỗi", "value": str(total_failed)},
            {"label": "Tệp test", "value": str(len(existing_files))},
        ],
        checks=checks,
    )
