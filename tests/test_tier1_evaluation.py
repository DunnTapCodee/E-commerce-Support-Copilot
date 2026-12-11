"""Verification tests for Tier-1 Evaluation Runner (BM-NLU, BM-RAG, E-01..E-07) & Gateway API."""
from __future__ import annotations

from fastapi.testclient import TestClient

from evaluation.evaluation_suite.tier1_runner import get_tier1_evaluation_payload
from services.gateway.src import main as gateway_main


def test_tier1_runner_computes_real_metrics_and_zero_expired_leak():
    payload = get_tier1_evaluation_payload(force_refresh=True)

    # Default BM-NLU is human-curated 100 samples + BM-RAG 70 queries
    assert payload["nlu_dataset"] == "human_100"
    assert payload["bm_nlu"]["dataset_path"] == "benchmark/nlu_benchmark_template.csv"
    assert payload["bm_nlu"]["total_samples"] == 100
    assert payload["bm_nlu"]["data_leakage_overlap_count"] == 0
    assert payload["bm_rag"]["corpus"]["total_queries"] == 70
    assert payload["bm_rag"]["corpus"]["coverage_pct"] == 100.0
    assert payload["bm_rag"]["corpus"]["temporal_midnight_boundary_pass"] is True

    # E-01..E-04 on human_100
    assert payload["e01"]["llm"]["macro_f1"] > 0
    assert len(payload["e01"]["per_class"]) == 17
    assert len(payload["e02"]["risk_tiers"]) == 5
    assert len(payload["e02"]["surface_slices"]) == 5
    assert payload["e03"]["llm_dir"]["count"] == 16
    assert len(payload["e03"]["inv_pairs"]) == 15
    assert payload["e04"]["recommended_threshold"] == 0.60
    assert len(payload["e04"]["llm"]["threshold_sweep"]) >= 7
    assert payload["e04"]["ml_calibrated"]["ece"] >= 0.0

    # Optional expanded 790-sample stress-test dataset still accessible
    payload_790 = get_tier1_evaluation_payload(force_refresh=False, nlu_dataset="synthetic_790")
    assert payload_790["nlu_dataset"] == "synthetic_790"
    assert payload_790["bm_nlu"]["total_samples"] >= 700
    assert payload_790["e01"]["llm"]["macro_f1"] > 0

    # E-05 & E-06 RAG Quality + 5-architecture ablation
    prod_bm25 = payload["e05"]["production_bm25"]
    assert prod_bm25["expired_superseded_leak_rate_pct"] == 0.0
    assert prod_bm25["trap_guard_catch_rate_pct"] >= 80.0
    assert prod_bm25["recall_at_3_pct"] >= 90.0
    ablation_keys = {m["method"] for m in payload["e06"]["ablation_methods"]}
    assert {"bm25_prod_tags", "bm25", "tfidf", "dense", "hybrid_rrf", "hybrid_rrf_reranked"}.issubset(ablation_keys)
    assert payload["e06"]["decision_verdict"]["selected_production_method"] == "bm25"

    # E-07 Latency & Cost
    assert payload["e07"]["llm"]["estimated_cost_vnd_per_1k"] > 0
    assert len(payload["e07"]["stage_breakdown"]["stages"]) == 4


def test_gateway_tier1_evaluation_endpoints():
    with TestClient(gateway_main.app) as client:
        r_get = client.get("/api/v1/copilot/evaluation/tier1")
        assert r_get.status_code == 200
        data_get = r_get.json()
        assert data_get["nlu_dataset"] == "human_100"
        assert data_get["overview"]["nlu_total_samples"] == 100
        assert data_get["e05"]["production_bm25"]["expired_superseded_leak_rate_pct"] == 0.0
        assert data_get["bm_rag"]["corpus"]["total_queries"] == 70

        r_790 = client.get("/api/v1/copilot/evaluation/tier1?dataset=synthetic_790")
        assert r_790.status_code == 200
        assert r_790.json()["overview"]["nlu_total_samples"] >= 700

        r_post = client.post("/api/v1/copilot/evaluation/tier1/run")
        assert r_post.status_code == 200
        data_post = r_post.json()
        assert data_post["nlu_dataset"] == "human_100"
        assert len(data_post["e05"]["query_results"]) == 70

        r_cmp_fair = client.get(
            "/api/v1/copilot/evaluation/nlu/compare?model_a=ml_onnx_xlmr_roberta&model_b=ml_tfidf_numpy&dataset=human_100&common_intents_only=true"
        )
        assert r_cmp_fair.status_code == 200
        cmp_fair = r_cmp_fair.json()
        assert cmp_fair["included_samples"] == 86
        assert len(cmp_fair["included_intents"]) == 14
        assert set(cmp_fair["excluded_intents"]) == {"warranty", "create_account", "recover_password"}
        assert cmp_fair["model_a"]["macro_f1"] > cmp_fair["model_b"]["macro_f1"]

        r_cmp_full = client.get(
            "/api/v1/copilot/evaluation/nlu/compare?model_a=ml_onnx_xlmr_roberta&model_b=ml_tfidf_numpy&dataset=human_100&common_intents_only=false"
        )
        assert r_cmp_full.status_code == 200
        cmp_full = r_cmp_full.json()
        assert cmp_full["included_samples"] == 100
        assert len(cmp_full["included_intents"]) == 17
