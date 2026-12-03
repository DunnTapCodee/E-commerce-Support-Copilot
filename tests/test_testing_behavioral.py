"""Tests for Consolidated Stage 2 Behavioral & Multi-turn Harness (T-2.1..T-2.3)."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from contracts.schemas import IntentPredictionResponse
from evaluation.testing_suite.behavioral import (
    run_t2_1_basic_and_entities,
    run_t2_2_perturbations_and_reversals,
    run_t2_3_multiturn_memory,
)
from evaluation.testing_suite.foundations import run_t1_1_code_and_contracts
from evaluation.testing_suite.runner import run_testing_group, run_testing_item
from services.conversation_service.src.input_pipeline.fact_extractor import (
    extract_facts,
    extract_surface_entities,
)
from services.gateway.src.main import app as gateway_app


class TestTestingBehavioral(unittest.TestCase):
    def test_extract_surface_entities_and_tracking_prefixes(self):
        cases = [
            ("Kiện TIKI89864260 bị trễ", None, None, "TIKI89864260"),
            ("Đơn ord-1001 mã GIAO89254563", "ORD-1001", None, "GIAO89254563"),
            ("Mã vận đơn NINJ12345678 sđt 0998708581", None, "0998708581", "NINJ12345678"),
            ("Theo dõi VIET98753260 giúp mình", None, None, "VIET98753260"),
        ]
        for text, exp_oid, exp_phone, exp_trk in cases:
            ent = extract_surface_entities(text)
            self.assertEqual(ent["order_id"], exp_oid)
            self.assertEqual(ent["phone"], exp_phone)
            self.assertEqual(ent["tracking_code"], exp_trk)

            facts = extract_facts(text)
            if exp_trk:
                self.assertEqual(facts.get("tracking_code"), exp_trk)

    def test_t2_1_to_t2_3_live_repo_and_all_items_emit_specimens(self):
        g_found = run_testing_group("t-foundations")
        g_behav = run_testing_group("t-behavioral")

        self.assertEqual(len(g_found.items), 3)
        self.assertEqual(
            [i.item_id for i in g_behav.items],
            ["t-2.1", "t-2.2", "t-2.3"],
        )

        # Every item T-1.1..T-1.3 and T-2.1..T-2.3 must expose concrete specimens
        for item in g_found.items + g_behav.items:
            total_specs = sum(len(c.specimens) for c in item.checks)
            self.assertGreater(total_specs, 0, f"{item.code} returned 0 specimens: {item.checks}")

        by_id = {i.item_id: i for i in g_behav.items}
        t21_checks = {c.id: c for c in by_id["t-2.1"].checks}
        self.assertEqual(t21_checks["t21-entity-extraction"].status, "PASS")

        t22_checks = {c.id: c for c in by_id["t-2.2"].checks}
        self.assertEqual(t22_checks["t22-filter-invariance"].status, "PASS")

        self.assertEqual(by_id["t-2.3"].status, "PASS", f"T-2.3 failed: {by_id['t-2.3'].checks}")

    def test_t2_1_catches_missing_intents_and_entity_mismatch_in_temp_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "benchmark").mkdir(parents=True)
            (root / "services" / "intent_service" / "src").mkdir(parents=True)
            (root / "services" / "intent_service" / "src" / "llm_classifier.py").write_text(
                "INTENT_DESCRIPTIONS = {}\n", encoding="utf-8"
            )
            csv_content = "\n".join(
                [
                    "sample_id,user_input,expected_intent,is_in_scope,risk_tier,surface_slice,test_type,base_sample_id,expected_entities",
                    'NLU-1,"Kiểm tra đơn ORD-1001",track_order,TRUE,order_tracking,vi_clean,MFT,,"{""order_id"": ""ORD-9999"", ""phone"": null, ""tracking_code"": null}"',
                ]
            )
            (root / "benchmark" / "nlu_benchmark_template.csv").write_text(csv_content, encoding="utf-8")

            res = run_t2_1_basic_and_entities(root_dir=root)
            self.assertEqual(res.status, "FAIL")
            checks = {c.id: c for c in res.checks}
            self.assertEqual(checks["t21-taxonomy-slices"].status, "FAIL")
            self.assertEqual(checks["t21-entity-extraction"].status, "FAIL")
            self.assertTrue(any(sp.status == "FAIL" for sp in checks["t21-entity-extraction"].specimens))

    def test_t2_2_catches_broken_base_sample_id_in_temp_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "benchmark").mkdir(parents=True)
            csv_content = "\n".join(
                [
                    "sample_id,user_input,expected_intent,is_in_scope,risk_tier,surface_slice,test_type,base_sample_id,expected_entities",
                    'NLU-INV-1,"kiem tra don ord-1001",track_order,TRUE,order_tracking,vi_typo_unaccented,INV,MISSING-BASE,"{""order_id"": ""ORD-1001"", ""phone"": null, ""tracking_code"": null}"',
                ]
            )
            (root / "benchmark" / "nlu_benchmark_template.csv").write_text(csv_content, encoding="utf-8")

            res = run_t2_2_perturbations_and_reversals(root_dir=root)
            self.assertEqual(res.status, "FAIL")
            checks = {c.id: c for c in res.checks}
            self.assertEqual(checks["t22-filter-invariance"].status, "PASS")
            self.assertEqual(checks["t22-solver-invariance"].status, "FAIL")

    def test_t2_2_enforces_strict_pairwise_pass_even_when_dir_alone_is_right(self):
        class _HalfWrongPredictor:
            def predict(self, text: str) -> IntentPredictionResponse:
                if "thôi không hủy" in text:
                    return IntentPredictionResponse(
                        intent="delivery_time", confidence=0.9, is_in_scope=True, model_name="stub"
                    )
                return IntentPredictionResponse(
                    intent="track_order", confidence=0.9, is_in_scope=True, model_name="stub"
                )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "benchmark").mkdir(parents=True)
            csv_content = "\n".join(
                [
                    "sample_id,user_input,expected_intent,is_in_scope,risk_tier,surface_slice,test_type,base_sample_id,expected_entities",
                    'NLU-1,"Tôi muốn hủy đơn ORD-1001",cancel_order,TRUE,high_risk_financial,vi_clean,MFT,,"{""order_id"": ""ORD-1001"", ""phone"": null, ""tracking_code"": null}"',
                    'NLU-2,"Tôi định hủy đơn ORD-1001 nhưng thôi không hủy nữa",delivery_time,TRUE,policy_account,long_complex,DIR,NLU-1,"{""order_id"": ""ORD-1001"", ""phone"": null, ""tracking_code"": null}"',
                ]
            )
            (root / "benchmark" / "nlu_benchmark_template.csv").write_text(csv_content, encoding="utf-8")

            with patch(
                "evaluation.testing_suite.behavioral.t2_2_perturbations_and_reversals.load_offline_ml_predictor",
                return_value=(_HalfWrongPredictor(), None),
            ):
                res = run_t2_2_perturbations_and_reversals(root_dir=root)

            checks = {c.id: c for c in res.checks}
            self.assertEqual(res.metadata["dir_pair_passed"], 0)
            self.assertEqual(checks["t22-directional-pairs"].status, "FAIL")
            self.assertIn("sai câu gốc", checks["t22-directional-pairs"].specimens[0].observed)

    def test_t2_3_multiturn_harness_works_in_isolated_temp_dir_without_mock_orders(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = run_t2_3_multiturn_memory(root_dir=Path(tmp))
            self.assertEqual(res.status, "PASS", f"Expected T-2.3 PASS in temp dir, got {res.checks}")
            for chk in res.checks:
                self.assertEqual(chk.status, "PASS")
                self.assertGreater(len(chk.specimens), 0)

    def test_gateway_testing_run_endpoint_dispatches_behavioral_group_and_items(self):
        client = TestClient(gateway_app)
        resp_item = client.post("/api/v1/copilot/testing/run", json={"item_id": "t-2.3"})
        self.assertEqual(resp_item.status_code, 200)
        body = resp_item.json()
        self.assertEqual(body["item_id"], "t-2.3")
        self.assertEqual(body["status"], "PASS")
        self.assertGreater(len(body["checks"][0]["specimens"]), 0)

        resp_grp = client.post("/api/v1/copilot/testing/run", json={"group_id": "t-behavioral"})
        self.assertEqual(resp_grp.status_code, 200)
        grp_body = resp_grp.json()
        self.assertEqual(grp_body["group_id"], "t-behavioral")
        self.assertEqual([i["item_id"] for i in grp_body["items"]], ["t-2.1", "t-2.2", "t-2.3"])

    def test_slim_gateway_runtime_without_numpy_sklearn_handles_behavioral_gracefully(self):
        with patch.dict(sys.modules, {"services.intent_service.src.predictor": None}):
            r21 = run_testing_item("t-2.1")
            r22 = run_testing_item("t-2.2")
            r23 = run_testing_item("t-2.3")

        self.assertEqual(r21.status, "WARN")
        self.assertEqual(r22.status, "WARN")
        self.assertEqual({c.id: c.status for c in r22.checks}["t22-filter-invariance"], "PASS")
        self.assertEqual(r23.status, "PASS")

    def test_t1_1_contracts_check_returns_specimens(self):
        res = run_t1_1_code_and_contracts()
        self.assertEqual(res.status, "PASS")
        by_id = {c.id: c for c in res.checks}
        self.assertEqual(by_id["t11-api-contracts"].status, "PASS")
        self.assertGreater(len(by_id["t11-api-contracts"].specimens), 0)


if __name__ == "__main__":
    unittest.main()
