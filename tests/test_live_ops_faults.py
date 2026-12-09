"""Offline unit tests for shared runtime multi-fault injection and Gateway Live Ops endpoints."""
from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from contracts.llm_failover import get_available_api_keys
from contracts.runtime_faults import (
    clear_all_faults,
    get_active_fault_ids,
    get_runtime_faults_state,
    is_fault_active,
    set_faults_batch,
)
import services.gateway.src.main as gateway_main


def test_runtime_faults_multi_toggle_and_ttl_expiry(tmp_path, monkeypatch):
    fault_file = tmp_path / "runtime_faults.json"
    monkeypatch.setenv("RUNTIME_FAULTS_PATH", str(fault_file))

    clear_all_faults()
    assert get_active_fault_ids() == []

    # Enable multiple faults simultaneously
    set_faults_batch(
        {
            "conversation_service_down": True,
            "external_llm_down": True,
            "rag_service_down": False,
        },
        ttl_seconds=120,
        reason="pytest multi-fault",
    )
    assert get_active_fault_ids() == ["conversation_service_down", "external_llm_down"]
    assert is_fault_active("conversation_service_down") is True
    assert is_fault_active("external_llm_down") is True
    assert is_fault_active("rag_service_down") is False

    # Simulate expiry by forcing expires_at_epoch into the past
    state = get_runtime_faults_state()
    state["faults"]["external_llm_down"]["expires_at_epoch"] = time.time() - 5.0
    from contracts.runtime_faults import _write_state_atomic

    _write_state_atomic(fault_file, state)
    assert is_fault_active("external_llm_down") is False
    assert get_active_fault_ids() == ["conversation_service_down"]

    clear_all_faults()
    assert get_active_fault_ids() == []


def test_external_llm_down_blocks_api_keys(tmp_path, monkeypatch):
    fault_file = tmp_path / "runtime_faults.json"
    monkeypatch.setenv("RUNTIME_FAULTS_PATH", str(fault_file))
    monkeypatch.delenv("DISABLE_EXTERNAL_LLM", raising=False)
    monkeypatch.delenv("OPENAI_API_KEYS", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY_BACKUP", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-placeholder-value-not-a-secret-key")

    assert len(get_available_api_keys()) == 1

    set_faults_batch({"external_llm_down": True})
    assert get_available_api_keys() == []

    clear_all_faults()
    assert len(get_available_api_keys()) == 1


def test_gateway_ops_faults_and_live_scan(tmp_path, monkeypatch):
    fault_file = tmp_path / "runtime_faults.json"
    monkeypatch.setenv("RUNTIME_FAULTS_PATH", str(fault_file))
    gateway_main.conversation_circuit_breaker.reset()

    client = TestClient(gateway_main.app)

    # Toggle two faults + trip circuit breaker, then reset_all
    resp = client.post(
        "/api/v1/copilot/ops/faults",
        json={"faults": {"conversation_service_down": True, "rag_service_down": True}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["active_faults"] == ["conversation_service_down", "rag_service_down"]

    gateway_main.conversation_circuit_breaker.record_failure("test-1")
    gateway_main.conversation_circuit_breaker.record_failure("test-2")
    gateway_main.conversation_circuit_breaker.record_failure("test-3")
    assert gateway_main.conversation_circuit_breaker.state.value == "OPEN"

    async def fake_probe(name: str, url: str):
        degraded = name in {"conversation_service", "rag_service"}
        return {
            "service": name,
            "url": url,
            "http_status": 200,
            "status": "degraded" if degraded else "healthy",
            "latency_ms": 2.0,
            "details": {},
            "error": f"Runtime fault active: {name}_down" if degraded else None,
        }

    with patch.object(gateway_main, "_probe_service_health", side_effect=AsyncMock(side_effect=fake_probe)):
        scan_resp = client.get("/api/v1/copilot/ops/live-scan")
    assert scan_resp.status_code == 200
    scan_json = scan_resp.json()
    assert scan_json["overall_status"] == "DEGRADED"
    assert len(scan_json["services"]) == 6
    assert len(scan_json["issues"]) >= 3

    # Reset all faults should clear faults AND reset circuit breaker back to CLOSED
    reset_resp = client.post("/api/v1/copilot/ops/faults", json={"reset_all": True})
    assert reset_resp.status_code == 200
    reset_json = reset_resp.json()
    assert reset_json["active_faults"] == []
    assert reset_json["circuit_breakers"]["conversation_service"]["state"] == "CLOSED"


def test_intent_and_document_service_fault_hooks(tmp_path, monkeypatch):
    import services.document_service.src.main as doc_main
    import services.intent_service.src.main as intent_main

    fault_file = tmp_path / "runtime_faults.json"
    monkeypatch.setenv("RUNTIME_FAULTS_PATH", str(fault_file))
    clear_all_faults()

    with TestClient(intent_main.app) as intent_client, TestClient(doc_main.app) as doc_client:
        set_faults_batch({"intent_service_down": True, "document_service_down": True})

        ih = intent_client.get("/health")
        assert ih.status_code == 200
        assert ih.json()["status"] == "degraded"
        assert "intent_service_down" in ih.json()["active_faults"]
        assert intent_client.post("/predict", json={"query": "kiem tra don hang"}).status_code == 503

        dh = doc_client.get("/health")
        assert dh.status_code == 200
        assert dh.json()["status"] == "degraded"
        assert doc_client.get("/api/v1/documents/policies").status_code == 503

        clear_all_faults()
        assert intent_client.get("/health").json()["status"] == "healthy"
        assert doc_client.get("/health").json()["status"] == "healthy"
        assert doc_client.get("/api/v1/documents/policies").status_code == 200
