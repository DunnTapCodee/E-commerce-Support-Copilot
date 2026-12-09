"""Offline verification tests for consolidated Testing Group 4 (T-4.1..T-4.3)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from evaluation.testing_suite.runner import run_testing_group
from services.gateway.src import main as gateway_main


def test_t4_1_through_t4_3_pass_with_specimens():
    group = run_testing_group("t-guardrails")
    assert group.status == "PASS"
    assert [it.item_id for it in group.items] == ["t-4.1", "t-4.2", "t-4.3"]
    for item in group.items:
        assert item.status == "PASS"
        assert len(item.checks) >= 3
        for chk in item.checks:
            assert chk.status == "PASS"
            assert len(chk.specimens) >= 2


def test_gateway_testing_endpoint_runs_t_guardrails_and_single_items():
    with TestClient(gateway_main.app) as client:
        grp_resp = client.post("/api/v1/copilot/testing/run", json={"group_id": "t-guardrails"})
        assert grp_resp.status_code == 200
        grp_data = grp_resp.json()
        assert grp_data["status"] == "PASS"
        assert [it["item_id"] for it in grp_data["items"]] == ["t-4.1", "t-4.2", "t-4.3"]
