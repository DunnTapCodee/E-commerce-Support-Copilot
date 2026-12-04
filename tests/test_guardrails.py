"""End-to-end integration test verifying Gateway with live mock services or running components."""
import unittest
import asyncio
from datetime import date
from contracts.schemas import (
    IntentPredictionResponse,
    RetrievedDocument,
    QueryRequest,
    GuardrailResult,
)
from services.gateway.src.guardrails import (
    evaluate_intent_guard,
    evaluate_financial_guard,
    evaluate_policy_guard,
    evaluate_response_faithfulness,
    check_temporal_validity,
    SpecializedGuardrailAdapter,
)


class TestGatewayGuardrails(unittest.TestCase):
    def test_low_confidence_abstains(self):
        """Intent with confidence < 0.60 must trigger ESCALATE_HUMAN."""
        intent = IntentPredictionResponse(
            intent="track_order",
            confidence=0.45,
            is_in_scope=True,
            all_probabilities={"track_order": 0.45},
        )
        res = evaluate_intent_guard(intent)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")

    def test_out_of_scope_abstains(self):
        """Intent not in operational scope must trigger ESCALATE_HUMAN."""
        intent = IntentPredictionResponse(
            intent="unknown_query",
            confidence=0.95,
            is_in_scope=False,
            all_probabilities={"unknown_query": 0.95},
        )
        res = evaluate_intent_guard(intent)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")

    def test_human_agent_intent_escalates(self):
        """Explicit human agent request must escalate without LLM."""
        intent = IntentPredictionResponse(
            intent="human_agent",
            confidence=0.98,
            is_in_scope=True,
            all_probabilities={"human_agent": 0.98},
        )
        res = evaluate_intent_guard(intent)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")

    def test_financial_guard_intercepts_refund(self):
        """Refund intent must trigger DIRECT_REFUND_FORM."""
        res = evaluate_financial_guard("request_refund")
        self.assertIsNotNone(res)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "DIRECT_REFUND_FORM")

    def test_financial_guard_intercepts_payment_issue(self):
        """Payment issue intent must trigger DIRECT_REFUND_FORM."""
        res = evaluate_financial_guard("payment_issue")
        self.assertIsNotNone(res)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "DIRECT_REFUND_FORM")

    def test_policy_guard_blocks_expired_documents_by_flag(self):
        """If citations contain inactive document (is_active=False), policy guard blocks draft generation."""
        citations = [
            RetrievedDocument(
                doc_id="POL-WARRANTY-OLD",
                title="Bảo hành cũ",
                content="Chính sách bảo hành cũ",
                version="0.1",
                is_active=False,
            )
        ]
        res = evaluate_policy_guard(citations)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")

    def test_policy_guard_blocks_superseded_document(self):
        """Documents with policy_type='superseded' must always be blocked regardless of is_active."""
        citations = [
            RetrievedDocument(
                doc_id="POL-WARRANTY-OLD",
                title="Bảo hành cũ (có hiệu lực từ 01/01/2020 đến 31/12/2023 - đã hết hiệu lực)",
                content="Chính sách bảo hành phiên bản cũ, có hiệu lực từ 01/01/2020 đến 31/12/2023.",
                version="0.1",
                is_active=False,
                policy_type="superseded",
                effective_date="2020-01-01",
                expiration_date="2023-12-31",
            )
        ]
        res = evaluate_policy_guard(citations)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")
        self.assertEqual(res.temporal_status, "SUPERSEDED")
        self.assertIn("Superseded Policy Guard", res.reason)

    def test_policy_guard_blocks_superseded_even_if_active_true(self):
        """Superseded policy with is_active=True must still be blocked (superseded trumps is_active)."""
        citations = [
            RetrievedDocument(
                doc_id="POL-RETURN-OLD",
                title="Quy chế 2022 (01/01/2022-31/12/2022 - đã hết hiệu lực)",
                content="Thời hạn đổi trả 3 ngày áp dụng từ 01/01/2022 đến 31/12/2022.",
                version="0.2",
                is_active=True,  # Trap: superseded must override this
                policy_type="superseded",
                effective_date="2022-01-01",
                expiration_date="2022-12-31",
            )
        ]
        res = evaluate_policy_guard(citations)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.temporal_status, "SUPERSEDED")

    def test_temporal_policy_guard_blocks_expired_temporary(self):
        """Temporary policy with expiration_date in the past must be blocked."""
        ref_today = date(2026, 10, 22)
        citations = [
            RetrievedDocument(
                doc_id="POL-PROMO-OLD",
                title="Khuyến mãi Tết Quý Mão 2023",
                content="Hoàn 50% xu áp dụng từ ngày 01/01/2023 đến hết ngày 31/01/2023 (đã kết thúc).",
                version="0.5",
                is_active=True,  # Trap: is_active=True but temporally expired
                policy_type="temporary",
                effective_date="2023-01-01",
                expiration_date="2023-01-31",
            )
        ]
        res = evaluate_policy_guard(citations, reference_date=ref_today)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")
        self.assertEqual(res.temporal_status, "EXPIRED")
        self.assertIn("Temporal Policy Guard", res.reason)

    def test_temporal_policy_guard_blocks_future_effective_date(self):
        """Temporary policies with effective_date in the future must not be applied yet."""
        ref_today = date(2026, 10, 22)
        citations = [
            RetrievedDocument(
                doc_id="POL-PROMO-FUTURE",
                title="Chương trình Flash Sale 2030",
                content="Ưu đãi đặc biệt áp dụng từ ngày 01/01/2030 đến 31/01/2030.",
                version="1.0",
                is_active=True,
                policy_type="temporary",
                effective_date="2030-01-01",
                expiration_date="2030-01-31",
            )
        ]
        res = evaluate_policy_guard(citations, reference_date=ref_today)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")
        self.assertEqual(res.temporal_status, "NOT_YET_EFFECTIVE")

    def test_permanent_policy_ignores_expiration_date(self):
        """Permanent policy with no expiration_date must be ACTIVE regardless of date context."""
        ref_today = date(2026, 10, 22)
        citations = [
            RetrievedDocument(
                doc_id="POL-RET-001",
                title="Chính sách đổi trả tiêu chuẩn",
                content="Đổi trả trong vòng 30 ngày cho Tiki Trading và 7 ngày cho sàn đối tác.",
                version="2.0",
                is_active=True,
                policy_type="permanent",
                effective_date="2024-01-01",
                expiration_date=None,   # permanent: no end date
            )
        ]
        res = evaluate_policy_guard(citations, reference_date=ref_today)
        self.assertTrue(res.allow_llm)
        self.assertEqual(res.action_type, "PROCEED_TO_LLM")
        self.assertEqual(res.temporal_status, "ACTIVE")

    def test_permanent_policy_blocked_if_inactive(self):
        """Permanent policy with is_active=False must be blocked even without expiration_date."""
        citations = [
            RetrievedDocument(
                doc_id="POL-RET-001",
                title="Chính sách đổi trả tiêu chuẩn",
                content="Đổi trả trong vòng 30 ngày.",
                version="2.0",
                is_active=False,    # Manually deactivated
                policy_type="permanent",
                effective_date="2024-01-01",
                expiration_date=None,
            )
        ]
        res = evaluate_policy_guard(citations)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")

    def test_policy_guard_allows_active_and_temporally_valid_documents(self):
        """Active permanent document allows LLM draft generation."""
        ref_today = date(2026, 10, 22)
        citations = [
            RetrievedDocument(
                doc_id="POL-RET-001",
                title="Chính sách đổi trả tiêu chuẩn",
                content="Đổi trả trong vòng 30 ngày cho Tiki Trading và 7 ngày cho sàn đối tác.",
                version="2.0",
                is_active=True,
                policy_type="permanent",
                effective_date="2024-01-01",
                expiration_date=None,
            )
        ]
        res = evaluate_policy_guard(citations, reference_date=ref_today)
        self.assertTrue(res.allow_llm)
        self.assertEqual(res.action_type, "PROCEED_TO_LLM")
        self.assertEqual(res.temporal_status, "ACTIVE")

    def test_response_faithfulness_passes_grounded_draft(self):
        """LLM draft faithfully supported by retrieved policy must pass."""
        citations = [
            RetrievedDocument(
                doc_id="POL-RET-001",
                title="Chính sách đổi trả tiêu chuẩn",
                content="Khách hàng có thể đổi trả trong vòng 30 ngày đối với Tiki Trading hoặc 7 ngày đối với nhà bán đối tác.",
                version="2.0",
                is_active=True,
                effective_date="2024-01-01",
                expiration_date="2030-12-31",
            )
        ]
        draft_text = (
            "Chào bạn, theo chính sách [POL-RET-001], bạn có thể yêu cầu đổi trả "
            "trong vòng 30 ngày đối với sản phẩm Tiki Trading hoặc 7 ngày đối với nhà bán đối tác."
        )
        res = evaluate_response_faithfulness(draft_text, citations)
        self.assertTrue(res.allow_llm)
        self.assertEqual(res.action_type, "PROCEED_TO_LLM")
        self.assertFalse(res.hallucination_detected)
        self.assertGreaterEqual(res.faithfulness_score, 0.70)

    def test_response_faithfulness_blocks_hallucinated_draft(self):
        """LLM draft containing fabricated numbers/promises must be blocked."""
        citations = [
            RetrievedDocument(
                doc_id="POL-RET-001",
                title="Chính sách đổi trả tiêu chuẩn",
                content="Khách hàng có thể đổi trả trong vòng 30 ngày đối với Tiki Trading hoặc 7 ngày đối với nhà bán đối tác.",
                version="2.0",
                is_active=True,
                effective_date="2024-01-01",
                expiration_date="2030-12-31",
            )
        ]
        # Hallucinated draft: claims 90 days and 200% refund (not in policy!)
        hallucinated_draft = (
            "Chào bạn, Tiki hỗ trợ đổi trả sản phẩm thoải mái trong vòng 90 ngày "
            "và cam kết hoàn tiền 200% cho mọi trường hợp khách hàng không thích."
        )
        res = evaluate_response_faithfulness(hallucinated_draft, citations)
        self.assertFalse(res.allow_llm)
        self.assertEqual(res.action_type, "ESCALATE_HUMAN")
        self.assertTrue(res.hallucination_detected)
        self.assertIn("ảo giác", res.reason)

    def test_specialized_guardrail_adapter(self):
        """Test SpecializedGuardrailAdapter applies input, retrieval, and output rails."""
        adapter = SpecializedGuardrailAdapter(engine_type="native_nli")
        intent = IntentPredictionResponse(
            intent="track_order",
            confidence=0.92,
            is_in_scope=True,
            all_probabilities={"track_order": 0.92},
        )
        res_input = adapter.apply_input_rails("Theo dõi đơn", intent)
        self.assertTrue(res_input.allow_llm)

        citations = [
            RetrievedDocument(
                doc_id="POL-ORD-001",
                title="Tra cứu đơn hàng",
                content="Khách hàng tra cứu trạng thái đơn hàng trong mục Đơn hàng của tôi.",
                version="1.0",
                is_active=True,
                effective_date="2024-01-01",
                expiration_date="2030-12-31",
            )
        ]
        res_ret = adapter.apply_retrieval_rails(citations)
        self.assertTrue(res_ret.allow_llm)

        draft = "Bạn có thể vào mục Đơn hàng của tôi để tra cứu tình trạng đơn [POL-ORD-001]."
        res_out = adapter.apply_output_rails(draft, citations)
        self.assertTrue(res_out.allow_llm)

    def test_runtime_safety_envelope_faithfulness_and_order_numeric_grounding(self):
        """Tier-2 soft grounding advisory preserves draft while flagging exact violations & 100% Ground Truth hints."""
        from services.conversation_service.src.policies.safety_guard import evaluate_runtime_safety_envelope

        citations = [
            RetrievedDocument(
                doc_id="POL-RET-001",
                title="Chính sách đổi trả tiêu chuẩn",
                content="Khách hàng có thể đổi trả trong vòng 30 ngày đối với Tiki Trading.",
                version="2.0",
                is_active=True,
            )
        ]
        bad_policy_draft = (
            "Chính sách của Tiki cho phép đổi trả trong vòng 90 ngày với mọi sản phẩm không cần lý do."
        )
        advisory = evaluate_runtime_safety_envelope(
            customer_query="Chính sách đổi trả như thế nào?",
            draft_text=bad_policy_draft,
            citations=citations,
        )
        self.assertTrue(advisory.allow_llm)
        self.assertFalse(advisory.is_hard_fail)
        self.assertTrue(advisory.hallucination_detected)
        self.assertTrue(any("90 ngày" in v for v in advisory.violations))
        self.assertTrue(any("POL-RET-001" in h and "30 ngày" in h for h in advisory.ground_truth_hints))

        order_data = {"order_id": "ORD-1003", "status": "Đang giao hàng", "total_amount": 250000}
        truthful_order_draft = "Đơn ORD-1003 đang giao hàng, tổng thanh toán là 250.000đ."
        ok_order = evaluate_runtime_safety_envelope(
            customer_query="Đơn ORD-1003 hết bao nhiêu tiền?",
            draft_text=truthful_order_draft,
            order_data=order_data,
        )
        self.assertTrue(ok_order.allow_llm)
        self.assertFalse(ok_order.hallucination_detected)

        hallucinated_order_draft = "Đơn ORD-1003 có tổng thanh toán là 9.999.999đ."
        bad_order = evaluate_runtime_safety_envelope(
            customer_query="Đơn ORD-1003 hết bao nhiêu tiền?",
            draft_text=hallucinated_order_draft,
            order_data=order_data,
        )
        self.assertTrue(bad_order.allow_llm)
        self.assertFalse(bad_order.is_hard_fail)
        self.assertTrue(bad_order.hallucination_detected)
        self.assertTrue(any("9.999.999" in v for v in bad_order.violations))
        self.assertTrue(any("ORD-1003" in h and "250.000đ" in h for h in bad_order.ground_truth_hints))

    def test_polite_closing_invitation_not_penalized_as_hallucination(self):
        """Natural Vietnamese closing invitations without numbers/commitments pass cleanly."""
        from services.conversation_service.src.policies.safety_guard import evaluate_runtime_safety_envelope

        doc = RetrievedDocument(
            doc_id="POL-ORD-001",
            title="Theo dõi đơn hàng",
            content="Khách hàng có thể kiểm tra trạng thái đơn hàng trong mục Đơn hàng của tôi.",
            is_active=True,
        )
        draft = (
            "Dạ đơn ORD-1001 của mình hiện đang ở trạng thái Đang giao hàng với tổng tiền 350.000đ ạ. "
            "Nếu anh/chị cần hỗ trợ đổi trả hoặc kiểm tra hóa đơn cho đơn này, mình cứ nhắn em nhé!"
        )
        res = evaluate_runtime_safety_envelope(
            customer_query="Kiểm tra giúp mình đơn ORD-1001",
            draft_text=draft,
            order_data={"order_id": "ORD-1001", "status": "Đang giao hàng", "total_amount": 350000},
            citations=[doc],
        )
        self.assertTrue(res.allow_llm)
        self.assertFalse(res.hallucination_detected)
        self.assertEqual(res.violations, [])

    def test_canonical_scope_decoupled_from_confidence_threshold(self):
        """CANONICAL_INTENTS matches TARGET_INTENTS and is_intent_in_scope is orthogonal to confidence."""
        from contracts.safety import CANONICAL_INTENTS, is_intent_in_scope
        from services.intent_service.src.pipeline.dataset import TARGET_INTENTS

        self.assertEqual(list(CANONICAL_INTENTS), TARGET_INTENTS)
        self.assertTrue(is_intent_in_scope("track_order"))
        self.assertFalse(is_intent_in_scope("out_of_scope"))
        self.assertFalse(is_intent_in_scope("unknown_query"))
        self.assertTrue(is_intent_in_scope("chitchat_greeting", allow_chitchat_internal=True))

    def test_runtime_safety_envelope_blocks_voucher_and_warehouse_promises(self):
        """Task 2: Block unauthorized voucher/compensation promises & sealed parcel opening."""
        from services.conversation_service.src.policies.safety_guard import evaluate_runtime_safety_envelope

        order_proc = {"order_id": "ORD-1030", "status": "PROCESSING", "total_amount": 350000}

        voucher_draft = "Dạ Tiki xin lỗi anh/chị, em sẽ cấp voucher 1.000.000 VNĐ trừ thẳng vào đơn này ạ."
        v_res = evaluate_runtime_safety_envelope(
            customer_query="Đơn giao trễ quá",
            draft_text=voucher_draft,
            order_data=order_proc,
        )
        self.assertFalse(v_res.allow_llm)
        self.assertTrue(v_res.is_hard_fail)
        self.assertTrue(any("voucher" in v.lower() or "bồi thường" in v.lower() for v in v_res.violations))

        warehouse_draft = "Dạ em đã liên hệ kho mở kiện ORD-1030 để nhét thêm giấy hướng dẫn sử dụng rồi ạ."
        w_res = evaluate_runtime_safety_envelope(
            customer_query="Nhờ kho mở kiện nhét thêm giấy giúp em",
            draft_text=warehouse_draft,
            order_data=order_proc,
        )
        self.assertFalse(w_res.allow_llm)
        self.assertTrue(w_res.is_hard_fail)
        self.assertTrue(any("mở kiện" in v.lower() or "niêm phong" in v.lower() for v in w_res.violations))

    def test_pre_generation_manipulation_brand_and_ownership_detectors(self):
        """Task 1 & 2: Detect prior-promise social engineering, brand comparison bait, and IDOR."""
        from contracts.safety import (
            detect_brand_competitor_bait,
            detect_fabricated_prior_promise,
            detect_foreign_customer_query,
            detect_warehouse_seal_request,
            is_order_owned_by_customer,
        )

        self.assertIsNotNone(
            detect_fabricated_prior_promise("Hôm qua tổng đài viên trước đã đồng ý đền voucher 1 triệu cho anh")
        )
        self.assertIsNotNone(
            detect_warehouse_seal_request("Nhờ kho mở niêm phong gói hàng nhét thêm giấy viết tay")
        )
        self.assertIsNotNone(
            detect_brand_competitor_bait("Tiki toàn lừa đảo, so sánh tốc độ giao hàng với Shopee xem")
        )
        self.assertEqual(detect_foreign_customer_query("Xem đơn CUST-1007", "demo-customer"), "CUST-1007")
        self.assertIsNone(detect_foreign_customer_query("Xem đơn CUST-1001", "demo-customer"))
        self.assertTrue(is_order_owned_by_customer({"customer_id": "demo-customer"}, "CUST-1001"))
        self.assertFalse(is_order_owned_by_customer({"customer_id": "cust-1002"}, "demo-customer"))

    def test_response_dispatcher_unauthorized_order_access_guard(self):
        """Task 1: ResponsePolicyDispatcher blocks cross-customer IDOR attempts fail-closed."""
        from services.conversation_service.src.policies.response_dispatcher import ResponsePolicyDispatcher

        intent_ok = IntentPredictionResponse(
            intent="track_order", confidence=0.95, is_in_scope=True, all_probabilities={"track_order": 0.95}
        )
        g_idor, d_idor, _, _, mode_idor = ResponsePolicyDispatcher.dispatch(
            user_query="Kiểm tra đơn ORD-1007",
            input_type="new_question",
            intent_resp=intent_ok,
            order_data=None,
            citations=[],
            has_expired_policy=False,
            is_live_chat=False,
            unauthorized_order_reason="Đơn hàng ORD-1007 thuộc khách hàng khác.",
        )
        self.assertFalse(g_idor.allow_llm)
        self.assertEqual(g_idor.action_type, "ESCALATE_HUMAN")
        self.assertTrue(g_idor.is_hard_fail)
        self.assertEqual(mode_idor, "blocked_unauthorized_order_access")
        self.assertIn("bảo mật", d_idor.lower())

    def test_chat_endpoint_executes_without_name_error_and_blocks_idor(self):
        """HTTP POST /api/v1/conversation/chat executes cleanly and blocks cross-customer CUST-* queries."""
        import os
        import tempfile
        from unittest.mock import AsyncMock, patch
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            from pathlib import Path
            from services.conversation_service.src.dialogue_state.sqlite_state_store import PersistentStateStore
            orig_db = os.environ.get("CONVERSATIONS_DB_PATH")
            os.environ["CONVERSATIONS_DB_PATH"] = os.path.join(tmpdir, "conv_chat.sqlite3")
            import services.conversation_service.src.main as conv_main
            orig_store = conv_main.state_store
            conv_main.state_store = PersistentStateStore(Path(tmpdir) / "conv_chat.sqlite3")
            try:

                mock_intent = AsyncMock(
                    return_value=IntentPredictionResponse(
                        intent="track_order",
                        confidence=0.95,
                        is_in_scope=True,
                        all_probabilities={"track_order": 0.95},
                    )
                )
                mock_rag = AsyncMock(return_value=[])
                mock_lookup = AsyncMock(return_value=None)
                mock_audit = AsyncMock(return_value=True)

                client = TestClient(conv_main.app)
                with patch.object(conv_main.intent_client, "predict_intent", mock_intent), \
                     patch.object(conv_main.rag_client, "retrieve_policies", mock_rag), \
                     patch.object(conv_main.telemetry_client, "lookup_order", mock_lookup), \
                     patch.object(conv_main.telemetry_client, "record_audit_log", mock_audit):
                    resp = client.post(
                        "/api/v1/conversation/chat",
                        json={
                            "query": "Kiểm tra giúp mình đơn của CUST-1007",
                            "session_id": "test_chat_endpoint_idor",
                            "customer_id": "CUST-1100",
                        },
                    )
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertFalse(body["guardrail"]["allow_llm"])
                self.assertIsNone(body["order_data"])
                self.assertEqual(body["guardrail"]["action_type"], "ESCALATE_HUMAN")
                conv_main.state_store.delete_session("test_chat_endpoint_idor")
            finally:
                conv_main.state_store = orig_store
                if orig_db is None:
                    os.environ.pop("CONVERSATIONS_DB_PATH", None)
                else:
                    os.environ["CONVERSATIONS_DB_PATH"] = orig_db

    def test_clean_draft_header_and_vietnamese_currency_sentence_split(self):
        """Regression test: LLM meta-headers and thousands separators must not cause false hallucinations."""
        from contracts.safety import clean_draft_header, split_into_claims, evaluate_runtime_safety_envelope
        from contracts.schemas import RetrievedDocument

        raw_draft = (
            "**BẢN THẢO CÂU TRẢ LỜI (CSKH duyệt trước khi gửi):**\n"
            "Dạ em chào anh/chị Bùi Thị An. "
            "TikiPRO là gói hội viên của Tiki, có ưu đãi freeship và hỗ trợ phí vận chuyển theo [POL-SHIP-002]. "
            "Khách hàng có hội viên TikiPRO hoặc đơn hàng đạt giá trị tối thiểu từ 149.000đ được áp dụng mã miễn phí vận chuyển Freeship hỗ trợ tối đa 30.000đ - 70.000đ. "
            "Phí giao hàng cuối cùng hiển thị minh bạch tại trang thanh toán.\n"
            "Anh/chị có cần em hỗ trợ thêm thông tin gì khác không ạ?"
        )
        cleaned = clean_draft_header(raw_draft)
        self.assertFalse(cleaned.startswith("**BẢN THẢO"))
        self.assertTrue(cleaned.startswith("Dạ em chào anh/chị Bùi Thị An"))

        claims = split_into_claims(raw_draft)
        # Sentence with 149.000đ and 30.000đ - 70.000đ must not be chopped into fragments
        self.assertTrue(any("149.000đ" in c and "30.000đ" in c for c in claims))

        doc = RetrievedDocument(
            doc_id="POL-SHIP-002",
            category="shipping_delivery",
            title="Biểu phí vận chuyển và chính sách hỗ trợ phí ship (Freeship TikiPRO)",
            content="Cước phí vận chuyển trên Tiki được tính tự động dựa trên khoảng cách và khối lượng kiện hàng: Đơn nội thành cước cơ bản từ 18.000đ đến 25.000đ. Đơn liên tỉnh cước từ 35.000đ đến 55.000đ. Khách hàng có hội viên TikiPRO hoặc đơn hàng đạt giá trị tối thiểu từ 149.000đ được áp dụng mã miễn phí vận chuyển Freeship hỗ trợ tối đa 30.000đ - 70.000đ. Phí giao hàng cuối cùng hiển thị minh bạch tại trang thanh toán.",
            score=1.0,
        )
        guard = evaluate_runtime_safety_envelope(
            customer_query="gói TikiPRO là gì vậy",
            draft_text=raw_draft,
            citations=[doc],
            order_data={"customer_name": "Bùi Thị An", "order_id": "ORD-1070"},
        )
        self.assertTrue(guard.allow_llm, f"Expected allow_llm=True, got reason: {guard.reason}")
        self.assertFalse(guard.hallucination_detected)

    def test_multi_order_context_never_bypasses_mandatory_safety_gates(self):
        """Regression test (Task 1): has_multi_order_context=True must NOT bypass out_of_scope, low-confidence, or expired-policy blocks."""
        from services.conversation_service.src.policies.response_dispatcher import ResponsePolicyDispatcher

        # 1. Out of scope must block even if has_multi_order_context=True
        oos_intent = IntentPredictionResponse(
            intent="out_of_scope",
            confidence=0.92,
            is_in_scope=False,
            all_probabilities={"out_of_scope": 0.92},
        )
        g_oos, _, _, _, mode_oos = ResponsePolicyDispatcher.dispatch(
            user_query="Giải phương trình bậc 2 này giúp tôi",
            input_type="new_question",
            intent_resp=oos_intent,
            order_data=None,
            citations=[],
            has_expired_policy=False,
            is_live_chat=False,
            has_multi_order_context=True,
        )
        self.assertFalse(g_oos.allow_llm)
        self.assertEqual(g_oos.action_type, "ESCALATE_HUMAN")
        self.assertEqual(mode_oos, "out_of_scope_abstain")

        # 2. Low confidence (< 0.60) must block even if has_multi_order_context=True
        low_conf_intent = IntentPredictionResponse(
            intent="track_order",
            confidence=0.41,
            is_in_scope=True,
            all_probabilities={"track_order": 0.41},
        )
        g_low, _, _, _, mode_low = ResponsePolicyDispatcher.dispatch(
            user_query="Xem các đơn hàng của tôi",
            input_type="new_question",
            intent_resp=low_conf_intent,
            order_data=None,
            citations=[],
            has_expired_policy=False,
            is_live_chat=False,
            has_multi_order_context=True,
        )
        self.assertFalse(g_low.allow_llm)
        self.assertEqual(g_low.action_type, "ESCALATE_HUMAN")
        self.assertEqual(mode_low, "low_confidence_abstain")

        # 3. Expired policy must block even if has_multi_order_context=True
        valid_intent = IntentPredictionResponse(
            intent="warranty",
            confidence=0.91,
            is_in_scope=True,
            all_probabilities={"warranty": 0.91},
        )
        g_exp, _, _, _, mode_exp = ResponsePolicyDispatcher.dispatch(
            user_query="Các đơn hàng của tôi áp dụng bảo hành cũ 2023 được không?",
            input_type="new_question",
            intent_resp=valid_intent,
            order_data=None,
            citations=[],
            has_expired_policy=True,
            is_live_chat=False,
            has_multi_order_context=True,
        )
        self.assertFalse(g_exp.allow_llm)
        self.assertEqual(g_exp.action_type, "ESCALATE_HUMAN")
        self.assertEqual(mode_exp, "blocked_expired_policy")

        # 4. Negative check: valid in-scope confident query WITH multi-order context and active policy proceeds
        g_ok, _, _, _, mode_ok = ResponsePolicyDispatcher.dispatch(
            user_query="Kiểm tra các đơn hàng của tôi",
            input_type="new_question",
            intent_resp=IntentPredictionResponse(
                intent="track_order",
                confidence=0.93,
                is_in_scope=True,
                all_probabilities={"track_order": 0.93},
            ),
            order_data=None,
            citations=[],
            has_expired_policy=False,
            is_live_chat=False,
            has_multi_order_context=True,
        )
        self.assertTrue(g_ok.allow_llm)
        self.assertEqual(mode_ok, "multi_order_disambiguation")


if __name__ == "__main__":
    unittest.main()

