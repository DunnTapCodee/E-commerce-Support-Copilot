"""Tests for Stage 1A Testing Suite (T-01..T-05) and Gateway /testing/run endpoint.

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
    run_t01_static_analysis,
    run_t02_type_checking,
    run_t03_data_schema,
    run_t04_temporal_timezone,
    run_t05_data_leakage,
    run_t06_backend_unit,
    run_t07_frontend_unit,
    run_t08_artifact_loading,
    run_t09_pipeline_smoke,
)
from evaluation.testing_suite.runner import run_testing_group, run_testing_item
from services.gateway.src.main import app as gateway_app


class TestTestingFoundations(unittest.TestCase):
    def test_t01_static_analysis_passes_on_repo_and_catches_violations(self):
        repo_res = run_t01_static_analysis()
        self.assertEqual(repo_res.status, "PASS", f"Expected PASS on repo, got {repo_res.checks}")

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
            (root / "contracts" / "llm_failover.py").write_text(
                "DEFAULT_KEYS = ['fake-key']\n",
                encoding="utf-8",
            )
            (root / "evaluation" / "bad_syntax.py").write_text(
                "def broken(:\n    pass\n",
                encoding="utf-8",
            )

            fail_res = run_t01_static_analysis(root_dir=root)
            self.assertEqual(fail_res.status, "FAIL")
            statuses = {c.id: c.status for c in fail_res.checks}
            self.assertEqual(statuses["t01-ast"], "FAIL")
            self.assertEqual(statuses["t01-tls"], "FAIL")
            self.assertEqual(statuses["t01-time-offset"], "FAIL")
            self.assertEqual(statuses["t01-secrets"], "FAIL")

    def test_t02_type_checking_validates_dtos_and_parity(self):
        res = run_t02_type_checking(run_tsc=False)
        statuses = {c.id: c.status for c in res.checks}
        self.assertEqual(statuses["t02-pydantic"], "PASS")
        self.assertEqual(statuses["t02-parity"], "PASS")

    def test_t03_data_schema_passes_on_repo_and_fails_on_broken_fixtures(self):
        repo_res = run_t03_data_schema()
        self.assertEqual(repo_res.status, "PASS", f"Repo schema failure: {repo_res.checks}")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "knowledge_base").mkdir(parents=True)
            (root / "data" / "knowledge_base" / "policies.json").write_text(
                json.dumps(
                    [
                        {
                            "doc_id": "POL-1",
                            "title": "Chính sách hoàn tiền thử nghiệm dài",
                            "content": "Nội dung chính sách thử nghiệm có độ dài trên 30 ký tự hợp lệ.",
                            "version": "1.0",
                            "is_active": True,
                            "policy_type": "superseded",
                            "tags": [],
                        },
                        {
                            "doc_id": "POL-1",
                            "title": "Ngắn",
                            "content": "Ngắn",
                            "version": "1.0",
                            "is_active": True,
                            "policy_type": "permanent",
                            "tags": [],
                        },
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

            fail_res = run_t03_data_schema(root_dir=root)
            self.assertEqual(fail_res.status, "FAIL")
            statuses = {c.id: c.status for c in fail_res.checks}
            self.assertEqual(statuses["t03-policies"], "FAIL")
            self.assertEqual(statuses["t03-orders"], "FAIL")

    def test_t04_temporal_timezone_detects_expired_active_policy(self):
        repo_res = run_t04_temporal_timezone()
        self.assertIn("+07:00", repo_res.metadata.get("server_vn_now_iso", ""))
        self.assertEqual(repo_res.metadata.get("expected_utc_offset_minutes"), 420)
        statuses = {c.id: c.status for c in repo_res.checks}
        self.assertEqual(statuses["t04-tz-standard"], "PASS")
        self.assertEqual(statuses["t04-boundary"], "PASS")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "knowledge_base").mkdir(parents=True)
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
            fail_res = run_t04_temporal_timezone(root_dir=root)
            self.assertEqual(fail_res.status, "FAIL")
            fail_statuses = {c.id: c.status for c in fail_res.checks}
            self.assertEqual(fail_statuses["t04-policy-audit"], "FAIL")

    def test_t05_data_leakage_detects_exact_and_near_duplicates_and_honors_pending(self):
        repo_res = run_t05_data_leakage()
        repo_statuses = {c.id: c.status for c in repo_res.checks}
        # Empty header-only real_vi_handwritten.csv and missing nlu_benchmark.csv must report PENDING
        self.assertEqual(repo_statuses["t05-real-vi"], "PENDING")
        self.assertEqual(repo_statuses["t05-nlu-bm"], "PENDING")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "services" / "intent_service" / "src").mkdir(parents=True)
            (root / "data" / "eval").mkdir(parents=True)
            (root / "services" / "intent_service" / "src" / "llm_classifier.py").write_text(
                'INTENT_DESCRIPTIONS = {"track_order": "Tra cứu (ví dụ: \'đơn ORD-1003 đang ở đâu\', \'kiểm tra lại trạng thái đơn hàng giúp tôi\')"}\n',
                encoding="utf-8",
            )
            (root / "data" / "continual_learning_dataset.csv").write_text(
                "customer_query\nphí giao hàng tiêu chuẩn là bao nhiêu vậy shop\n",
                encoding="utf-8",
            )
            (root / "data" / "retrieval_eval.json").write_text(
                json.dumps([{"query_id": "Q1", "query": "don ORD-9999 dang o dau"}]),
                encoding="utf-8",
            )
            (root / "data" / "eval" / "nlu_benchmark.csv").write_text(
                "text,intent\nphí giao hàng tiêu chuẩn là bao nhiêu vậy,shipping_costs\n",
                encoding="utf-8",
            )
            (root / "data" / "eval" / "real_vi_handwritten.csv").write_text(
                "text,intent\n",
                encoding="utf-8",
            )

            leak_res = run_t05_data_leakage(root_dir=root)
            self.assertEqual(leak_res.status, "FAIL")
            leak_statuses = {c.id: c.status for c in leak_res.checks}
            self.assertEqual(leak_statuses["t05-rag-eval"], "FAIL")
            self.assertEqual(leak_statuses["t05-nlu-bm"], "FAIL")
            self.assertEqual(leak_statuses["t05-real-vi"], "PENDING")

    def test_t06_backend_unit_passes_on_repo(self):
        res = run_t06_backend_unit()
        self.assertEqual(res.status, "PASS", f"Expected T-06 PASS, got {res.checks}")
        statuses = {c.id: c.status for c in res.checks}
        self.assertEqual(statuses["t06-normalizer"], "PASS")
        self.assertEqual(statuses["t06-fact-extractor"], "PASS")
        self.assertEqual(statuses["t06-order-tools"], "PASS")
        self.assertEqual(statuses["t06-policy-rollback"], "PASS")

    def test_t07_frontend_unit_passes_on_repo_and_warns_when_frontend_missing(self):
        res = run_t07_frontend_unit()
        self.assertEqual(res.status, "PASS", f"Expected T-07 PASS, got {res.checks}")

        with tempfile.TemporaryDirectory() as tmp:
            missing_res = run_t07_frontend_unit(root_dir=Path(tmp))
            self.assertEqual(missing_res.status, "WARN")

    def test_t08_artifact_loading_checks_corrupted_and_missing_index(self):
        repo_res = run_t08_artifact_loading()
        statuses = {c.id: c.status for c in repo_res.checks}
        self.assertEqual(statuses["t08-corrupted"], "PASS")
        self.assertIn(statuses["t08-rag-index"], {"PASS", "FAIL"})

        with tempfile.TemporaryDirectory() as tmp:
            missing_res = run_t08_artifact_loading(root_dir=Path(tmp))
            missing_statuses = {c.id: c.status for c in missing_res.checks}
            self.assertEqual(missing_statuses["t08-rag-index"], "FAIL")
            self.assertEqual(missing_statuses["t08-corrupted"], "PASS")

    def test_t09_pipeline_smoke_passes_on_repo(self):
        res = run_t09_pipeline_smoke()
        self.assertEqual(res.status, "PASS", f"Expected T-09 PASS, got {res.checks}")
        statuses = {c.id: c.status for c in res.checks}
        self.assertEqual(statuses["t09-rag-smoke"], "PASS")
        self.assertEqual(statuses["t09-ml-smoke"], "PASS")

    def test_gateway_testing_run_endpoint_dispatches_item_and_group(self):
        client = TestClient(gateway_app)
        for iid in ("t-03", "t-06", "t-09"):
            resp_item = client.post("/api/v1/copilot/testing/run", json={"item_id": iid})
            self.assertEqual(resp_item.status_code, 200)
            body = resp_item.json()
            self.assertEqual(body["item_id"], iid)
            self.assertEqual(body["status"], "PASS")

        resp_bad = client.post("/api/v1/copilot/testing/run", json={"item_id": "t-999"})
        self.assertEqual(resp_bad.status_code, 400)

        # Ensure group runner returns all 9 Group 1 items
        group_res = run_testing_group("t-foundations")
        self.assertEqual(
            [i.item_id for i in group_res.items],
            ["t-01", "t-02", "t-03", "t-04", "t-05", "t-06", "t-07", "t-08", "t-09"],
        )
        self.assertEqual(run_testing_item("t-01").code, "T-01")

    def test_slim_gateway_runtime_without_joblib_does_not_crash_t01_to_t09(self):
        with patch.dict(sys.modules, {"joblib": None, "sklearn": None}):
            res_t01 = run_testing_item("t-01")
            res_t06 = run_testing_item("t-06")
            res_t08 = run_testing_item("t-08")
            res_t09 = run_testing_item("t-09")

        self.assertEqual(res_t01.status, "PASS")
        self.assertEqual(res_t06.status, "PASS")
        self.assertEqual(res_t08.status, "WARN")
        self.assertEqual(res_t09.status, "WARN")
        self.assertIn("joblib", res_t08.checks[0].detail.lower())
        self.assertIn("joblib", res_t09.checks[0].detail.lower())


if __name__ == "__main__":
    unittest.main()
