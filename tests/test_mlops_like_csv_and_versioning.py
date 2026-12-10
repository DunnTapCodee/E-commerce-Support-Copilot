"""Offline tests for Like-gated continual learning CSV and full-asset release rollback."""
from __future__ import annotations

import csv
import gc
import json
from pathlib import Path

from fastapi.testclient import TestClient

from contracts.continual_learning import read_recent_csv_rows
from contracts.release_config import ReleaseConfigRegistry, get_effective_runtime_config
from contracts.schemas import AuditLogCreate, HumanActionUpdate
from services.telemetry_service.src.database import init_db
from services.telemetry_service.src.repository import TelemetryRepository
import services.telemetry_service.src.main as telemetry_main

ROOT_DIR = Path(__file__).resolve().parent.parent
MOCK_ORDERS_PATH = ROOT_DIR / "data" / "mock_orders.json"


def test_like_dislike_gates_csv_and_syncs_human_action(tmp_path):
    db_path = tmp_path / "telemetry.sqlite3"
    csv_path = tmp_path / "cl_dataset.csv"
    init_db(db_path, MOCK_ORDERS_PATH)
    repo = TelemetryRepository(db_path, MOCK_ORDERS_PATH, csv_path=csv_path)

    try:
        # 1. Insert interaction with dialogue_context & input_type; before Like, CSVs must remain empty
        repo.insert_audit_log(
            AuditLogCreate(
                interaction_id="int-like-1",
                customer_query="SĐT 0912345678 kiểm tra đơn ORD-1002",
                predicted_intent="track_order",
                intent_confidence=0.93,
                guardrail_action="PROCEED_TO_LLM",
                retrieved_doc_ids="POL-SHIP-001",
                raw_draft_text="Đơn ORD-1002 đang được giao đến bạn trong 1-2 ngày.",
                rewritten_query="Kiểm tra trạng thái đơn hàng ORD-1002",
                dialogue_context="Ý ĐỊNH TRƯỚC ĐÓ: track_order | Khách: mình có đơn tai nghe nào k (SĐT 0912345678)",
                input_type="fact_supplement",
                latency_ms=42,
            )
        )
        assert read_recent_csv_rows(limit=20, output_path=csv_path, dataset="correct")["total_rows"] == 0
        assert read_recent_csv_rows(limit=20, output_path=csv_path, dataset="incorrect")["total_rows"] == 0

        # 2. Like Intent -> writes PII-redacted row into correct CSV with dialogue_context
        res_like = repo.update_intent_feedback("int-like-1", "LIKE")
        assert res_like is not None and res_like["csv_synced"] is True
        csv_snapshot = read_recent_csv_rows(limit=20, output_path=csv_path, dataset="correct")
        assert csv_snapshot["total_rows"] == 1
        assert csv_snapshot["verified_rows"] == 1
        row = csv_snapshot["rows"][0]
        assert "0912345678" not in row["raw_user_query"]
        assert "0912345678" not in row["dialogue_context"]
        assert "[REDACTED_PHONE]" in row["raw_user_query"]
        assert "[REDACTED_PHONE]" in row["dialogue_context"]
        assert row["training_input"] == "Kiểm tra trạng thái đơn hàng ORD-1002"
        assert row["input_type"] == "fact_supplement"
        assert row["human_action"] == "PENDING_DRAFT"

        # 3. Draft APPROVE -> updates human_action feature column on CSV row
        ok_act = repo.update_human_action(
            HumanActionUpdate(
                interaction_id="int-like-1",
                action="APPROVE",
                final_text="Đơn ORD-1002 đang được giao đến bạn trong 1-2 ngày.",
                handling_time_ms=2500,
            )
        )
        assert ok_act is True
        csv_after_approve = read_recent_csv_rows(limit=20, output_path=csv_path, dataset="correct")
        assert csv_after_approve["rows"][0]["human_action"] == "APPROVE"

        # 4. Dislike Intent -> removes from correct CSV and moves cleanly into incorrect CSV
        repo.update_intent_feedback("int-like-1", "DISLIKE")
        assert read_recent_csv_rows(limit=20, output_path=csv_path, dataset="correct")["total_rows"] == 0
        inc_snapshot = read_recent_csv_rows(limit=20, output_path=csv_path, dataset="incorrect")
        assert inc_snapshot["total_rows"] == 1
        assert inc_snapshot["rows"][0]["feedback"] == "DISLIKE"
        assert inc_snapshot["rows"][0]["human_action"] == "APPROVE"

        # Clearing feedback (None) removes from both CSVs
        repo.update_intent_feedback("int-like-1", None)
        assert read_recent_csv_rows(limit=20, output_path=csv_path, dataset="correct")["total_rows"] == 0
        assert read_recent_csv_rows(limit=20, output_path=csv_path, dataset="incorrect")["total_rows"] == 0

        # 5. Approve first, Like afterwards -> picks up EDIT human_action immediately
        repo.insert_audit_log(
            AuditLogCreate(
                interaction_id="int-like-2",
                customer_query="Hủy giúp tôi đơn ORD-1002",
                predicted_intent="cancel_order",
                intent_confidence=0.95,
                guardrail_action="DIRECT_REFUND_FORM",
                raw_draft_text="Chuyển tiếp hủy đơn.",
                latency_ms=30,
            )
        )
        repo.update_human_action(
            HumanActionUpdate(
                interaction_id="int-like-2",
                action="EDIT",
                final_text="Dạ đơn ORD-1002 đang vận chuyển nên em chuyển hỗ trợ nhé.",
                handling_time_ms=3100,
            )
        )
        repo.update_intent_feedback("int-like-2", "LIKE")
        csv_2 = read_recent_csv_rows(limit=20, output_path=csv_path)
        assert csv_2["total_rows"] == 1
        assert csv_2["rows"][0]["human_action"] == "EDIT"
        assert csv_2["rows"][0]["intent_label"] == "cancel_order"
    finally:
        repo = None
        gc.collect()


def test_live_asset_versioning_auto_baseline_and_rollback(tmp_path, monkeypatch):
    reg_path = tmp_path / "registry.json"
    bundles_dir = tmp_path / "bundles"
    policies_path = tmp_path / "policies.json"
    csv_path = tmp_path / "cl.csv"
    active_cfg_path = tmp_path / "active_runtime_config.json"

    monkeypatch.setenv("ACTIVE_RUNTIME_CONFIG_PATH", str(active_cfg_path))
    monkeypatch.setenv("DISABLE_CONTINUAL_LEARNING_CSV_EXPORT", "")

    baseline_policies = [
        {"doc_id": "POL-1", "title": "Đổi trả chuẩn", "content": "Đổi trả 30 ngày", "is_active": True}
    ]
    policies_path.write_text(json.dumps(baseline_policies, ensure_ascii=False), encoding="utf-8")
    csv_path.write_text(
        "id,source_strategy,raw_user_query,training_input,intent_label,confidence,human_verified,human_action,created_at\n"
        "id-1,1_standalone,kiem tra don,kiem tra don,track_order,0.95,1,APPROVE,2026-12-09 10:00:00\n",
        encoding="utf-8",
    )

    registry = ReleaseConfigRegistry(
        registry_path=reg_path,
        enable_live_assets=True,
        bundles_dir=bundles_dir,
        policies_path=policies_path,
        csv_path=csv_path,
        active_config_path=active_cfg_path,
    )

    # First list_snapshots auto-seeds v1.0-baseline
    listed = registry.list_snapshots()
    assert listed["active_version_id"] == "v1.0-baseline"
    assert listed["snapshots"][0]["assets"]["policies_total"] == 1
    assert listed["snapshots"][0]["assets"]["csv_rows"] == 1

    # Corrupt/mutate policies + CSV + switch config to ML / tfidf in v1.1
    corrupted_policies = [
        {"doc_id": "POL-BAD", "title": "Chính sách lỗi", "content": "Không cho đổi trả", "is_active": False}
    ]
    policies_path.write_text(json.dumps(corrupted_policies, ensure_ascii=False), encoding="utf-8")
    csv_path.write_text(
        "id,source_strategy,raw_user_query,training_input,intent_label,confidence,human_verified,human_action,created_at\n",
        encoding="utf-8",
    )
    snap_v2 = registry.create_snapshot(
        version_id="v1.1-broken",
        config={"intent_backend": "ml", "retrieval_method": "tfidf", "intent_confidence_threshold": 0.45},
        notes="Broken test edit",
    )
    assert snap_v2["assets"]["policies_active"] == 0
    assert get_effective_runtime_config()["intent_backend"] == "ml"
    assert get_effective_runtime_config()["retrieval_method"] == "tfidf"

    # Rollback to v1.0-baseline -> policies, CSV & runtime config all restore completely
    rb = registry.rollback_to_version(target_version_id="v1.0-baseline", reason="Khôi phục bản gốc")
    assert rb["status"] == "ROLLED_BACK"
    assert rb["restored_assets"]["policies_restored"] is True
    assert rb["restored_assets"]["csv_restored"] is True

    restored_pols = json.loads(policies_path.read_text(encoding="utf-8"))
    assert len(restored_pols) == 1 and restored_pols[0]["doc_id"] == "POL-1"
    assert read_recent_csv_rows(limit=10, output_path=csv_path)["total_rows"] == 1
    assert get_effective_runtime_config()["intent_backend"] == "llm"
    assert get_effective_runtime_config()["retrieval_method"] == "bm25"


def test_telemetry_intent_feedback_and_csv_endpoints(tmp_path, monkeypatch):
    db_path = tmp_path / "tel_api.sqlite3"
    csv_path = tmp_path / "tel_cl.csv"
    init_db(db_path, MOCK_ORDERS_PATH)
    tmp_repo = TelemetryRepository(db_path, MOCK_ORDERS_PATH, csv_path=csv_path)
    tmp_repo.insert_audit_log(
        AuditLogCreate(
            interaction_id="int-api-1",
            customer_query="Chính sách bảo hành ra sao?",
            predicted_intent="warranty_policy",
            intent_confidence=0.91,
            guardrail_action="PROCEED_TO_LLM",
            raw_draft_text="Sản phẩm được bảo hành 12 tháng.",
            latency_ms=55,
        )
    )

    monkeypatch.setattr(telemetry_main, "repo_instance", tmp_repo)
    client = TestClient(telemetry_main.app)

    r_like = client.post("/audit/intent-feedback", json={"interaction_id": "int-api-1", "feedback": "LIKE"})
    assert r_like.status_code == 200
    assert r_like.json()["intent_feedback"] == "LIKE"

    r_csv = client.get("/audit/continual_learning/csv?limit=20&dataset=correct")
    assert r_csv.status_code == 200
    assert r_csv.json()["total_rows"] == 1
    assert r_csv.json()["rows"][0]["intent_label"] == "warranty_policy"

    r_dl_ok = client.get("/audit/continual_learning/download?dataset=correct")
    assert r_dl_ok.status_code == 200
    assert "continual_learning_correct.csv" in r_dl_ok.headers.get("content-disposition", "")
    assert "warranty_policy" in r_dl_ok.text

    # Switch to DISLIKE -> moves to incorrect CSV & downloadable cleanly
    r_dis = client.post("/audit/intent-feedback", json={"interaction_id": "int-api-1", "feedback": "DISLIKE"})
    assert r_dis.status_code == 200
    r_csv_inc = client.get("/audit/continual_learning/csv?limit=20&dataset=incorrect")
    assert r_csv_inc.status_code == 200
    assert r_csv_inc.json()["total_rows"] == 1
    assert r_csv_inc.json()["correct"]["total_rows"] == 0

    r_dl_inc = client.get("/audit/continual_learning/download?dataset=incorrect")
    assert r_dl_inc.status_code == 200
    assert "continual_learning_incorrect.csv" in r_dl_inc.headers.get("content-disposition", "")
    assert "warranty_policy" in r_dl_inc.text

    r_404 = client.post("/audit/intent-feedback", json={"interaction_id": "does-not-exist", "feedback": "LIKE"})
    assert r_404.status_code == 404


def test_chitchat_misclassification_overridden_when_business_intent_confident():
    """When Intent Service returns an in-scope business intent above threshold, chitchat input_type must not trap the session."""
    from contracts.schemas import IntentPredictionResponse
    from services.conversation_service.src.dialogue_state.offline_tracker_fallback import OfflineTrackerFallback
    from services.conversation_service.src.dialogue_state.state import ConversationState

    state = ConversationState(session_id="s-trap", customer_id="demo-customer", active_intent="chitchat_greeting")
    intent_resp = IntentPredictionResponse(
        intent="delivery_time",
        confidence=0.92,
        is_in_scope=True,
        model_name="deepseek-v4.1-flash",
    )
    eff_intent, eff_conf, switched = OfflineTrackerFallback.resolve_transition_offline(
        user_text="đơn hàng tai nghe của mình bao giờ tới",
        input_type="chitchat",
        extracted_facts={},
        ml_intent_resp=intent_resp,
        state=state,
    )
    assert eff_intent == "delivery_time"
    assert eff_conf == 0.92
    assert switched is True
