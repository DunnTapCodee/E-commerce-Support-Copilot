# ADR-002: Chiến lược Phân loại Intent — LLM làm chính, ML làm Fallback, Fail-Closed Escalation

- **Trạng thái:** `Accepted` (`Confirmed` bởi chủ dự án; logic đã triển khai & kiểm chứng local với mock; việc triển khai Module 1 ML artifacts hoàn chỉnh đang tiếp tục)
- **Requirements liên kết:** `BR-002`, `FR-INT-001`, `FR-INT-002`, `FR-INT-003`, `FR-INT-004`, `SC-003`, `OD-002`, `OD-004`
- **Specs liên kết:** [Intent Classification Spec](../specs/intent-classification.md)

## Bối cảnh (Context)
Trước đây (`Observed` trước khi đồng bộ):
- `IntentPredictor` và `LLMIntentClassifier` bị lệch cấu hình giữa `.env` (`INTENT_BACKEND=llm`), `docker-compose.yml` (`hybrid`) và các giá trị mặc định hardcode (`openai-gpt-oss-20b`, `gemini-2.5-flash` trong thuộc tính `models`).
- `LLMIntentClassifier.predict()` bắt lỗi rồi âm thầm trả về `_semantic_fallback()` nhưng lại gắn nhãn `"llm_intent_classifier"`, làm `IntentPredictor` không bao giờ chạm tới ML fallback hoặc fail-closed.
- Khi `intent_service` lỗi hoặc trả về `unknown_query`, `conversation_service` có thể kế thừa `active_intent` trước đó, vô tình vượt qua chốt chặn chuyển nhân viên (human escalation).

## Quyết định (Decision)
1. Áp dụng luồng **`LLM làm chính -> ML fallback khi LLM không khả dụng -> chuyển nhân viên an toàn (fail-closed escalation)`**.
2. Chuẩn hóa cấu hình LLM chính trên CKEY.VN: `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=https://api.xah.io/v1`, `OPENAI_MODEL=vantoanbk57/deepseek-v4.1-flash`, `INTENT_BACKEND=llm`.
3. **Chỉ** gọi local ML fallback (`_predict_ml`) khi LLM chính không khả dụng **và** ML artifacts hợp lệ đã được nạp (`has_ml_artifacts=True`). Tuyệt đối không để ML ghi đè kết quả hợp lệ từ LLM (bao gồm `out_of_scope`).
4. Khi cả LLM và ML đều không khả dụng (runtime online), trả về `unknown_query` theo cơ chế fail-closed (`confidence=0.0`, `is_in_scope=False`, `model_name="unavailable_fallback"`) và chuyển nhân viên (`ESCALATE_HUMAN`) ở cả `gateway` lẫn `conversation_service`.
5. **Không** âm thầm fallback sang Gemini hoặc nhà cung cấp bên ngoài khác khi `LLM_PROVIDER=openai_compatible`.
6. Ghi nhận đúng backend thực thi vào `model_name` và công khai `ml_artifacts_loaded`, `intent_backend` tại `GET /health`.

## Các phương án đã cân nhắc
- **ML làm chính với LLM fallback:** Không được chủ dự án lựa chọn do bộ artifacts song ngữ Module 1 trong `artifacts/models/intent/` chưa hoàn thiện huấn luyện/triển khai đầy đủ.
- **Âm thầm fallback sang Gemini hoặc regex heuristics (`_semantic_fallback`) trên production:** Bị từ chối vì vi phạm chính sách provider và có nguy cơ vượt qua guardrails bằng phán đoán heuristic có confidence cao giả tạo.

## Hệ quả (Consequences)
- **Tích cực:** Kiểm soát nhất quán nhà cung cấp LLM, truy vết trung thực (honest observability) và an toàn fail-closed xuyên suốt `intent_service`, `conversation_service` và `gateway`.
- **Tiêu cực / Rủi ro:** Cho tới khi Module 1 artifacts chuẩn được triển khai đầy đủ tại `artifacts/models/intent/` (`OD-002`, `ASM-002`), sự cố CKEY.VN kéo dài sẽ rơi về legacy sklearn `1.6.1` pickle (`ML-model/`) / artifacts fallback hiện có hoặc chuyển thẳng cho nhân viên.
