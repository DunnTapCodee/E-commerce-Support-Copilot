"""Automated regression & anti-hardcoding tests for Part 3 (T-3.1..T-3.3)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from evaluation.testing_suite.runner import run_testing_group, run_testing_item
from evaluation.testing_suite.system_resilience.common import MultiServiceASGIHarness, run_async_isolated
from services.conversation_service.src.dialogue_state.offline_tracker_fallback import OfflineTrackerFallback
from services.conversation_service.src.dialogue_state.state import ConversationState
from services.conversation_service.src.input_pipeline.fact_extractor import extract_facts
from services.conversation_service.src.input_pipeline.offline_fallback import OfflineInputFallback
from services.gateway.src.main import app as gateway_app
from services.intent_service.src.offline_fallback import OfflineIntentFallback
import services.rag_service.src.main as rag_main

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_t3_1_through_t3_3_pass_with_evidence():
    """All consolidated Part 3 items (T-3.1..T-3.3) pass with structured specimens & sources."""
    for item_id in ("t-3.1", "t-3.2", "t-3.3"):
        res = run_testing_item(item_id, root_dir=ROOT_DIR)
        assert res.status == "PASS", f"{item_id} failed: {[c.evidence for c in res.checks if c.status != 'PASS']}"
        assert len(res.checks) >= 3
        for chk in res.checks:
            assert chk.status == "PASS", f"{item_id}:{chk.id} failed -> {chk.evidence}"
            assert chk.dataset_source, f"{item_id}:{chk.id} missing dataset_source"
            assert len(chk.specimens) >= 2, f"{item_id}:{chk.id} missing specimens"

    group_res = run_testing_group("t-contracts", root_dir=ROOT_DIR)
    assert group_res.status == "PASS"
    assert [it.item_id for it in group_res.items] == ["t-3.1", "t-3.2", "t-3.3"]


def test_gateway_testing_endpoint_executes_t_contracts_group_and_items():
    """Gateway /api/v1/copilot/testing/run dispatches Part 3 group and individual items."""
    client = TestClient(gateway_app)

    resp_group = client.post("/api/v1/copilot/testing/run", json={"group_id": "t-contracts"})
    assert resp_group.status_code == 200
    g_data = resp_group.json()
    assert g_data["group_id"] == "t-contracts"
    assert g_data["status"] == "PASS"
    assert len(g_data["items"]) == 3

    resp_item = client.post("/api/v1/copilot/testing/run", json={"item_id": "t-3.1"})
    assert resp_item.status_code == 200
    assert resp_item.json()["code"] == "T-3.1"
    assert resp_item.json()["status"] == "PASS"


def test_t3_2_detects_silent_greenwashing_in_health_endpoint():
    """Negative test: if a degraded service falsely reports 'healthy', T-3.2 must catch it and FAIL."""
    from fastapi.routing import APIRoute

    async def _fake_green_health():
        return {
            "status": "healthy",
            "service": "rag_service",
            "documents_indexed": 0,
        }

    fake_route = APIRoute("/health", _fake_green_health, methods=["GET"])
    orig_routes = list(rag_main.app.router.routes)
    rag_main.app.router.routes.insert(0, fake_route)
    try:
        res = run_testing_item("t-3.2", root_dir=ROOT_DIR)
    finally:
        rag_main.app.router.routes[:] = orig_routes

    health_chk = next(c for c in res.checks if c.id == "t32-component-health-detection")
    assert health_chk.status == "FAIL"
    assert res.status == "FAIL"


def test_harness_routes_docker_hostnames_and_blocks_external_urls():
    """Docker service hostnames resolve in-process while external endpoints are blocked."""

    async def _probe():
        with MultiServiceASGIHarness(ROOT_DIR) as harness:
            async with harness.new_async_client() as client:
                r_conv = await client.get("http://conversation_service:8006/health")
                r_rag = await client.get("http://rag_service:8002/health")
                assert r_conv.status_code == 200 and r_conv.json()["status"] == "healthy"
                assert r_rag.status_code == 200 and r_rag.json()["status"] == "healthy"

                blocked = False
                try:
                    await client.post("https://api.openai.com/v1/chat/completions", json={})
                except Exception:
                    blocked = True
                assert blocked is True
                assert any("api.openai.com" in u for u in harness.outbound_calls)

    run_async_isolated(_probe)


def test_imperative_action_request_vs_fact_supplement_invariant_generalization():
    """Generalization + negative boundary checks for OfflineInputFallback & OfflineTrackerFallback."""
    # Imperative requests without '?' containing ORD-XXXX must be new_question and route to actual intent
    for text, expected_intent in (
        ("Yêu cầu hoàn tiền gấp đơn ORD-1001", "request_refund"),
        ("Hủy giúp tôi đơn ORD-1001", "cancel_order"),
        ("Hoàn lại tiền đơn ORD-1001 cho tôi", "request_refund"),
    ):
        facts = extract_facts(text)
        cat = OfflineInputFallback.classify(text, facts, active_intent=None)
        assert cat == "new_question", f"Expected new_question for imperative '{text}', got {cat}"

        ml_resp = OfflineIntentFallback.classify(text)
        state = ConversationState(session_id="gen-s1", customer_id="CUST-1001", active_intent="track_order")
        resolved, _, _ = OfflineTrackerFallback.resolve_transition_offline(text, cat, facts, ml_resp, state)
        assert resolved == expected_intent, f"Expected '{expected_intent}' for '{text}', got '{resolved}'"

    # Turn-2 explicit topic switch on short imperative must switch away from active track_order
    turn2_text = "Thôi hoàn tiền lại đơn ORD-1001 cho mình"
    t2_facts = extract_facts(turn2_text)
    t2_cat = OfflineInputFallback.classify(turn2_text, t2_facts, active_intent="track_order")
    assert t2_cat == "new_question"
    t2_ml = OfflineIntentFallback.classify(turn2_text)
    t2_state = ConversationState(session_id="gen-s2", customer_id="CUST-1001", active_intent="track_order")
    t2_intent, _, t2_switched = OfflineTrackerFallback.resolve_transition_offline(
        turn2_text, t2_cat, t2_facts, t2_ml, t2_state
    )
    assert t2_intent == "request_refund"
    assert t2_switched is True

    # Negative boundary cases: pure declarative entity replies MUST remain fact_supplement & preserve active_intent
    for pure_reply in (
        "ORD-1003",
        "Mã đơn của mình là ORD-1003 nhé",
        "Số điện thoại nhận hàng là 0912345678 ạ",
    ):
        r_facts = extract_facts(pure_reply)
        r_cat = OfflineInputFallback.classify(pure_reply, r_facts, active_intent="return_product")
        assert r_cat == "fact_supplement", f"Pure reply '{pure_reply}' should stay fact_supplement, got {r_cat}"

        prior_state = ConversationState(session_id="gen-neg", customer_id="CUST-1001", active_intent="return_product")
        kept_intent, _, switched = OfflineTrackerFallback.resolve_transition_offline(
            pure_reply, r_cat, r_facts, None, prior_state
        )
        assert kept_intent == "return_product"
        assert switched is False
