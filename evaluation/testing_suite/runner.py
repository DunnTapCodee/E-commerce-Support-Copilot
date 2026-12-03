"""Unified lazy dispatcher for Testing Suite items and navigation groups."""
from __future__ import annotations

import importlib
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from contracts.schemas import get_system_now
from evaluation.testing_suite.contracts import (
    TestingGroupResult,
    TestingItemResult,
    TestingItemStatus,
)
from evaluation.testing_suite.guardrails import GROUP_ID as GUARDRAILS_GROUP_ID, ITEMS as GUARDRAILS_ITEMS, TITLE as GUARDRAILS_TITLE, run_guardrails_item

ItemRunner = Callable[[Optional[Path]], TestingItemResult]

_ITEM_SPECS: Dict[str, Tuple[str, str, Dict[str, Any]]] = {
    "t-01": ("evaluation.testing_suite.foundations.t01_static_analysis", "run_t01_static_analysis", {}),
    "t-02": ("evaluation.testing_suite.foundations.t02_type_checking", "run_t02_type_checking", {"run_tsc": True}),
    "t-03": ("evaluation.testing_suite.foundations.t03_data_schema", "run_t03_data_schema", {}),
    "t-04": ("evaluation.testing_suite.foundations.t04_temporal_timezone", "run_t04_temporal_timezone", {}),
    "t-05": ("evaluation.testing_suite.foundations.t05_data_leakage", "run_t05_data_leakage", {}),
    "t-06": ("evaluation.testing_suite.foundations.t06_backend_unit", "run_t06_backend_unit", {}),
    "t-07": ("evaluation.testing_suite.foundations.t07_frontend_unit", "run_t07_frontend_unit", {}),
    "t-08": ("evaluation.testing_suite.foundations.t08_artifact_loading", "run_t08_artifact_loading", {}),
    "t-09": ("evaluation.testing_suite.foundations.t09_pipeline_smoke", "run_t09_pipeline_smoke", {}),
}

_GROUPS: Dict[str, Tuple[str, List[str]]] = {
    GUARDRAILS_GROUP_ID: (GUARDRAILS_TITLE, list(GUARDRAILS_ITEMS)),
    "t-foundations": (
        "1. Nền tảng Code, Dữ liệu & Pipeline (T-01..T-09)",
        ["t-01", "t-02", "t-03", "t-04", "t-05", "t-06", "t-07", "t-08", "t-09"],
    ),
}


def run_testing_item(item_id: str, root_dir: Optional[Path] = None) -> TestingItemResult:
    """Lazily import and execute a single Testing checklist item by id (e.g., 't-01'..'t-09')."""
    if item_id in GUARDRAILS_ITEMS:
        return run_guardrails_item(item_id, root_dir=root_dir)
    spec = _ITEM_SPECS.get(item_id)
    if spec is None:
        raise KeyError(f"Testing item '{item_id}' chưa được triển khai.")
    module_path, fn_name, extra_kwargs = spec
    mod = importlib.import_module(module_path)
    fn = getattr(mod, fn_name)
    return fn(root_dir=root_dir, **extra_kwargs)


def run_testing_group(group_id: str, root_dir: Optional[Path] = None) -> TestingGroupResult:
    """Execute all implemented Testing items inside a navigation group."""
    t0 = time.perf_counter()
    if group_id not in _GROUPS:
        raise KeyError(f"Testing group '{group_id}' chưa được triển khai.")
    title, item_ids = _GROUPS[group_id]
    results = [run_testing_item(iid, root_dir=root_dir) for iid in item_ids]

    statuses = {r.status for r in results}
    overall: TestingItemStatus
    if "ERROR" in statuses:
        overall = "ERROR"
    elif "FAIL" in statuses:
        overall = "FAIL"
    elif "WARN" in statuses or "PENDING" in statuses:
        overall = "WARN"
    else:
        overall = "PASS"

    return TestingGroupResult(
        group_id=group_id,
        title=title,
        status=overall,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        items=results,
    )
