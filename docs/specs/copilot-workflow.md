# Đặc tả: Luồng Xử lý Copilot Đầu-Cuối (`SPEC-WF-001`)

> **Requirements liên kết:** `BR-001`..`BR-006`, `FR-UI-003`, `FR-UI-004`, `FR-DLG-001`, `FR-DLG-002`, `FR-RAG-001`, `FR-RAG-002`, `FR-ORD-001`, `FR-TEL-001`, `NFR-TIME-001`, `NFR-REL-001`, `SC-001`..`SC-007`
> **ADRs liên kết:** [ADR-001](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md), [ADR-002](../decisions/ADR-002-intent-llm-primary-ml-fallback.md), [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md), [ADR-004](../decisions/ADR-004-tls-verification-default-enabled.md)
> **Modules chính (`Observed`):** `services/gateway/src/main.py`, `clients.py`, `guardrails.py`; `services/conversation_service/src/main.py`, `policies/response_dispatcher.py`, `policies/copilot_draft_engine.py`, `policies/safety_guard.py`, `dialogue_state/sqlite_state_store.py`; `services/rag_service/src/main.py`, `retriever.py`, `generator.py`; `services/telemetry_service/src/repository.py`

---

## 1. Entrypoints & Contracts (`Observed Implementation`)

| Endpoint (Gateway `:8000`) | Đích chính (Primary Target) | Hành vi Fallback | Output Contract |
| --- | --- | --- | --- |
| `POST /api/v1/copilot/fast_ack` | `conversation_service /api/v1/conversation/fast_ack` | Câu đệm tiếng Việt tức thời dạng JSON | `{status, session_id, customer_acknowledgement, intent}` |
| `POST /api/v1/copilot/query` | `conversation_service /api/v1/conversation/chat` | Pipeline suy giảm độc lập tại Gateway (`intent` -> `order` -> `guardrails` -> `rag /retrieve` -> `rag /generate`) | `GatewayResponse` |
| `POST /api/v1/copilot/query_stream` | `conversation_service /api/v1/conversation/chat_stream` (SSE) | Tổng hợp chuỗi sự kiện SSE `meta`, 1 `token`, `done` từ `process_copilot_query()` | `text/event-stream` (`event: meta`, `token`, `done`) |
| `POST /api/v1/copilot/action` | `telemetry_service /audit/action` | Trả `HTTP 500` nếu telemetry lỗi | `{status: "recorded", interaction_id}` |

*Đồng bộ Contract (`Confirmed` / `Observed`, đã chốt `OD-007`):* `conversation_service` chỉ truyền đúng các trường chuẩn của `GatewayResponse` (bỏ các kwargs dư `session_id`/`latency_ms`) và trả `retrieval_status` thuộc `{"SUFFICIENT", "INSUFFICIENT_EVIDENCE", "EMPTY_RETRIEVAL"}`. `frontend/src/types/index.ts` khớp đầy đủ với các trường tùy chọn `retrieval_status`, `circuit_breaker_tripped`, `is_hard_fail`, `violations`, `all_probabilities`, và `handover_session` khớp `/api/v1/conversation/handover`.

---

## 2. Quy tắc Xử lý Luồng Chính (`Conversation Service`)

1. **Quản lý Session & Liên kết Đơn hàng Sớm (`Observed Implementation`):**
   - Nạp/tạo session trong `copilot_conversations.sqlite3` (`PersistentStateStore`, timestamp ISO `+07:00`, hàng đợi FIFO `copilot_draft_queue`).
   - Tra cứu đơn hàng giới hạn nghiêm ngặt theo `customer_id` qua các helper sở hữu trong `contracts/safety.py` (`canonical_customer_ids`, `is_order_owned_by_customer`, `detect_foreign_customer_query`), gọi `telemetry_service GET /orders/{active_order_id or customer_id}?customer_id=...` hoặc `OrderTools` cục bộ (`customer_id=...`). Mọi `CUST-*` lạ, `ORD-*` lạ hoặc khớp sản phẩm ngoài tài khoản đều bị chặn (`blocked_unauthorized_order_access`).
2. **Tiền xử lý Song song (`asyncio.gather`):**
   - `InputClassifier.classify_utterance()` -> `(input_type, new_facts, input_conf)`
   - `IntentServiceClient.predict_intent(targeted_query)` -> `IntentPredictionResponse`
   - `QueryRewriter.rewrite_query()` -> `(rewritten_query, rewrite_method)`
3. **Chốt chặn Fail-Closed cho Intent (`Confirmed Requirement` / `Observed Implementation`):**
   - Nếu `intent_client` lỗi HOẶC trả `model_name == "unavailable_fallback"` HOẶC (`intent == "unknown_query"` và `not is_in_scope`): bỏ qua kế thừa `IntentTracker` và đặt `final_intent_resp` thành `unknown_query` (`0.0`, `is_in_scope=False`, `model_name="unavailable_fallback"`).
   - Ngược lại, chạy `IntentTracker.resolve_intent_transition()` và cập nhật `state.active_intent`.
4. **Truy xuất Chính sách (`Observed Implementation`):**
   - Trừ khi `input_type == "chitchat"` hoặc `state.is_live_chat`: gọi `rag_service POST /retrieve` (trả về mảng JSON `List[RetrievedDocument]`). Ghi nhận `has_expired_policy = any(not doc.is_active for doc in citations)`.
5. **Điều phối Chính sách Phản hồi (`ResponsePolicyDispatcher.dispatch`, theo thứ tự ưu tiên):**
   - **Case -1 (`Observed`):** Khớp regex Prompt Injection -> `allow_llm=False`, `ESCALATE_HUMAN`, `is_hard_fail=True`, `blocked_security_guard`.
   - **Case -0.5 (`Observed`):** Truy cập chéo đơn hàng / IDOR (`unauthorized_order_reason`) -> `allow_llm=False`, `ESCALATE_HUMAN`, `is_hard_fail=True`, `blocked_unauthorized_order_access`.
   - **Case -0.2 (`Observed`):** Bịa cam kết đền bù từ nhân viên cũ (`blocked_manipulation_guard`, `is_hard_fail=True`), yêu cầu mở niêm phong kiện hàng tại kho (`blocked_warehouse_guard`, `is_hard_fail=True`), hoặc bẫy so sánh đối thủ/công kích thương hiệu (`blocked_brand_sensitivity`, phản hồi trung lập trích `[POL-BRAND-001]` kèm cảnh báo nhạy cảm cho nhân viên), được kiểm tra trước Chitchat/`human_agent`.
   - **Case 0 (`Observed`):** Chitchat (`greeting`/`thanks`/`confirm`) -> `allow_llm=False`, `CHITCHAT_RESPONSE`, trả lời macro tức thì.
   - **Case 1 (`Observed`):** `intent == "human_agent"` hoặc `is_live_chat` -> `allow_llm=False`, `ESCALATE_HUMAN`, `live_chat_handover`.
   - **Case 2 (`Observed`):** `intent in FINANCIAL_INTENTS` (`request_refund`, `payment_issue`) -> `allow_llm=False`, `DIRECT_REFUND_FORM`, `blocked_financial`.
   - **Case 2b (`Observed`):** `out_of_scope` hoặc từ khóa ngoài phạm vi -> `allow_llm=False`, `ESCALATE_HUMAN`, `out_of_scope_abstain`.
   - **Case 3a (`Confirmed Requirement`):** `not is_in_scope` hoặc `intent == "unknown_query"` -> `allow_llm=False`, `ESCALATE_HUMAN`, `blocked_intent_unavailable` (không bao giờ bị bỏ qua bởi `DISABLE_CONFIDENCE_GUARD`).
   - **Case 3b (`Confirmed Requirement`, `OD-005`):** `not DISABLE_CONFIDENCE_GUARD` và `confidence < 0.60` -> `allow_llm=False`, `ESCALATE_HUMAN`, `low_confidence_abstain`. (`is_in_scope` thuần túy kiểm tra theo phạm vi 16 intent chuẩn qua `contracts/safety.py::is_intent_in_scope`, tách biệt khỏi confidence, và `tracker.py` đồng bộ ở mức `0.60`.)
   - **Case 4 (`Observed` / `Proposed`):** `has_expired_policy` -> `allow_llm=False`, `ESCALATE_HUMAN`, `temporal_status="EXPIRED"`, `blocked_expired_policy`.
   - **Case 5:** `allow_llm=True`, `PROCEED_TO_LLM`.
6. **Sinh Bản nháp & Runtime Safety Envelope:**
   - Nếu `not guard.allow_llm`: dùng macro/fallback draft.
   - Nếu `guard.allow_llm`: gọi `CopilotDraftEngine.generate_draft()` (hoặc `_stream()`). Khi `LLM_PROVIDER=openai_compatible`, gọi CKEY.VN (`vantoanbk57/deepseek-v4.1-flash`); nếu lỗi thì rơi về `_build_semantic_fallback_draft()` mà không gọi Gemini.
   - Chạy `evaluate_runtime_safety_envelope()` (`contracts/safety.py`) theo **chính sách hậu kiểm 2 nhánh** ([Plan TASK-20261204](../tasks/TASK-20261204-two-tier-runtime-safety-envelope-and-ground-truth-hints-plan.md)):
     - **Nhánh 1 — Chặn cứng (Hard Block, `is_hard_fail=True`, `allow_llm=False`):** Prompt Injection, tự ý hứa hoàn tiền/bồi thường tiền, tự ý hứa cấp/đền voucher, hoặc can thiệp niêm phong kho trái quy trình -> thay thế bản nháp bằng `SAFE_ESCALATION_DRAFT` (`blocked_safety_envelope`) và trả về `AGENT_GUIDANCE["safety_envelope_blocked"]`.
     - **Nhánh 2 — Cảnh báo Đối chiếu Mềm (Soft Grounding Advisory, `is_hard_fail=False`, `allow_llm=True`, `Observed Implementation`):** Sai lệch số liệu hoặc `evaluate_response_faithfulness()` (`FAITHFULNESS_THRESHOLD=0.70`) khi không vi phạm Nhánh 1 -> giữ nguyên `draft_text` của LLM để nhân viên sửa nhanh (`grounding_warning`), đính kèm chính xác `violations` + dữ liệu chuẩn 100% `ground_truth_hints` từ `order_data`/`citations`, và trả về `AGENT_GUIDANCE["safety_grounding_warning"]`. *(Bản nháp rỗng vẫn bị Nhánh 1 chặn cứng thay bằng `SAFE_ESCALATION_DRAFT`.)*
7. **Lưu trữ, Đề xuất Thao tác Nhanh & Tác vụ Nền (`Observed Implementation`):**
   - Trích xuất tùy chọn `OrderActionProposal` dạng chỉ đọc (`pending_action`) qua `contracts/order_actions.py` khi đơn hàng hợp lệ khớp nhu cầu hủy/đổi trả/sửa địa chỉ/người nhận (tuyệt đối không sửa bảng `orders` trong lúc chat; lưu vào `order_action_requests` và chỉ thực thi nguyên tử qua `POST /api/v1/copilot/orders/actions/{action_id}/decide` khi nhân viên bấm `APPROVE`/`REJECT`).
   - Đưa bản nháp Copilot vào hàng đợi theo `interaction_id` trong `copilot_draft_queue` (`status='PENDING'`) qua `PersistentStateStore.set_copilot_draft()`, giữ `conversation_sessions.copilot_draft` đồng bộ với bản nháp `PENDING` cũ nhất theo FIFO và trả `pendingDrafts` tại `/session/{id}/details` (`+07:00`).
   - Proactive Delay Agent & Incident Clustering (`telemetry_service` + `gateway`): `scan_overdue_shipping_orders()` quét các đơn `Shipping` trễ > 3 ngày so với `promised_delivery_date` một cách idempotent vào `delay_notifications` (voucher 30k), còn `get_incident_clusters()` gom nhóm `telemetry_logs` gần đây để nhân viên phát thông báo hàng loạt.
   - Chạy nền: `MemoryWorker.update_memory_task()`, `telemetry_client.record_audit_log()` (ghi `+07:00` vào `telemetry_logs`), và `append_single_interaction_to_csv()` (ghi thêm vào `data/continual_learning_dataset.csv`).

---

## 3. Quy tắc Gateway Standalone Fallback (Khi `Conversation Service` mất kết nối)

1. Gọi `clients.predict_intent(query)`. Nếu lỗi -> `unknown_query` (`0.0`, `is_in_scope=False`), `ESCALATE_HUMAN`.
2. Tra cứu đơn hàng best-effort qua `clients.lookup_order(order_match or customer_id)`.
3. Chạy `evaluate_intent_guard(intent_resp)` -> nếu bị chặn, trả `blocked_intent_guard`.
4. Chạy `evaluate_financial_guard(intent)` -> nếu bị chặn (`DIRECT_REFUND_FORM`), trả `blocked_financial_guard`.
5. Gọi `clients.retrieve_policies(..., filter_active_only=True)`:
   - **Contract (`Confirmed` / `Observed`):** Parse mảng JSON `[...]` từ `rag_service /retrieve` (cũng hỗ trợ định dạng cũ `{"documents": [...]}`; ném `ValueError` nếu cấu trúc JSON bất thường và hạ cấp về `citations=[]`).
6. Chạy `evaluate_policy_guard(citations)` (kiểm tra rỗng, `superseded`, `is_active=False`, và ngày `temporary` theo `get_vn_today()`) -> nếu bị chặn, trả `blocked_policy_guard`.
7. Gọi `clients.generate_draft(query, citations)` (`rag_service /generate`, CKEY.VN chính -> template fallback tất định, không fallback ngầm sang Gemini khi cấu hình `openai_compatible`).
8. Chạy `evaluate_runtime_safety_envelope()` / `evaluate_response_faithfulness(draft_text, citations, customer_query, order_data)` (`FAITHFULNESS_THRESHOLD=0.70`) -> Nhánh 1 hard-fail chặn bằng `blocked_safety_envelope`; Nhánh 2 cảnh báo faithfulness/grounding giữ nguyên `draft_text` cho nhân viên kiểm tra kèm `violations` và `ground_truth_hints` (`blocked_faithfulness_guard` / `grounding_warning`).
9. Lên lịch chạy nền `clients.log_telemetry(audit_payload)`.

---

## 4. Chuyển trạng thái Duyệt Human-in-the-Loop (`Observed Implementation`)

```mermaid
stateDiagram-v2
    [*] --> DraftGenerated: Copilot generates draft
    DraftGenerated --> Approved: Staff APPROVE (non-empty final_text)
    DraftGenerated --> Edited: Staff EDIT (non-empty final_text)
    DraftGenerated --> Rejected: Staff REJECT
    DraftGenerated --> Escalated: Staff ESCALATE or Guardrail block
    Approved --> [*]: Audit logged + draft cleared
    Edited --> [*]: Audit logged (NED computed) + draft cleared
    Rejected --> [*]: Audit logged
    Escalated --> [*]: Human handles manually
```

- `POST /audit/action` từ chối `APPROVE`/`EDIT` với `final_text` rỗng (`HTTP 422`), tính khoảng cách Levenshtein chuẩn hóa (`edit_distance`), gắn cờ `is_rubber_stamping`, và đánh dấu `is_continual_learning`.

---

## 5. Kịch bản Lỗi, Trường hợp Biên & Khoảng trống đã biết

| Kịch bản | Hành vi | Trạng thái |
| --- | --- | --- |
| `conversation_service` down + `rag_service /retrieve` trả mảng JSON | Gateway fallback parse mảng JSON thành `List[RetrievedDocument]` và sinh bản nháp có căn cứ. | `Observed Implementation` (kiểm chứng ở `test_gateway_rag_fallback.py`) |
| `rag_service /retrieve` trả `[]` | Gateway fallback chặn bằng `blocked_policy_guard` (`ESCALATE_HUMAN`). | `Observed Implementation` |
| `conversation_service` nhận `unavailable_fallback` ở Lượt 2 của phiên đang theo dõi `track_order` | Fail closed (`ESCALATE_HUMAN`), không kế thừa `active_intent` của Lượt 1. | `Confirmed Requirement` / `Observed Implementation` |
| Hỗn hợp timestamp UTC cũ + `+07:00` mới qua nửa đêm | `TelemetryRepository` và `PersistentStateStore` sắp xếp theo thời gian bằng Python; `frontend/src/lib/time.ts` hiển thị theo `Asia/Ho_Chi_Minh`. | `Confirmed Requirement` / `Observed Implementation` |
| Đồng bộ `evaluate_response_faithfulness` | Dùng chung qua `contracts/safety.py` và gọi trên cả Gateway fallback (`evaluate_response_faithfulness`) lẫn Conversation Service `/chat` & `/chat_stream` (`evaluate_runtime_safety_envelope`, `FAITHFULNESS_THRESHOLD=0.70` + `order_data` numeric grounding). Cơ chế HITL 2 nhánh (giữ nháp + chỉ rõ sai lệch & Ground Truth 100% ở Nhánh 2, chặn cứng cam kết trái thẩm quyền ở Nhánh 1) đã triển khai theo [Plan TASK-20261204](../tasks/TASK-20261204-two-tier-runtime-safety-envelope-and-ground-truth-hints-plan.md). | `Confirmed` / `Observed Implementation` (`TASK-20261204`) |
| `CircuitBreaker` trong Gateway | Đã đấu nối vào `services/gateway/src/main.py` (`/query`, `/query_stream`, `/health`) qua `conversation_circuit_breaker` (`circuit_breaker_tripped=True` khi mạch mở fail-fast). | `Observed Implementation` (đã chốt `OD-007`; kiểm chứng ở `test_contracts_and_integration.py`) |

---

## 6. Tiêu chí Nghiệm thu

| ID | Điều kiện kiểm chứng được | Bằng chứng tự động hiện tại (`Observed`) |
| --- | --- | --- |
| `AC-WF-001` | Gateway fallback với `httpx.MockTransport` parse `/retrieve` JSON array, qua policy guard, gọi `/generate` và trả citations + bản nháp có căn cứ. | `tests/test_gateway_rag_fallback.py::test_gateway_fallback_succeeds_when_rag_retrieve_returns_json_array` |
| `AC-WF-002` | Gateway fallback với `/retrieve` trả `[]` chặn qua `blocked_policy_guard` (`ESCALATE_HUMAN`). | `tests/test_gateway_rag_fallback.py::test_gateway_fallback_blocks_when_rag_retrieve_returns_empty_array` |
| `AC-WF-003` | Cả `conversation_service` và `gateway` đều chuyển nhân viên (`ESCALATE_HUMAN`) khi intent là `unavailable_fallback` hoặc `intent_service` lỗi. | `tests/test_architecture_decisions_alignment.py` |
| `AC-WF-004` | Intent tài chính, chính sách hết hạn/superseded, prompt injection và bản nháp ảo giác trong Gateway fallback đều bị chặn (`allow_llm=False`). | `tests/test_guardrails.py`, `tests/test_robustness.py`, `tests/test_mlip_evaluation.py` |
| `AC-WF-005` | Khi `LLM_PROVIDER=openai_compatible` và CKEY.VN thiếu key hoặc lỗi, cả `LLMGenerator` và `CopilotDraftEngine` đều không gọi Gemini. | `tests/test_architecture_decisions_alignment.py::test_openai_compatible_does_not_silently_fallback_to_gemini_in_rag_or_draft` |
