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
    evidence: List[str] = Field(default_factory=list)
    dataset_source: str = ""
    specimens: List[TestingSpecimen] = Field(default_factory=list)


class TestingItemResult(BaseModel):
    """Execution result for a single Testing checklist item (e.g., T-01..T-05)."""

    item_id: str
    code: str
    title: str
    group_id: str
    status: TestingItemStatus
    duration_ms: float
    executed_at: str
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
