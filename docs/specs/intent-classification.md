# Đặc tả: Phân loại Intent (`SPEC-INT-001`)

> **Requirements liên kết:** `FR-INT-001`, `FR-INT-002`, `FR-INT-003`, `FR-INT-004`, `FR-INT-005`, `BR-002`, `SC-003`, `NFR-SEC-001`, `NFR-SEC-002`, `NFR-OBS-001`
> **ADRs liên kết:** [ADR-002](../decisions/ADR-002-intent-llm-primary-ml-fallback.md), [ADR-004](../decisions/ADR-004-tls-verification-default-enabled.md)
> **Modules chính (`Observed`):** `services/intent_service/src/main.py`, `predictor.py`, `llm_classifier.py`, `normalizer.py`, `router.py`, `pipeline/dataset.py`, `contracts/llm_failover.py`

---

## 1. Mục đích & Chiến lược Quyết định

- **`Confirmed Requirement` (`FR-INT-001`, `FR-INT-002`):** Phân loại câu hỏi khách hàng theo luồng **`LLM làm chính -> ML fallback khi LLM không khả dụng -> chuyển nhân viên an toàn (fail-closed escalation)`**.
- **`Confirmed Requirement` (`FR-INT-001`, `FR-INT-003`):** LLM chính sử dụng CKEY.VN (`LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=https://api.xah.io/v1`, `OPENAI_MODEL=vantoanbk57/deepseek-v4.1-flash`, `INTENT_BACKEND=llm`). Không âm thầm fallback sang Gemini hay nhà cung cấp ngoài khác khi CKEY.VN lỗi.
- **`Observed Implementation` Gap:** Trước đây `artifacts/models/intent/` chỉ có `.gitkeep`; hiện đã có baseline router + TF-IDF Logistic Regression (`en`/`vi`), còn việc mở rộng dữ liệu huấn luyện đầy đủ (`OD-002`) vẫn đang theo dõi.

---

## 2. Đầu vào & Đầu ra (`Observed Implementation`)

### HTTP Endpoints (`services/intent_service/src/main.py`)
- **`POST /predict`**
  - **Input (`IntentPredictionRequest`):** `{"query": "<non-empty string>"}` (có thể kèm context tags từ `conversation_service`, ví dụ `[PREV_INTENT:track_order] [ORDER:ORD-1003] ...`). Chuỗi rỗng hoặc chỉ có khoảng trắng trả `HTTP 400`.
  - **Output (`IntentPredictionResponse`):**
    ```json
    {
      "intent": "track_order",
      "confidence": 0.93,
      "is_in_scope": true,
      "language": "vi",
      "model_name": "vantoanbk57/deepseek-v4.1-flash",
      "latency_ms": 120.5,
      "all_probabilities": {"track_order": 0.93}
    }
    ```
  - **Lỗi:** `HTTP 503` nếu `predictor_instance is None`.
- **`GET /health`**
  - **Output:** `status` (`healthy` | `degraded`), `service`, `model_loaded`, `ml_artifacts_loaded` (`bool`), `intent_backend` (`llm` | `hybrid` | `ml`), `routing_mode` (`router` | `multilingual`), `models`, `error`.

### Taxonomy (`Confirmed Requirement` — Đã chốt `OD-004`)
- `pipeline/dataset.py` định nghĩa **16** `TARGET_INTENTS` chuẩn (`track_order`, `cancel_order`, `delivery_time`, `delivery_issue`, `shipping_costs`, `return_policy`, `return_product`, `refund_policy`, `request_refund`, `refund_status`, `payment_issue`, `human_agent`, `warranty`, `get_discounts`, `create_account`, `recover_password`) + `out_of_scope` (12 intent nghiệp vụ cốt lõi + 4 intent bổ sung thực tế được chủ dự án xác nhận).
- `services/intent_service/src/llm_classifier.py` (`INTENT_DESCRIPTIONS`, `INTENT_SYSTEM_PROMPT`, `_semantic_fallback`) và `services/conversation_service/src/dialogue_state/tracker.py` đã đồng bộ đủ **16** intent chuẩn + `out_of_scope` (`tests/test_intent_llm.py::test_canonical_16_intents_taxonomy_and_extended_fallbacks`).
- *Ghi chú pipeline huấn luyện (`Observed`):* `services/intent_service/README_MODULE1.md` và `build_datasets.py` vẫn ghi chú rằng bộ tách dịch Kaggle Bitext ánh xạ `warranty` -> `out_of_scope` cho tới khi tập dữ liệu huấn luyện Module 1 (`OD-002`) phủ đủ cả 16 intent.

---

## 3. Trạng thái Runtime & Quy tắc Xử lý

### Các chế độ Backend (`INTENT_BACKEND` trong `IntentPredictor`)

| Chế độ | Luồng Online bình thường (`DISABLE_EXTERNAL_LLM` unset/false) | Luồng Cô lập Offline (`DISABLE_EXTERNAL_LLM=true`) | Trạng thái |
| --- | --- | --- | --- |
| `llm` (mặc định) | 1) CKEY.VN LLM chính -> 2) Nếu LLM không khả dụng và `has_ml_artifacts=True`: `_predict_ml()` -> 3) Ngược lại: `unavailable_fallback` | `LLMIntentClassifier._semantic_fallback()` (`model_name="semantic_rule_fallback"`) — 0 outbound HTTP | `Confirmed Requirement` (online); `Observed Implementation` (cô lập test offline) |
| `hybrid` | Giống `llm` online (`LLM primary -> ML fallback -> unavailable_fallback`) | Nếu `has_ml_artifacts=True`: `_predict_ml()`; ngược lại `semantic_rule_fallback` | `Observed Implementation` |
| `ml` | Thuần local ML (`_predict_ml()`). Báo `RuntimeError` nếu `not has_ml_artifacts`. Không bao giờ gọi LLM. | Giống online (`_predict_ml()`, fail rõ nếu thiếu artifact) | `Observed Implementation` |
| Giá trị khác | Từ chối lúc khởi tạo bằng `ValueError` | Từ chối lúc khởi tạo bằng `ValueError` | `Observed Implementation` |

### Luồng quyết định (`llm` / `hybrid` online)
1. **Gọi LLM chính (`LLMIntentClassifier.predict`)**:
   - Dùng `call_chat_completion_sync_with_failover()` với `verify=get_tls_verify_for_requests()` (`verify=True` mặc định, tùy chọn CA bundle) và failover nhiều key (`OPENAI_API_KEYS`, `OPENAI_API_KEY`, `OPENAI_API_KEY_BACKUP`) qua các mã lỗi HTTP `401/402/429/500/502/503` hoặc lỗi transport.
   - Nếu LLM trả JSON hợp lệ với intent nằm trong taxonomy, trả về `IntentPredictionResponse` kèm `model_name=<OPENAI_MODEL đã cấu hình>`.
   - **Bất biến (`Confirmed Requirement`):** Kết quả `out_of_scope` hợp lệ từ LLM PHẢI được trả về trực tiếp; ML TUYỆT ĐỐI KHÔNG được ghi đè kết quả LLM hợp lệ.
2. **Phát hiện LLM không khả dụng**:
   - LLM được coi là không khả dụng nếu `LLMIntentClassifier.predict()` ném exception, trả `None`, hoặc tự hạ cấp nội bộ về `model_name == "semantic_rule_fallback"` (do thiếu key, hết key, lỗi HTTP, timeout, hoặc JSON không parse được).
3. **ML Fallback có điều kiện**:
   - Chỉ khi `has_ml_artifacts` (`bool(self.backends) or self.legacy_model is not None`): chạy `_predict_ml(query)` (áp dụng `normalize_vietnamese_query` + `LanguageRouter` + Module 1 backend hoặc legacy sklearn pipeline).
   - `model_name` ghi nhận đúng ML backend thực tế (`meta["method"]` hoặc `"legacy_baseline"`).
4. **Từ chối Fail-Closed (Cả hai đều không khả dụng)**:
   - Nếu `not has_ml_artifacts`, ghi log lỗi và trả về:
     `IntentPredictionResponse(intent="unknown_query", confidence=0.0, is_in_scope=False, language="vi", model_name="unavailable_fallback", all_probabilities={})`.

---

## 4. Kịch bản Lỗi & Trường hợp Biên (Edge Cases)

| Kịch bản | Hành vi kỳ vọng | Trạng thái |
| --- | --- | --- |
| LLM chính trả về `out_of_scope` (`conf=0.95`, `is_in_scope=False`) | Trả nguyên kết quả LLM; guardrail phía sau chuyển nhân viên (`ESCALATE_HUMAN`). Không gọi `_predict_ml()`. | `Confirmed Requirement` / `Observed Implementation` |
| Key chính trả HTTP `429`/`402`/`401` | Chuyển sang key tiếp theo trong `get_available_api_keys()`; không bao giờ fallback sang Gemini khi `LLM_PROVIDER=openai_compatible`. | `Confirmed Requirement` / `Observed Implementation` |
| Toàn bộ LLM key cạn / timeout / lỗi mạng + có ML | Rơi về `_predict_ml()`, trả dự đoán ML kèm ML `model_name`. | `Confirmed Requirement` / `Observed Implementation` |
| Toàn bộ LLM key cạn + không có ML artifacts | Trả `unavailable_fallback` (`unknown_query`, `0.0`, `is_in_scope=False`). Cả `conversation_service` và `gateway` chuyển nhân viên (`ESCALATE_HUMAN`). | `Confirmed Requirement` / `Observed Implementation` |
| Service `intent_service` mất kết nối (`ConnectError` / `HTTP 503`) | Cả `conversation_service` và `gateway` tạo `unavailable_fallback` (`unknown_query`, `0.0`, `is_in_scope=False`) và chuyển nhân viên (`ESCALATE_HUMAN`), kể cả ở lượt 2 đang có `active_intent`. | `Confirmed Requirement` / `Observed Implementation` |
| `DISABLE_EXTERNAL_LLM=true` trong CI / test offline | 0 outbound HTTP calls (`get_available_api_keys() == []`); dùng ML (ở `hybrid`/`ml`) hoặc `semantic_rule_fallback` (ở `llm`, hoặc `hybrid` không có ML) kèm `model_name` trung thực. | `Observed Implementation` |
| Câu hỏi tiếng Việt không dấu (VD: `"kiem tra don ord-1001"`) | `normalize_vietnamese_query()` chuẩn hóa trước khi chấm điểm ML/heuristic. | `Observed Implementation` |
| Câu hỏi rỗng hoặc chỉ có khoảng trắng | `POST /predict` trả về `HTTP 400`. | `Observed Implementation` |

---

## 5. Các Bất biến (Invariants)

1. **Không tự ý đổi Provider ngầm (`Confirmed Requirement`):** `LLM_PROVIDER=openai_compatible` không bao giờ được gọi Gemini khi CKEY.VN lỗi.
2. **Ghi nhận Backend trung thực (`Confirmed Requirement`):** `_semantic_fallback` không bao giờ được báo `model_name="llm_intent_classifier"`; mọi response đều ghi đúng nguồn gốc (`<OPENAI_MODEL>`, `<ml_backend>`, `semantic_rule_fallback`, hoặc `unavailable_fallback`).
3. **Không vượt rào Guardrail (`Confirmed Requirement`):** `unavailable_fallback` và `out_of_scope` không bao giờ được `IntentTracker` nâng cấp thành intent trong phạm vi hoặc bị bỏ qua bởi `DISABLE_CONFIDENCE_GUARD=true`.
4. **Bật xác thực TLS mặc định (`Confirmed Requirement`):** Mọi request gọi LLM ra ngoài luôn dùng `verify=True` (hoặc đường dẫn CA bundle hợp lệ), không bao giờ dùng `verify=False`.

---

## 6. Tiêu chí Nghiệm thu & Ánh xạ Kiểm chứng

| ID | Điều kiện kiểm chứng được | Bằng chứng tự động hiện tại (`Observed`) |
| --- | --- | --- |
| `AC-INT-001` | Mocked LLM trả `out_of_scope` thì trả về kết quả LLM với `vantoanbk57/deepseek-v4.1-flash` và 0 lần gọi ML. | `tests/test_architecture_decisions_alignment.py::test_llm_primary_prioritized_even_when_out_of_scope` |
| `AC-INT-002` | LLM không khả dụng + có ML thì gọi `_predict_ml()` với ML `model_name` và 0 lần gọi Gemini. | `tests/test_architecture_decisions_alignment.py::test_llm_unavailable_falls_back_to_loaded_ml_artifact` |
| `AC-INT-003` | LLM không khả dụng + không có ML trả về `unavailable_fallback` (`0.0`, `is_in_scope=False`), kích hoạt `ESCALATE_HUMAN` ở Gateway và Conversation Service (kể cả khi phiên đang có active intent). | `tests/test_architecture_decisions_alignment.py` (`test_both_llm_and_ml_unavailable_*`, `test_conversation_service_fails_closed_*`, `test_gateway_fallback_escalates_*`) |
| `AC-INT-004` | Chế độ `ml` khi thiếu artifacts ném `RuntimeError` mà không gọi LLM. | `tests/test_llm_failover_and_offline_isolation.py::test_ml_mode_missing_artifacts_never_calls_external_llm` |
| `AC-INT-005` | Triển khai và benchmark đầy đủ Module 1 ML artifacts trong `artifacts/models/intent/`. | **Chưa kiểm chứng đầy đủ** (`Open Decision` `OD-002`; test mock chỉ kiểm chứng logic định tuyến). |
