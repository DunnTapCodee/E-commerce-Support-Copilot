"""Unified lazy dispatcher for Clean-Slate Service & Flow Testing Suites (plus legacy aliases)."""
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
    TestingSuiteOverviewResult,
    TreeRunResponse,
)
from evaluation.testing_suite.tree_suites import run_tree_target
from evaluation.testing_suite.flow_suites import (
    FLOW_ITEM_SPECS,
    GROUP_ID as FLOWS_GROUP_ID,
    GROUP_TITLE as FLOWS_GROUP_TITLE,
)
from evaluation.testing_suite.guardrails import (
    GROUP_ID as GUARDRAILS_GROUP_ID,
    ITEMS as GUARDRAILS_ITEMS,
    TITLE as GUARDRAILS_TITLE,
    run_guardrails_item,
)
from evaluation.testing_suite.service_suites import (
    GROUP_ID as SERVICES_GROUP_ID,
    GROUP_TITLE as SERVICES_GROUP_TITLE,
    SERVICE_ITEM_SPECS,
)

ItemRunner = Callable[[Optional[Path]], TestingItemResult]

_LEGACY_ITEM_SPECS: Dict[str, Tuple[str, str, Dict[str, Any]]] = {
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

_PRIMARY_GROUPS: Dict[str, Tuple[str, List[str]]] = {
    SERVICES_GROUP_ID: (SERVICES_GROUP_TITLE, list(SERVICE_ITEM_SPECS.keys())),
    FLOWS_GROUP_ID: (FLOWS_GROUP_TITLE, list(FLOW_ITEM_SPECS.keys())),
}

_LEGACY_GROUPS: Dict[str, Tuple[str, List[str]]] = {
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


def _aggregate_statuses(statuses: set[TestingItemStatus]) -> TestingItemStatus:
    if "ERROR" in statuses:
        return "ERROR"
    if "FAIL" in statuses:
        return "FAIL"
    if "WARN" in statuses or "PENDING" in statuses:
        return "WARN"
    return "PASS"


def run_testing_item(item_id: str, root_dir: Optional[Path] = None) -> TestingItemResult:
    """Execute a single clean-slate service/flow item or legacy Testing checklist item by id."""
    if item_id in SERVICE_ITEM_SPECS:
        return SERVICE_ITEM_SPECS[item_id][1](root_dir)
    if item_id in FLOW_ITEM_SPECS:
        return FLOW_ITEM_SPECS[item_id][1](root_dir)
    if item_id in GUARDRAILS_ITEMS:
        return run_guardrails_item(item_id, root_dir=root_dir)
    spec = _LEGACY_ITEM_SPECS.get(item_id)
    if spec is None:
        raise KeyError(f"Testing item '{item_id}' chưa được triển khai.")
    module_path, fn_name, extra_kwargs = spec
    mod = importlib.import_module(module_path)
    fn = getattr(mod, fn_name)
    return fn(root_dir=root_dir, **extra_kwargs)


def run_testing_group(group_id: str, root_dir: Optional[Path] = None) -> TestingGroupResult:
    """Execute all Testing items inside a clean-slate navigation group or legacy group alias."""
    t0 = time.perf_counter()
    group_def = _PRIMARY_GROUPS.get(group_id) or _LEGACY_GROUPS.get(group_id)
    if group_def is None:
        raise KeyError(f"Testing group '{group_id}' chưa được triển khai.")
    title, item_ids = group_def
    results = [run_testing_item(iid, root_dir=root_dir) for iid in item_ids]

    overall = _aggregate_statuses({r.status for r in results})
    return TestingGroupResult(
        group_id=group_id,
        title=title,
        status=overall,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        items=results,
    )


def run_all_offline_testing(root_dir: Optional[Path] = None) -> TestingSuiteOverviewResult:
    """Execute both clean-slate offline groups (g-services + g-flows) and aggregate real metrics."""
    t0 = time.perf_counter()
    groups = [
        run_testing_group(SERVICES_GROUP_ID, root_dir=root_dir),
        run_testing_group(FLOWS_GROUP_ID, root_dir=root_dir),
    ]
    all_items = [item for grp in groups for item in grp.items]
    all_checks = [chk for item in all_items for chk in item.checks]
    total_specimens = sum(len(chk.specimens) for chk in all_checks)
    overall = _aggregate_statuses({grp.status for grp in groups})

    return TestingSuiteOverviewResult(
        status=overall,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        total_items=len(all_items),
        passed_items=sum(1 for item in all_items if item.status == "PASS"),
        total_checks=len(all_checks),
        passed_checks=sum(1 for chk in all_checks if chk.status == "PASS"),
        total_specimens=total_specimens,
        groups=groups,
    )
