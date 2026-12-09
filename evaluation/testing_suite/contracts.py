"""Typed response contracts shared between Testing Suite runners and Gateway API."""
from __future__ import annotations

from typing import Any, Dict, List, Literal
from pydantic import BaseModel, Field

TestingCheckStatus = Literal["PASS", "FAIL", "WARN", "PENDING"]
TestingItemStatus = Literal["PASS", "FAIL", "WARN", "PENDING", "ERROR"]


class TestingSpecimen(BaseModel):
    """Concrete input/expected/observed sample attached to a check as verifiable evidence."""

    id: str
    label: str = ""
    input_data: str
    expected: str
    observed: str
    status: TestingCheckStatus = "PASS"


class TestingCheckRow(BaseModel):
    """Single deterministic verification check inside a Testing item."""

    id: str
    name: str
    scope: str
    status: TestingCheckStatus
    detail: str
    why_it_matters: str = ""
    mlip_reference: str = ""
    evidence: List[str] = Field(default_factory=list)
    dataset_source: str = ""
    specimens: List[TestingSpecimen] = Field(default_factory=list)


class TestingItemResult(BaseModel):
    """Execution result for a single Testing checklist item."""

    item_id: str
    code: str
    title: str
    group_id: str
    status: TestingItemStatus
    duration_ms: float
    executed_at: str
    purpose: str = ""
    target_components: List[str] = Field(default_factory=list)
    mlip_pillars: List[str] = Field(default_factory=list)
    summary_metrics: List[Dict[str, str]] = Field(default_factory=list)
    checks: List[TestingCheckRow] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TestingGroupResult(BaseModel):
    """Aggregated execution result for a Testing navigation group."""

    group_id: str
    title: str
    status: TestingItemStatus
    duration_ms: float
    executed_at: str
    items: List[TestingItemResult] = Field(default_factory=list)


class TestingSuiteOverviewResult(BaseModel):
    """Aggregated execution result across all offline Testing groups."""

    status: TestingItemStatus
    duration_ms: float
    executed_at: str
    total_items: int
    passed_items: int
    total_checks: int
    passed_checks: int
    total_specimens: int
    groups: List[TestingGroupResult] = Field(default_factory=list)


class TreeFlowStepResult(BaseModel):
    """Single step inside an internal service pipeline or inter-service flow run."""

    step_id: str
    title: str
    input_summary: str
    output_summary: str
    status: TestingCheckStatus = "PASS"


class TreeNodeCheckResult(BaseModel):
    """Execution result for one tree leaf, branch, service root, internal flow, or system link."""

    node_id: str
    status: TestingItemStatus
    duration_ms: float
    executed_at: str
    summary: str = ""
    specimens: List[TestingSpecimen] = Field(default_factory=list)
    flow_steps: List[TreeFlowStepResult] = Field(default_factory=list)


class TreeRunResponse(BaseModel):
    """Payload returned by /api/v1/copilot/testing/run when executed with node_id."""

    target_id: str
    status: TestingItemStatus
    duration_ms: float
    executed_at: str
    node_results: Dict[str, TreeNodeCheckResult] = Field(default_factory=dict)
