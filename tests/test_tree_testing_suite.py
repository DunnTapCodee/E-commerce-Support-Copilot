"""Tests for granular Service Tree & Internal/System Flow Testing Suite (`tree_suites.py`)."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from evaluation.testing_suite.runner import run_tree_target
from services.gateway.src import main as gateway_main

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_leaf_branch_and_service_tree_execution_for_conversation():
    """Verify leaf, branch aggregation, and full svc:conversation tree + conv.flow."""
    leaf = run_tree_target("conv.dialogue_state.query_rewriter", root_dir=ROOT_DIR)
    assert leaf.status == "PASS"
    assert list(leaf.node_results.keys()) == ["conv.dialogue_state.query_rewriter"]
    assert len(leaf.node_results["conv.dialogue_state.query_rewriter"].specimens) == 2

    branch = run_tree_target("conv.dialogue_state", root_dir=ROOT_DIR)
    assert branch.status == "PASS"
    assert set(branch.node_results.keys()) == {
        "conv.dialogue_state",
        "conv.dialogue_state.sqlite_state_store",
        "conv.dialogue_state.tracker",
        "conv.dialogue_state.order_context_resolver",
        "conv.dialogue_state.query_rewriter",
    }

    svc = run_tree_target("svc:conversation", root_dir=ROOT_DIR)
    assert svc.status == "PASS"
    assert len(svc.node_results) == 20  # 1 root + 4 branches + 14 leaves + 1 conv.flow
    assert svc.node_results["conv.flow"].status == "PASS"
    assert len(svc.node_results["conv.flow"].flow_steps) == 4


def test_all_six_services_and_internal_flows_run_cleanly_offline():
    """Verify all 6 service trees and their internal .flow pipelines run deterministically."""
    expected_flow_steps = {
        "svc:gateway": ("gw.flow", 4),
        "svc:conversation": ("conv.flow", 4),
        "svc:intent": ("int.flow", 3),
        "svc:rag": ("rag.flow", 4),
        "svc:document": ("doc.flow", 3),
        "svc:telemetry": ("tel.flow", 3),
    }
    for svc_id, (flow_id, step_count) in expected_flow_steps.items():
        res = run_tree_target(svc_id, root_dir=ROOT_DIR)
        if svc_id == "svc:intent":
            assert res.status in {"PASS", "WARN"}
        else:
            assert res.status == "PASS", f"{svc_id} failed: {res.node_results[svc_id]}"
        flow_res = res.node_results[flow_id]
        assert flow_res.status == "PASS", f"{flow_id} failed: {flow_res}"
        assert len(flow_res.flow_steps) == step_count
        for nid, nres in res.node_results.items():
            assert nres.status not in {"FAIL", "ERROR"}, f"{nid} failed: {nres.specimens}"


def test_system_flow_link_and_gateway_node_id_endpoint():
    """Verify Gateway /api/v1/copilot/testing/run supports node_id for tree leaves, flows, and system links."""
    with TestClient(gateway_main.app) as client:
        r_leaf = client.post(
            "/api/v1/copilot/testing/run",
            json={"node_id": "conv.dialogue_state.query_rewriter"},
        )
        assert r_leaf.status_code == 200
        assert r_leaf.json()["status"] == "PASS"

        r_flow = client.post(
            "/api/v1/copilot/testing/run",
            json={"node_id": "rag.flow"},
        )
        assert r_flow.status_code == 200
        assert r_flow.json()["status"] == "PASS"
        assert len(r_flow.json()["node_results"]["rag.flow"]["flow_steps"]) == 4

        r_sys = client.post(
            "/api/v1/copilot/testing/run",
            json={"node_id": "sys.doc_rag_sync"},
        )
        assert r_sys.status_code == 200
        assert r_sys.json()["status"] == "PASS"

        r_bad = client.post(
            "/api/v1/copilot/testing/run",
            json={"node_id": "nonexistent.node"},
        )
        assert r_bad.status_code == 400
