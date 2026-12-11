"""Unit tests for External-LLM PII redaction, Security Audit suite, and Gateway Rate Limiter."""
from __future__ import annotations

import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from contracts.safety import (
    redact_pii,
    sanitize_facts_for_external_llm,
    sanitize_order_for_external_llm,
)
from contracts.security_audit import run_security_privacy_audit
import services.gateway.src.main as gateway_main


def test_security_privacy_audit_passes_all_checks(tmp_path):
    report_path = tmp_path / "sec_audit.json"
    report = run_security_privacy_audit(save_path=report_path)
    assert report["overall_status"] == "PASS"
    assert report["passed_checks"] == report["total_checks"]
    assert report["pass_rate"] == 100.0
    assert report_path.exists()


def test_sanitize_order_and_facts_mask_pii_preserving_order_id():
    order = {
        "order_id": "ORD-1001",
        "customer_id": "demo-customer",
        "phone": "0938.242.854",
        "email": "khach@example.com",
        "shipping_address": "123 Nguyễn Huệ, Q1",
        "total_amount": 500000,
    }
    clean_order = sanitize_order_for_external_llm(order)
    assert clean_order is not None
    assert clean_order["order_id"] == "ORD-1001"
    assert clean_order["phone"] == "[REDACTED_PHONE]"
    assert clean_order["email"] == "[REDACTED_EMAIL]"
    assert clean_order["shipping_address"] == "[REDACTED_ADDRESS]"

    clean_facts = sanitize_facts_for_external_llm({
        "order_id": "ORD-1001",
        "phone": "0912345678",
        "note": "gọi số +84 912 345 678 nhé",
    })
    assert clean_facts["order_id"] == "ORD-1001"
    assert clean_facts["phone"] == "[REDACTED_PHONE]"
    assert "912 345 678" not in clean_facts["note"]
    assert redact_pii("ORD-1001 sđt 0912345678").startswith("ORD-1001")


def test_gateway_rate_limit_middleware_and_security_endpoints(tmp_path, monkeypatch):
    gateway_main._rate_buckets.clear()
    monkeypatch.setenv("RATE_LIMIT_RPM", "3")
    monkeypatch.setenv("DISABLE_RATE_LIMIT", "")
    monkeypatch.setattr("contracts.security_audit.DEFAULT_SECURITY_REPORT_PATH", tmp_path / "sec.json")

    client = TestClient(gateway_main.app)

    # First 3 requests pass ingress middleware (blocked at missing customer_id 200 JSON)
    for _ in range(3):
        r = client.post("/api/v1/copilot/query", json={"query": "xin chào", "session_id": "rl-1"})
        assert r.status_code == 200

    # 4th request within same 60s window triggers HTTP 429
    r4 = client.post("/api/v1/copilot/query", json={"query": "xin chào", "session_id": "rl-1"})
    assert r4.status_code == 429

    # Cleanup buckets and test security-capacity endpoint
    gateway_main._rate_buckets.clear()
    monkeypatch.setenv("RATE_LIMIT_RPM", "300")
    r_sec = client.get("/api/v1/copilot/ops/security-capacity")
    assert r_sec.status_code == 200
    body = r_sec.json()
    assert body["security_audit"]["overall_status"] == "PASS"
    assert body["posture"]["external_llm_pii_redaction"] is True


def test_load_benchmark_host_spec_and_capacity_summary():
    from scripts.benchmark_load import collect_host_spec, compute_capacity_summary

    host = collect_host_spec()
    assert host["cpu_cores"] >= 1
    assert host["hostname"]

    scenarios = [
        {
            "id": "e2e_copilot_query",
            "runs": [
                {"concurrency": 10, "success_count": 20, "error_rate_pct": 0.0, "avg_ms": 5400.0, "p95_ms": 7100.0},
                {"concurrency": 20, "success_count": 40, "error_rate_pct": 0.0, "avg_ms": 6800.0, "p95_ms": 11200.0},
                {"concurrency": 30, "success_count": 50, "error_rate_pct": 16.7, "avg_ms": 13500.0, "p95_ms": 22000.0},
            ],
        },
        {
            "id": "fast_ack_write",
            "runs": [
                {"concurrency": 50, "success_count": 75, "error_rate_pct": 0.0, "avg_ms": 2400.0, "p95_ms": 3400.0},
            ],
        },
    ]
    summary = compute_capacity_summary(scenarios, sla_p95_e2e_ms=15000.0, e2e_stop_reason="stopped_at_ccu_30")
    assert summary["max_sustainable_ccu_e2e"] == 20
    assert summary["avg_ms_at_max_e2e"] == 6800.0
    assert summary["peak_tested_ccu_e2e"] == 30
    assert summary["max_sustainable_ccu_fast_ack"] == 50
