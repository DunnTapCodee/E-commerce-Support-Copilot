"""Deterministic contract, integration, and privacy regression tests.
Runs 100% offline with mocked HTTP transports and temporary files; zero external calls or real DB writes.
"""
import csv
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, Set
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from contracts.schemas import (
    AuditLogCreate,
    CustomerProfile,
    GatewayResponse,
    GuardrailResult,
    HumanActionUpdate,
    IntentPredictionResponse,
    PolicyAuditLogEntry,
    RetrievedDocument,
    StaffProfile,
)
from scripts.export_continual_learning_dataset import append_single_interaction_to_csv, redact_pii
from services.gateway.src.clients import MicroserviceClients
from services.gateway.src.main import app as gateway_app, conversation_circuit_breaker
from services.rag_service.src.main import app as rag_app

ROOT_DIR = Path(__file__).resolve().parents[1]


def _extract_ts_interface_fields(ts_text: str, interface_name: str) -> Dict[str, bool]:
    """Parse top-level field names and whether they are required (True) or optional (False)."""
    pattern = re.compile(rf"export\s+interface\s+{re.escape(interface_name)}\s*\{{(.*?)\n\}}", re.DOTALL)
    match = pattern.search(ts_text)
    if not match:
        raise AssertionError(f"Interface '{interface_name}' not found in frontend/src/types/index.ts")
    fields: Dict[str, bool] = {}
    for line in match.group(1).splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("//") or cleaned.startswith("/*"):
            continue
        field_match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)(\?)?\s*:", cleaned)
        if field_match:
            fields[field_match.group(1)] = field_match.group(2) is None
    return fields


class TestBackendFrontendContracts(unittest.TestCase):
    def test_frontend_required_interface_fields_exist_in_pydantic_contracts(self):
        """All required fields expected by React TypeScript interfaces must exist on backend Pydantic DTOs."""
        ts_path = ROOT_DIR / "frontend" / "src" / "types" / "index.ts"
        ts_text = ts_path.read_text(encoding="utf-8")

        mapping = [
            ("RetrievedDocument", RetrievedDocument),
            ("IntentPredictionResponse", IntentPredictionResponse),
            ("GuardrailResult", GuardrailResult),
            ("GatewayResponse", GatewayResponse),
            ("PolicyAuditLogEntry", PolicyAuditLogEntry),
        ]
        for ts_name, model_cls in mapping:
            ts_fields = _extract_ts_interface_fields(ts_text, ts_name)
            pydantic_fields: Set[str] = set(model_cls.model_fields.keys())
            required_ts_fields = {name for name, is_req in ts_fields.items() if is_req}
            missing = required_ts_fields - pydantic_fields
            self.assertEqual(
                missing,
                set(),
                f"Frontend required fields missing from backend {ts_name}: {missing}",
            )

    def test_rag_retrieve_route_declares_list_of_retrieved_document(self):
        """Verify RAG Service /retrieve route declares List[RetrievedDocument] (JSON array) contract."""
        retrieve_routes = [r for r in rag_app.routes if getattr(r, "path", None) == "/retrieve"]
        self.assertEqual(len(retrieve_routes), 1)
        self.assertEqual(retrieve_routes[0].response_model, List[RetrievedDocument])

    def test_shared_rbac_telemetry_and_gateway_contracts_roundtrip(self):
        """Inter-service Pydantic DTOs serialize/deserialize without silent field loss."""
        staff = StaffProfile(
            staff_id="staff-01",
            name="Nguyễn Quản Trị",
            email="staff01@tiki.vn",
            role="Senior CSKH",
            department="CSKH",
        )
        cust = CustomerProfile(
            customer_id="CUST-1100",
            name="Lê Văn Sơn",
            phone="0998708581",
            email="son@example.com",
            assigned_staff_id=staff.staff_id,
        )
        doc = RetrievedDocument(
            doc_id="POL-RET-001",
            title="Chính sách đổi trả",
            content="Đổi trả trong 30 ngày với sản phẩm nguyên tem.",
            is_active=True,
        )
        resp = GatewayResponse(
            interaction_id="int-123",
            intent=IntentPredictionResponse(intent="return_policy", confidence=0.95, is_in_scope=True),
            guardrail=GuardrailResult(allow_llm=True, action_type="PROCEED_TO_LLM", reason="Safe"),
            citations=[doc],
            draft_text="Dạ sản phẩm được đổi trả trong 30 ngày [POL-RET-001].",
            order_data={"order_id": "ORD-1100", "customer_id": cust.customer_id, "total_amount": 450000},
            retrieval_status="SUFFICIENT",
            circuit_breaker_tripped=False,
        )
        restored = GatewayResponse.model_validate_json(resp.model_dump_json())
        self.assertEqual(restored.interaction_id, "int-123")
        self.assertEqual(restored.retrieval_status, "SUFFICIENT")
        self.assertEqual(restored.order_data["order_id"], "ORD-1100")

        audit = AuditLogCreate(
            interaction_id="int-123",
            customer_query="Đổi trả mấy ngày",
            predicted_intent="return_policy",
            intent_confidence=0.95,
            guardrail_action="PROCEED_TO_LLM",
            retrieved_doc_ids="POL-RET-001",
            raw_draft_text=resp.draft_text,
            latency_ms=12,
        )
        action = HumanActionUpdate(
            interaction_id=audit.interaction_id,
            action="APPROVE",
            final_text=resp.draft_text,
            handling_time_ms=4200,
        )
        self.assertEqual(StaffProfile.model_validate_json(staff.model_dump_json()).staff_id, "staff-01")
        self.assertEqual(CustomerProfile.model_validate_json(cust.model_dump_json()).customer_id, "CUST-1100")
        self.assertEqual(action.action, "APPROVE")


class TestGatewayPrimaryAndFallbackIntegration(unittest.TestCase):
    def setUp(self):
        conversation_circuit_breaker.reset()
    def _mock_factory(self, handler):
        real_async_client = httpx.AsyncClient
        transport = httpx.MockTransport(handler)
        return lambda *args, **kwargs: real_async_client(
            transport=transport, **{k: v for k, v in kwargs.items() if k != "transport"}
        )

    def test_gateway_primary_path_returns_valid_gateway_response(self):
        """Primary Gateway path proxies to Conversation Service and validates GatewayResponse schema."""
        conv_payload = {
            "interaction_id": "int-primary-1",
            "intent": {
                "intent": "return_policy",
                "confidence": 0.94,
                "is_in_scope": True,
                "model_name": "vantoanbk57/deepseek-v4.1-flash",
                "all_probabilities": {"return_policy": 0.94},
            },
            "guardrail": {
                "allow_llm": True,
                "action_type": "PROCEED_TO_LLM",
                "reason": "OK",
            },
            "citations": [
                {
                    "doc_id": "POL-RET-001",
                    "title": "Chính sách đổi trả",
                    "content": "Đổi trả 30 ngày.",
                    "is_active": True,
                }
            ],
            "draft_text": "Theo [POL-RET-001], bạn có thể đổi trả trong 30 ngày.",
            "components_used": {"intent_classifier": "LLM Intent Classifier (vantoanbk57/deepseek-v4.1-flash)"},
        }

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/api/v1/conversation/chat"):
                return httpx.Response(200, json=conv_payload)
            return httpx.Response(404, json={"detail": request.url.path})

        factory = self._mock_factory(handler)
        with patch("services.gateway.src.main.httpx.AsyncClient", side_effect=factory):
            with TestClient(gateway_app) as client:
                resp = client.post(
                    "/api/v1/copilot/query",
                    json={"query": "Chính sách đổi trả?", "session_id": "sess-primary-1", "customer_id": "CUST-1001"},
                )

        self.assertEqual(resp.status_code, 200)
        parsed = GatewayResponse(**resp.json())
        self.assertEqual(parsed.interaction_id, "int-primary-1")
        self.assertEqual(parsed.intent.model_name, "vantoanbk57/deepseek-v4.1-flash")
        self.assertEqual(len(parsed.citations), 1)
        self.assertTrue(parsed.guardrail.allow_llm)

    def test_gateway_sse_stream_fallback_emits_meta_token_done_with_citations(self):
        """When Conversation Service streaming fails, /query_stream synthesizes meta, token, done SSE events."""
        retrieved_docs = [
            {
                "doc_id": "POL-RET-001",
                "title": "Chính sách đổi trả",
                "content": "Đổi trả trong vòng 30 ngày cho Tiki Trading.",
                "version": "2.0",
                "is_active": True,
                "policy_type": "permanent",
                "effective_date": "2024-01-01",
                "expiration_date": None,
            }
        ]

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/api/v1/conversation/chat_stream") or path.endswith("/api/v1/conversation/chat"):
                raise httpx.ConnectError("Conversation service unreachable", request=request)
            if path.endswith("/predict"):
                return httpx.Response(
                    200,
                    json={
                        "intent": "return_policy",
                        "confidence": 0.92,
                        "is_in_scope": True,
                        "model_name": "vantoanbk57/deepseek-v4.1-flash",
                        "all_probabilities": {"return_policy": 0.92},
                    },
                )
            if "/orders/" in path:
                return httpx.Response(404, json={"detail": "Not found"})
            if path.endswith("/retrieve"):
                return httpx.Response(200, json=retrieved_docs)
            if path.endswith("/generate"):
                return httpx.Response(
                    200,
                    json={
                        "draft_text": "Theo chính sách [POL-RET-001], bạn có thể đổi trả trong vòng 30 ngày cho Tiki Trading.",
                        "citations": retrieved_docs,
                        "latency_ms": 15,
                        "generation_mode": "openai_compatible",
                    },
                )
            if path.endswith("/audit/log"):
                return httpx.Response(200, json={"status": "logged"})
            return httpx.Response(404, json={"detail": path})

        factory = self._mock_factory(handler)
        with patch("services.gateway.src.main.httpx.AsyncClient", side_effect=factory), patch(
            "services.gateway.src.clients.httpx.AsyncClient", side_effect=factory
        ):
            with TestClient(gateway_app) as client:
                resp = client.post(
                    "/api/v1/copilot/query_stream",
                    json={"query": "Đổi trả Tiki Trading bao nhiêu ngày?", "session_id": "sess-sse-1", "customer_id": "CUST-1001"},
                )

        self.assertEqual(resp.status_code, 200)
        text = resp.text
        self.assertIn("event: meta", text)
        self.assertIn("event: token", text)
        self.assertIn("event: done", text)

        events = {}
        for block in text.strip().split("\n\n"):
            lines = block.splitlines()
            ev_name = lines[0].replace("event:", "").strip()
            ev_data = json.loads(lines[1].replace("data:", "", 1).strip())
            events[ev_name] = ev_data

        self.assertEqual(len(events["meta"]["citations"]), 1)
        self.assertEqual(events["meta"]["citations"][0]["doc_id"], "POL-RET-001")
        self.assertIn("30 ngày", events["done"]["draft_text"])

    def test_gateway_fallback_escalates_when_intent_service_unreachable(self):
        """When both Conversation Service and Intent Service are unreachable, Gateway fails closed to ESCALATE_HUMAN."""
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/api/v1/conversation/chat") or path.endswith("/predict"):
                raise httpx.ConnectError("Service unreachable", request=request)
            if "/orders/" in path:
                return httpx.Response(404, json={"detail": "Not found"})
            if path.endswith("/audit/log"):
                return httpx.Response(200, json={"status": "logged"})
            return httpx.Response(404, json={"detail": path})

        factory = self._mock_factory(handler)
        with patch("services.gateway.src.main.httpx.AsyncClient", side_effect=factory), patch(
            "services.gateway.src.clients.httpx.AsyncClient", side_effect=factory
        ):
            with TestClient(gateway_app) as client:
                resp = client.post(
                    "/api/v1/copilot/query",
                    json={"query": "Kiểm tra đơn ORD-1001", "session_id": "sess-down-1", "customer_id": "CUST-1001"},
                )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data["guardrail"]["allow_llm"])
        self.assertEqual(data["guardrail"]["action_type"], "ESCALATE_HUMAN")
        self.assertEqual(data["generation_mode"], "blocked_intent_guard")
        self.assertIn("Unavailable", data["components_used"]["intent_classifier"])

    def test_gateway_circuit_breaker_trips_and_fast_fails(self):
        """CircuitBreaker opens after threshold failures, fast-fails without hitting Conversation Service, and reports status."""
        conv_calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal conv_calls
            path = request.url.path
            if path.endswith("/api/v1/conversation/chat"):
                conv_calls += 1
                raise httpx.ConnectError("Service down", request=request)
            if path.endswith("/predict"):
                raise httpx.ConnectError("Intent down", request=request)
            if "/orders/" in path:
                return httpx.Response(404, json={"detail": "Not found"})
            if path.endswith("/audit/log"):
                return httpx.Response(200, json={"status": "logged"})
            return httpx.Response(404, json={"detail": path})

        factory = self._mock_factory(handler)
        threshold = conversation_circuit_breaker.failure_threshold
        with patch("services.gateway.src.main.httpx.AsyncClient", side_effect=factory), patch(
            "services.gateway.src.clients.httpx.AsyncClient", side_effect=factory
        ):
            with TestClient(gateway_app) as client:
                for idx in range(threshold):
                    r = client.post("/api/v1/copilot/query", json={"query": "Kiểm tra đơn", "session_id": f"cb-{idx}", "customer_id": "CUST-1001"})
                    self.assertEqual(r.status_code, 200)
                calls_at_trip = conv_calls
                self.assertEqual(calls_at_trip, threshold)
                r_open = client.post("/api/v1/copilot/query", json={"query": "Kiểm tra đơn", "session_id": "cb-open", "customer_id": "CUST-1001"})
                self.assertEqual(r_open.status_code, 200)
                self.assertTrue(r_open.json()["circuit_breaker_tripped"])
                self.assertEqual(conv_calls, calls_at_trip)

    def test_handover_session_client_and_conversation_route_compatibility(self):
        """MicroserviceClients.handover_session payload & params work cleanly against Conversation Service."""
        import asyncio
        from services.conversation_service.src.dialogue_state.sqlite_state_store import PersistentStateStore
        import services.conversation_service.src.main as conv_main

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            tmp_store = PersistentStateStore(Path(tmpdir) / "handover_conv.sqlite3")
            transport = httpx.ASGITransport(app=conv_main.app)
            real_async_client = httpx.AsyncClient
            with patch.object(conv_main, "state_store", tmp_store), patch(
                "services.gateway.src.clients.httpx.AsyncClient",
                side_effect=lambda *a, **kw: real_async_client(
                    transport=transport, **{k: v for k, v in kw.items() if k != "transport"}
                ),
            ):
                clients = MicroserviceClients()
                res = asyncio.run(clients.handover_session("sess-handover-test", True, agent_id="agent_99"))
                self.assertEqual(res["session_id"], "sess-handover-test")
                self.assertTrue(res["is_live_chat"])
                self.assertEqual(res["agent_id"], "agent_99")


class TestPrivacyContinualLearningCsvExport(unittest.TestCase):
    def test_pii_redaction_masks_phone_email_and_id_but_preserves_order_id(self):
        """PII redaction protects phone numbers, emails, and numeric IDs while keeping ORD-XXXX intact."""
        raw = "Kiểm tra đơn ORD-1001 cho SĐT 0912345678, email test.user@example.com, CCCD 001234567890"
        cleaned = redact_pii(raw)
        self.assertIn("ORD-1001", cleaned)
        self.assertNotIn("0912345678", cleaned)
        self.assertNotIn("test.user@example.com", cleaned)
        self.assertNotIn("001234567890", cleaned)
        self.assertIn("[REDACTED_PHONE]", cleaned)
        self.assertIn("[REDACTED_EMAIL]", cleaned)
        self.assertIn("[REDACTED_NUMBER]", cleaned)

    def test_append_single_interaction_redacts_pii_and_honors_disable_toggle(self):
        """CSV export redacts PII on write and can be disabled cleanly via env var."""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "cl.csv"

            with patch.dict(os.environ, {"DISABLE_CONTINUAL_LEARNING_CSV_EXPORT": "true"}, clear=False):
                append_single_interaction_to_csv(
                    interaction_id="id-disabled",
                    customer_query="SĐT 0987654321 đơn ORD-1001",
                    predicted_intent="track_order",
                    confidence=0.9,
                    output_path=csv_path,
                )
                self.assertFalse(csv_path.exists())

            with patch.dict(os.environ, {"DISABLE_CONTINUAL_LEARNING_CSV_EXPORT": ""}, clear=False):
                append_single_interaction_to_csv(
                    interaction_id="id-enabled",
                    customer_query="SĐT 0987654321 email a@b.vn đơn ORD-1001",
                    predicted_intent="track_order",
                    confidence=0.92,
                    rewritten_query="Tra cứu đơn ORD-1001 SĐT 0987654321",
                    output_path=csv_path,
                )
                self.assertTrue(csv_path.exists())
                rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
                self.assertEqual(len(rows), 1)
                self.assertNotIn("0987654321", rows[0]["raw_user_query"])
                self.assertNotIn("a@b.vn", rows[0]["raw_user_query"])
                self.assertNotIn("0987654321", rows[0]["training_input"])
                self.assertIn("ORD-1001", rows[0]["training_input"])
                self.assertEqual(rows[0]["human_action"], "DRAFT_GENERATED")
                self.assertEqual(rows[0]["human_verified"], "0")

    def test_contracts_continual_learning_direct_import_and_default_label(self):
        """Task 3 Regression: contracts.continual_learning works directly and defaults to DRAFT_GENERATED."""
        from contracts.continual_learning import append_single_interaction_to_csv as contracts_append

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "cl_contracts.csv"
            with patch.dict(os.environ, {"DISABLE_CONTINUAL_LEARNING_CSV_EXPORT": ""}, clear=False):
                contracts_append(
                    interaction_id="id-contracts-1",
                    customer_query="Kiểm tra đơn ORD-1002",
                    predicted_intent="track_order",
                    confidence=0.95,
                    output_path=csv_path,
                )
                rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["human_action"], "DRAFT_GENERATED")
                self.assertEqual(rows[0]["human_verified"], "0")


if __name__ == "__main__":
    unittest.main()
