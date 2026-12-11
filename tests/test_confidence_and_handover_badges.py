"""Tests for LLM clarity-based confidence handling and live-chat/guardrail session badges."""
from __future__ import annotations

from pathlib import Path
import tempfile
from unittest.mock import patch

from contracts.schemas import IntentPredictionResponse
from services.conversation_service.src.dialogue_state.sqlite_state_store import PersistentStateStore
from services.conversation_service.src.dialogue_state.state import ConversationState
from services.gateway.src.guardrails import evaluate_intent_guard
from services.intent_service.src.llm_classifier import LLMIntentClassifier
from services.intent_service.src.predictor import IntentPredictor


def test_llm_classifier_uses_clarity_flag_instead_of_arbitrary_confidence():
    clf = LLMIntentClassifier(api_key="sk-test")
    clear_payload = {
        "choices": [
            {
                "message": {
                    "content": '{"intent": "track_order", "clarity": "clear", "is_in_scope": true, "reasoning": "Khách hỏi đơn"}'
                }
            }
        ]
    }
    ambig_payload = {
        "choices": [
            {
                "message": {
                    "content": '{"intent": "track_order", "clarity": "ambiguous", "is_in_scope": true, "reasoning": "Quá ngắn"}'
                }
            }
        ]
    }
    with (
        patch("services.intent_service.src.llm_classifier.is_external_llm_disabled", return_value=False),
        patch("services.intent_service.src.llm_classifier.get_available_api_keys", return_value=["sk-test"]),
        patch("services.intent_service.src.llm_classifier.call_chat_completion_sync_with_failover", return_value=clear_payload),
    ):
        res_clear = clf._call_openai_compatible("Đơn ORD-1001 đang ở đâu?")
    assert res_clear is not None
    assert res_clear.confidence_source == "llm_clarity"
    assert res_clear.confidence == 1.0

    with (
        patch("services.intent_service.src.llm_classifier.is_external_llm_disabled", return_value=False),
        patch("services.intent_service.src.llm_classifier.get_available_api_keys", return_value=["sk-test"]),
        patch("services.intent_service.src.llm_classifier.call_chat_completion_sync_with_failover", return_value=ambig_payload),
    ):
        res_ambig = clf._call_openai_compatible("cái đó thì sao")
    assert res_ambig is not None
    assert res_ambig.confidence_source == "llm_clarity"
    assert res_ambig.confidence == 0.45

    guard_llm = evaluate_intent_guard(res_ambig)
    assert guard_llm.action_type == "ESCALATE_HUMAN"
    assert "mơ hồ" in guard_llm.reason
    assert "%" not in guard_llm.reason

    ml_resp = IntentPredictionResponse(
        intent="track_order",
        confidence=0.45,
        is_in_scope=True,
        confidence_source="calibrated_ml",
        model_name="tfidf_logreg_numpy_vi",
    )
    guard_ml = evaluate_intent_guard(ml_resp)
    assert guard_ml.action_type == "ESCALATE_HUMAN"
    assert "45%" in guard_ml.reason


def test_ml_predictor_tags_calibrated_ml_source():
    predictor = IntentPredictor(intent_backend="ml")
    res = predictor.predict("Đơn hàng ORD-1001 của tôi đang ở đâu?")
    assert res.confidence_source == "calibrated_ml"


def test_sqlite_state_store_surfaces_live_chat_and_guardrail_metadata():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        store = PersistentStateStore(db_path=Path(tmpdir) / "state.sqlite3")

        s_live = ConversationState(session_id="sess-live", customer_id="CUST-1", is_live_chat=True, active_intent="human_agent")
        store.save(s_live)
        store.set_copilot_draft(
            session_id="sess-live",
            copilot_draft="Đang chuyển nhân viên",
            copilot_response_dict={
                "interaction_id": "i-live",
                "guardrail": {"action_type": "ESCALATE_HUMAN"},
                "intent": {"intent": "human_agent"},
                "generation_mode": "live_chat_handover",
            },
            interaction_id="i-live",
            customer_question="Cho tôi gặp nhân viên",
        )

        s_fin = ConversationState(session_id="sess-fin", customer_id="CUST-2", is_live_chat=False, active_intent="request_refund")
        store.save(s_fin)
        store.set_copilot_draft(
            session_id="sess-fin",
            copilot_draft="Đối soát hoàn tiền",
            copilot_response_dict={
                "interaction_id": "i-fin",
                "guardrail": {"action_type": "DIRECT_REFUND_FORM"},
                "intent": {"intent": "request_refund"},
                "generation_mode": "blocked_financial",
            },
            interaction_id="i-fin",
            customer_question="Hoàn tiền đơn ORD-1002",
        )

        rows = {r["sessionId"]: r for r in store.list_sessions_by_customer()}
        assert rows["sess-live"]["isLiveChat"] is True
        assert rows["sess-live"]["guardrailAction"] == "ESCALATE_HUMAN"
        assert rows["sess-live"]["predictedIntent"] == "human_agent"
        assert rows["sess-live"]["generationMode"] == "live_chat_handover"

        assert rows["sess-fin"]["isLiveChat"] is False
        assert rows["sess-fin"]["guardrailAction"] == "DIRECT_REFUND_FORM"
        assert rows["sess-fin"]["predictedIntent"] == "request_refund"

        details = store.get_full_session_details("sess-live")
        assert details is not None
        assert details["isLiveChat"] is True


def test_live_chat_and_reconciliation_detected_symmetrically_in_both_orders():
    from services.conversation_service.src.policies.response_dispatcher import ResponsePolicyDispatcher

    # Order 1: Already in live chat, customer asks for return_product / request_refund
    refund_resp = IntentPredictionResponse(intent="request_refund", confidence=1.0, is_in_scope=True)
    guard, draft, macro, guidance, mode = ResponsePolicyDispatcher.dispatch(
        user_query="Mình muốn hoàn tiền đơn ORD-1001",
        input_type="new_question",
        intent_resp=refund_resp,
        order_data={"order_id": "ORD-1001", "status": "Delivered"},
        citations=[],
        has_expired_policy=False,
        is_live_chat=True,
    )
    assert guard.allow_llm is False
    assert mode == "live_chat_handover"
    assert macro is not None
    assert "ĐỐI SOÁT" in (guidance or "")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        store = PersistentStateStore(db_path=Path(tmpdir) / "sym.sqlite3")

        # Order A: Turn 1 live_chat -> Turn 2 return_product pending_action
        store.save(ConversationState(session_id="sess-live-then-return", customer_id="C1", is_live_chat=True))
        store.set_copilot_draft(
            session_id="sess-live-then-return",
            copilot_draft="Đang chuyển nhân viên",
            copilot_response_dict={
                "interaction_id": "i-a1",
                "guardrail": {"action_type": "ESCALATE_HUMAN"},
                "intent": {"intent": "human_agent"},
                "generation_mode": "live_chat_handover",
            },
            interaction_id="i-a1",
            customer_question="Cho gặp nhân viên",
        )
        store.set_copilot_draft(
            session_id="sess-live-then-return",
            copilot_draft="Đang chat trực tiếp",
            copilot_response_dict={
                "interaction_id": "i-a2",
                "guardrail": {"action_type": "ESCALATE_HUMAN"},
                "intent": {"intent": "return_product"},
                "pending_action": {"action_id": "act-1", "action_type": "return_product"},
                "generation_mode": "live_chat_handover",
            },
            interaction_id="i-a2",
            customer_question="Tôi muốn hoàn hàng đơn ORD-1001",
        )

        # Order B: Turn 1 refund -> Turn 2 human_agent
        store.save(ConversationState(session_id="sess-refund-then-live", customer_id="C2", is_live_chat=True))
        store.set_copilot_draft(
            session_id="sess-refund-then-live",
            copilot_draft="Đối soát hoàn tiền",
            copilot_response_dict={
                "interaction_id": "i-b1",
                "guardrail": {"action_type": "DIRECT_REFUND_FORM"},
                "intent": {"intent": "request_refund"},
                "generation_mode": "blocked_financial",
            },
            interaction_id="i-b1",
            customer_question="Hoàn tiền đơn ORD-1002",
        )
        store.set_copilot_draft(
            session_id="sess-refund-then-live",
            copilot_draft="Đang chat trực tiếp",
            copilot_response_dict={
                "interaction_id": "i-b2",
                "guardrail": {"action_type": "ESCALATE_HUMAN"},
                "intent": {"intent": "human_agent"},
                "generation_mode": "live_chat_handover",
            },
            interaction_id="i-b2",
            customer_question="Cho gặp nhân viên trực tiếp",
        )

        rows = {r["sessionId"]: r for r in store.list_sessions_by_customer()}
        for sid in ("sess-live-then-return", "sess-refund-then-live"):
            assert rows[sid]["isLiveChat"] is True
            assert rows[sid]["needsReconciliation"] is True


def test_rag_retriever_method_fallback_cascade_to_bm25_and_tfidf():
    from unittest.mock import patch
    from services.rag_service.src.ingestion import load_policy_documents
    from services.rag_service.src.indexer import PolicyVectorIndexer
    from services.rag_service.src.retriever import PolicyRetriever

    docs = load_policy_documents(Path("data/knowledge_base/policies.json"))
    indexer = PolicyVectorIndexer()
    indexer.documents = docs
    corpus = [f"{d.title} {' '.join(getattr(d, 'tags', []) or [])} {d.content}".strip() for d in docs]
    indexer.doc_matrix = indexer.vectorizer.fit_transform(corpus)

    # 1. If heavy neural DenseSearcher fails at init, automatically degrade to BM25
    with patch("services.rag_service.src.search_experiments.DenseSearcher", side_effect=RuntimeError("sentence-transformers missing")):
        retriever = PolicyRetriever(indexer, method="dense")
    assert retriever.active_method == "bm25"
    assert retriever.fallback_used is True
    hits = retriever.retrieve("Chính sách đổi trả hàng", intent="return_policy", top_k=3)
    assert len(hits) > 0
    assert retriever.last_method_used == "bm25"

    # 2. If active BM25 searcher fails at query time, automatically fall back to TF-IDF vector index
    retriever_bm25 = PolicyRetriever(indexer, method="bm25")
    with patch.object(retriever_bm25.searcher, "search", side_effect=RuntimeError("bm25 runtime failure")):
        hits_tfidf = retriever_bm25.retrieve("Chính sách đổi trả hàng", intent="return_policy", top_k=3)
    assert len(hits_tfidf) > 0
    assert retriever_bm25.last_method_used == "tfidf"
    assert retriever_bm25.fallback_used is True
