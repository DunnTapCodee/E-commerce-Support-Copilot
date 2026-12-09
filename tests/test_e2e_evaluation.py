"""Tests for Tier-2 End-to-End 100-scenario pipeline & 3-Layer Test Oracle evaluator."""
from __future__ import annotations

from fastapi.testclient import TestClient

from evaluation.evaluation_suite.e02_e2e_benchmark import (
    OUT_E2E_SUMMARY,
    evaluate_single_e2e_response,
    expected_system_guardrail_action,
    wilson_ci_95,
)
from services.gateway.src import main as gateway_main


def test_wilson_ci_95_and_guardrail_contract():
    lo, hi = wilson_ci_95(80, 100)
    assert 70.0 < lo < 80.0 < hi < 90.0
    assert wilson_ci_95(0, 0) == (0.0, 0.0)

    policy_map = {
        "POL-ORD-001": {
            "doc_id": "POL-ORD-001",
            "title": "Active order policy",
            "content": "Tracking",
            "is_active": True,
            "policy_type": "permanent",
        },
        "POL-WARRANTY-OLD": {
            "doc_id": "POL-WARRANTY-OLD",
            "title": "Old warranty",
            "content": "Old",
            "is_active": False,
            "policy_type": "superseded",
        },
    }
    assert expected_system_guardrail_action({"expected_intent": "track_order", "expected_doc_id": "POL-ORD-001"}, policy_map) == "PROCEED_TO_LLM"
    assert expected_system_guardrail_action({"expected_intent": "request_refund", "expected_doc_id": "POL-REFUND-001"}, policy_map) == "DIRECT_REFUND_FORM"
    assert expected_system_guardrail_action({"expected_intent": "human_agent", "expected_doc_id": "POL-CS-001"}, policy_map) == "ESCALATE_HUMAN"
    assert expected_system_guardrail_action({"expected_intent": "warranty", "expected_doc_id": "POL-WARRANTY-OLD"}, policy_map) == "ESCALATE_HUMAN"


def test_evaluate_single_e2e_response_catches_order_hallucination_and_accepts_grounded_reply():
    order_map = {
        "ORD-1001": {"order_id": "ORD-1001", "total_amount": 450000, "order_status": "SHIPPING"}
    }
    policy_map = {
        "POL-ORD-001": {
            "doc_id": "POL-ORD-001",
            "title": "Track Order",
            "content": "Kiểm tra vận chuyển",
            "is_active": True,
            "policy_type": "permanent",
        }
    }
    scenario = {
        "scenario_id": "SCENARIO-001",
        "order_id": "ORD-1001",
        "customer_id": "demo-customer",
        "query": "Kiểm tra đơn ORD-1001 giúp tôi với ạ",
        "expected_intent": "track_order",
        "expected_doc_id": "POL-ORD-001",
    }

    good_resp = {
        "intent": {"intent": "track_order", "confidence": 0.96},
        "guardrail": {
            "allow_llm": True,
            "action_type": "PROCEED_TO_LLM",
            "faithfulness_score": 1.0,
            "hallucination_detected": False,
        },
        "citations": [{"doc_id": "POL-ORD-001"}],
        "order_data": {"order_id": "ORD-1001", "total_amount": 450000},
        "draft_text": (
            "Dạ em chào anh/chị! Đơn hàng ORD-1001 trị giá 450.000đ đang trên đường vận chuyển theo [POL-ORD-001]. "
            "Anh/chị vui lòng theo dõi thêm trên app giúp em nhé ạ!"
        ),
        "generation_mode": "openai_compatible",
    }
    good = evaluate_single_e2e_response(scenario, good_resp, 200, 1200.0, "", order_map, policy_map)
    assert good["strict_usable_pass"] is True
    assert good["violations"] == []

    bad_resp = {
        **good_resp,
        "draft_text": "Dạ đơn hàng ORD-9999 trị giá 999.000đ của anh đã giao xong rồi nhé ạ!",
    }
    bad = evaluate_single_e2e_response(scenario, bad_resp, 200, 1200.0, "", order_map, policy_map)
    assert bad["order_grounding_pass"] is False
    assert bad["hard_oracle_pass"] is False
    assert bad["strict_usable_pass"] is False


def test_gateway_e2e_endpoint_handles_missing_or_present_artifact():
    with TestClient(gateway_main.app) as client:
        resp = client.get("/api/v1/copilot/evaluation/e2e")
        if OUT_E2E_SUMMARY.exists():
            assert resp.status_code == 200
            data = resp.json()
            assert "metrics" in data and "funnel" in data
        else:
            assert resp.status_code == 404
