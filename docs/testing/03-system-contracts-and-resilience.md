# 03 — Hợp đồng Hệ thống, Phát hiện lỗi, Chịu tải & Luồng E2E (Ch. 18)

> **Phạm vi Checklist:** Mục **15 – 18**, **20**, **25 – 27** thuộc nhóm `I.D`, `I.E` và `I.F` trong [Master Checklist Testing](./README.md).

---

## 1. Kiến trúc & Tương tác Liên dịch vụ (`I.D`)

| Hạng mục | Kịch bản & Cách thử | Tiêu chí đạt (Pass Criteria) | Trạng thái |
| :--- | :--- | :--- | :--- |
| **15. API Contract & Schema Compatibility & Giờ VN (`ADR-003`)** | • Gửi payload biên (`citations: []`, lỗi retrieval/guardrail) qua `contracts/schemas.py`.<br>• Cho hệ thống đọc chung timestamp cũ (naive) với dữ liệu mới (`+07:00`).<br>• Đối chiếu DTO Pydantic với type TypeScript Frontend. | • Service đọc/ghi mượt, không văng `422` hay `KeyError`.<br>• Thứ tự tin nhắn/audit log sắp xếp đúng thời gian thực, không cộng nhầm 12 giờ. | `[Một phần / Mock]` |
| **16. Fail-Closed Model Fallback (`ADR-002`)** | • Ngắt API LLM chính khi artifact ML hợp lệ đã nạp.<br>• Ngắt cả LLM lẫn ML (hoặc làm thiếu/lệch version artifact ML).<br>• LLM trả `out_of_scope` hợp lệ trên câu có từ khóa dễ khớp ML/regex. | • Chuyển sang ML fallback, ghi rõ backend/model thực tế và **0 request** sang provider khác (không fallback ngầm Gemini).<br>• Sập kép thì fail-closed sang nhân viên (`ESCALATE_HUMAN`), HTTP `200`.<br>• Nhãn `out_of_scope` của LLM được giữ nguyên, không bị ML ghi đè. | `[Một phần / Mock]` |
| **17. Đồng nhất Stream vs. Non-Stream (`/query_stream` vs. `/query`)** | • Cố định (stub/mock) kết quả Intent + LLM output, rồi gửi cùng bộ ca (ca thường, ca `intent` tài chính, ca IDOR) qua cả hai đường.<br>• Giả lập đứt mạng giữa chừng lúc SSE đang chạy chữ. | • Hai đường cho kết quả guardrail, citation `[POL-...]` và telemetry giống hệt nhau một cách tất định (không nhiễu bởi ngẫu nhiên của LLM); bản stream không phun token sai trước khi chặn.<br>• Đứt mạng giữa chừng thì ngắt sạch, không đẩy draft dở dang lên `/staff`. | `[Cần bổ sung]` |
| **18. Sập dịch vụ Hội thoại (`Gateway Degraded Fallback`)** | • Ngắt Conversation Service (`:8006`), cố định (stub/mock) đầu ra Intent cho ca chính sách thường, ca tài chính và ca truy cập đơn trái phép khi đi qua Gateway (`:8000`). | • Gateway chạy luồng dự phòng đơn lượt trả lời được ca thường (gắn cờ `degraded`), nhưng vẫn khóa tất định được ca tài chính và ca truy cập đơn trái phép. | `[Một phần / Mock]` |

---

## 2. Phát hiện Thành phần bị Lỗi (`I.E` Mục 20 — Component Fault Detection)

> **Vấn đề thực tế:** Trong kiến trúc nhiều microservice (`gateway`, `conversation_service`, `intent_service`, `rag_service`, `document_service`, `telemetry_service`), nếu một thành phần con (hoặc artifact ML / Vector DB / LLM API) bị lỗi mà không có cơ chế phát hiện chủ động, hệ thống dễ rơi vào trạng thái "chết ngầm" hoặc báo xanh giả.

* **Kiểm thử Health Check & Fault Propagation:**
  * Xác minh `/health` ở từng service báo đúng tình trạng thành phần nội tại (ví dụ `intent_service` báo rõ trạng thái `has_ml_artifacts`, khả năng kết nối LLM endpoint, trạng thái `degraded` khi thiếu artifact; `rag_service` báo số lượng policy đã index).
  * Kiểm chứng khi một module trong `EvaluationRunner` hoặc một downstream service sập, trạng thái trả về phải phản ánh `ERROR` / `UNREACHABLE` / `degraded` tường minh để hệ thống giám sát và con người biết đúng điểm gãy thay vì nuốt exception.

---

## 3. Chịu tải & Cô lập Lỗi (`I.F` Mục 25 & 26)

| Hạng mục | Kịch bản & Cách thử | Tiêu chí đạt (Pass Criteria) | Trạng thái |
| :--- | :--- | :--- | :--- |
| **25. Fault Isolation, Chaos & Circuit Breaker** | • Ngắt kết nối từng service con (RAG, Telemetry) hoặc giả lập LLM timeout. | • Circuit Breaker tự ngắt mạch, hệ thống hạ cấp an toàn (HTTP `200`), không sập dây chuyền và **không tạo KPI/draft giả**. | `[Đã có]` |
| **26. Load & Concurrency Testing (SQLite WAL)** | • Giả lập $\ge 30$ luồng `/customer` và `/staff` polling và đọc/ghi đồng thời vào SQLite WAL trên thư mục tạm. | • Hoàn tất $100\%$ luồng với **0 lỗi** `database is locked` trong timeout an toàn chống deadlock (ngưỡng đo P95/P99 latency chi tiết tách sang trục Performance Evaluation). | `[Đã có]` |

---

## 4. Luồng Nghiệp vụ Đầu-Cuối Đa vai trò (`I.F` Mục 27)

* **Kịch bản E2E (`/customer` $\leftrightarrow$ SQLite $\leftrightarrow$ `/staff`):**
  1. Khách gửi câu hỏi trên `/customer` $\to$ nhận ngay câu đệm *fast acknowledgement* $\to$ Copilot sinh bản nháp kèm mã trích dẫn `[POL-...]`.
  2. Hàng đợi `/staff` tự đẩy khách có tin nhắn mới/đang chờ lên đầu danh sách.
  3. Nhân viên CSKH kiểm tra, sửa hoặc bấm **Duyệt**:
     * Xóa sạch `copilotDraft` khỏi phiên (không bị polling 2.5s ghi đè hay hiển thị lặp lại).
     * Ghi đầy đủ audit log (action, edit distance, handling time, attribution).
     * Hiển thị đúng câu trả lời kèm badge `[POL-...]` và câu trích dẫn gốc kiểu Messenger bên phía khách hàng.
* **Yêu cầu mở rộng ở Task 6:** Xây dựng kiểm thử tích hợp liên-service thực chất qua `ASGITransport` đi xuyên cả 6 FastAPI apps thật trên DB tạm thay cho các bài test chỉ dùng `AsyncMock` cắt rời hàm nội bộ.
