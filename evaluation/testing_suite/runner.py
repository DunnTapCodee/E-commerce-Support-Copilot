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
from evaluation.testing_suite.guardrails import (
    GROUP_ID as GUARDRAILS_GROUP_ID,
    ITEMS as GUARDRAILS_ITEMS,
    TITLE as GUARDRAILS_TITLE,
    run_guardrails_item,
)

ItemRunner = Callable[[Optional[Path]], TestingItemResult]

_ITEM_SPECS: Dict[str, Tuple[str, str, Dict[str, Any]]] = {
    "t-1.1": ("evaluation.testing_suite.foundations.t1_1_code_and_contracts", "run_t1_1_code_and_contracts", {}),
    "t-1.2": ("evaluation.testing_suite.foundations.t1_2_data_and_temporal", "run_t1_2_data_and_temporal", {}),
    "t-1.3": ("evaluation.testing_suite.foundations.t1_3_core_and_pipelines", "run_t1_3_core_and_pipelines", {}),
    "t-2.1": ("evaluation.testing_suite.behavioral.t2_1_basic_and_entities", "run_t2_1_basic_and_entities", {}),
    "t-2.2": ("evaluation.testing_suite.behavioral.t2_2_perturbations_and_reversals", "run_t2_2_perturbations_and_reversals", {}),
    "t-2.3": ("evaluation.testing_suite.behavioral.t2_3_multiturn_memory", "run_t2_3_multiturn_memory", {}),
    "t-3.1": ("evaluation.testing_suite.system_resilience.t3_1_stream_and_contracts", "run_t3_1_stream_and_contracts", {}),
    "t-3.2": ("evaluation.testing_suite.system_resilience.t3_2_fault_and_fallback", "run_t3_2_fault_and_fallback", {}),
    "t-3.3": ("evaluation.testing_suite.system_resilience.t3_3_concurrency_and_e2e", "run_t3_3_concurrency_and_e2e", {}),
}

_GROUPS: Dict[str, Tuple[str, List[str]]] = {
    "t-foundations": (
        "1. Mã nguồn, Dữ liệu & Đường ống (T-1.1..T-1.3)",
        ["t-1.1", "t-1.2", "t-1.3"],
    ),
    "t-behavioral": (
        "2. Hiểu Ý định & Hội thoại Nhiều lượt (T-2.1..T-2.3)",
        ["t-2.1", "t-2.2", "t-2.3"],
    ),
    "t-contracts": (
        "3. Giao tiếp Hệ thống, Dự phòng & Chịu tải (T-3.1..T-3.3)",
        ["t-3.1", "t-3.2", "t-3.3"],
    ),
    GUARDRAILS_GROUP_ID: (GUARDRAILS_TITLE, list(GUARDRAILS_ITEMS)),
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
