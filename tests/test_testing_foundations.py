"""Tests for Consolidated Stage 1 Testing Foundations (T-1.1..T-1.3) and Gateway /testing/run endpoint.

Covers both live read-only checks on the repository and isolated negative/boundary
fixtures in TemporaryDirectory to prove failure detection without greenwashing.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from evaluation.testing_suite.foundations import (
    run_t1_1_code_and_contracts,
    run_t1_2_data_and_temporal,
    run_t1_3_core_and_pipelines,
)
from evaluation.testing_suite.runner import run_testing_group, run_testing_item
from services.gateway.src.main import app as gateway_app


class TestTestingFoundations(unittest.TestCase):
    def test_t1_1_code_and_contracts_passes_on_repo_and_catches_violations(self):
        repo_res = run_t1_1_code_and_contracts()
        self.assertEqual(repo_res.status, "PASS", f"Expected T-1.1 PASS on repo, got {repo_res.checks}")
        for chk in repo_res.checks:
            self.assertGreater(len(chk.specimens), 0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "services" / "demo").mkdir(parents=True)
            (root / "contracts").mkdir(parents=True)
            (root / "evaluation").mkdir(parents=True)
            (root / "services" / "demo" / "bad_tls.py").write_text(
                "import httpx\nhttpx.get('https://example.com', verify=False)\n",
                encoding="utf-8",
            )
            (root / "contracts" / "bad_time.py").write_text(
                "from datetime import timedelta\nSHIFT = timedelta(hours=12)\n",
                encoding="utf-8",
            )
            (root / "contracts" / "bad_secret.py").write_text(
                'OPENAI_KEY = "sk-test-1234567890abcdefghijklmnop"\n',
                encoding="utf-8",
            )
            (root / "evaluation" / "bad_syntax.py").write_text(
                "def broken(:\n    pass\n",
                encoding="utf-8",
            )

            fail_res = run_t1_1_code_and_contracts(root_dir=root)
            self.assertEqual(fail_res.status, "FAIL")
            statuses = {c.id: c.status for c in fail_res.checks}
            self.assertEqual(statuses["t11-syntax"], "FAIL")
            self.assertEqual(statuses["t11-security-rules"], "FAIL")
            self.assertEqual(statuses["t11-api-contracts"], "PASS")
            sec_obs = " | ".join(sp.observed for sp in fail_res.checks[1].specimens)
            self.assertIn("verify=False", sec_obs)
            self.assertIn("hours=12", sec_obs)
            self.assertIn("sk-tes***", sec_obs)

    def test_t1_2_data_and_temporal_catches_broken_schema_expired_policy_and_leakage(self):
        repo_res = run_t1_2_data_and_temporal()
        self.assertIn("+07:00", repo_res.metadata.get("server_vn_now_iso", ""))
        self.assertEqual(repo_res.metadata.get("expected_utc_offset_minutes"), 420)
        statuses = {c.id: c.status for c in repo_res.checks}
        self.assertEqual(statuses["t12-schema"], "PASS")
        self.assertEqual(statuses["t12-temporal-vn"], "PASS")
        self.assertIn(statuses["t12-benchmark-hygiene"], {"PASS", "WARN"})
        for chk in repo_res.checks:
            self.assertGreater(len(chk.specimens), 0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "knowledge_base").mkdir(parents=True)
            (root / "services" / "intent_service" / "src").mkdir(parents=True)
            (root / "data" / "knowledge_base" / "policies.json").write_text(
                json.dumps(
                    [
                        {
                            "doc_id": "POL-EXP-1",
                            "title": "Chính sách khuyến mãi đã hết hạn",
                            "content": "Nội dung khuyến mãi đã hết hạn từ năm 2020 nhưng quên tắt active.",
                            "version": "1.0",
                            "is_active": True,
                            "policy_type": "temporary",
                            "effective_date": "2020-01-01",
                            "expiration_date": "2020-12-31",
                            "tags": [],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            (root / "data" / "mock_orders.json").write_text(
                json.dumps(
                    [
                        {
                            "order_id": "ORD-1",
                            "customer_id": "CUST-1",
                            "total_amount": -50000,
                            "items": [],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            (root / "services" / "intent_service" / "src" / "llm_classifier.py").write_text(
                'INTENT_DESCRIPTIONS = {"track_order": "Tra cứu (ví dụ: \'đơn ORD-1003 đang ở đâu\')"}\n',
                encoding="utf-8",
            )
            (root / "data" / "retrieval_eval.json").write_text(
                json.dumps([{"query_id": "Q1", "query": "don ORD-9999 dang o dau"}]),
                encoding="utf-8",
            )

            fail_res = run_t1_2_data_and_temporal(root_dir=root)
            self.assertEqual(fail_res.status, "FAIL")
            fail_statuses = {c.id: c.status for c in fail_res.checks}
            self.assertEqual(fail_statuses["t12-schema"], "FAIL")
            self.assertEqual(fail_statuses["t12-temporal-vn"], "FAIL")
            self.assertEqual(fail_statuses["t12-benchmark-hygiene"], "FAIL")

    def test_t1_3_core_and_pipelines_passes_on_repo_and_catches_missing_artifacts(self):
        repo_res = run_t1_3_core_and_pipelines()
        self.assertEqual(repo_res.status, "PASS", f"Expected T-1.3 PASS on repo, got {repo_res.checks}")
        statuses = {c.id: c.status for c in repo_res.checks}
        self.assertEqual(statuses["t13-text-entity"], "PASS")
        self.assertEqual(statuses["t13-order-policy-ops"], "PASS")
        self.assertEqual(statuses["t13-rag-pipeline"], "PASS")
        self.assertEqual(statuses["t13-intent-pipeline"], "PASS")
        for chk in repo_res.checks:
            self.assertGreater(len(chk.specimens), 0)

        with tempfile.TemporaryDirectory() as tmp:
            missing_res = run_t1_3_core_and_pipelines(root_dir=Path(tmp))
            self.assertEqual(missing_res.status, "FAIL")
            m_statuses = {c.id: c.status for c in missing_res.checks}
            self.assertEqual(m_statuses["t13-text-entity"], "PASS")
            self.assertEqual(m_statuses["t13-order-policy-ops"], "FAIL")
            self.assertEqual(m_statuses["t13-rag-pipeline"], "FAIL")
            self.assertEqual(m_statuses["t13-intent-pipeline"], "FAIL")

    def test_gateway_testing_run_endpoint_dispatches_consolidated_group_and_items(self):
        client = TestClient(gateway_app)
        for iid in ("t-1.1", "t-1.2", "t-1.3"):
            resp_item = client.post("/api/v1/copilot/testing/run", json={"item_id": iid})
            self.assertEqual(resp_item.status_code, 200)
            body = resp_item.json()
            self.assertEqual(body["item_id"], iid)
            self.assertIn(body["status"], {"PASS", "WARN"})

        resp_bad = client.post("/api/v1/copilot/testing/run", json={"item_id": "t-999"})
        self.assertEqual(resp_bad.status_code, 400)

        group_res = run_testing_group("t-foundations")
        self.assertEqual(
            [i.item_id for i in group_res.items],
            ["t-1.1", "t-1.2", "t-1.3"],
        )
        self.assertEqual(run_testing_item("t-1.1").code, "T-1.1")

    def test_slim_gateway_runtime_without_joblib_does_not_crash_t1_1_to_t1_3(self):
        with patch.dict(sys.modules, {"joblib": None, "sklearn": None}):
            res_1 = run_testing_item("t-1.1")
            res_2 = run_testing_item("t-1.2")
            res_3 = run_testing_item("t-1.3")

        self.assertEqual(res_1.status, "PASS")
        self.assertIn(res_2.status, {"PASS", "WARN"})
        self.assertEqual(res_3.status, "WARN")
        statuses_3 = {c.id: c.status for c in res_3.checks}
        self.assertEqual(statuses_3["t13-text-entity"], "PASS")
        self.assertEqual(statuses_3["t13-order-policy-ops"], "PASS")
        self.assertEqual(statuses_3["t13-rag-pipeline"], "WARN")
        self.assertEqual(statuses_3["t13-intent-pipeline"], "WARN")


if __name__ == "__main__":
    unittest.main()
