# 03 — Giao tiếp Hệ thống, Phát hiện lỗi, Dự phòng & Chịu tải (Ch. 18)

> **Phạm vi Checklist (đã tinh gọn):** 3 hạng mục trọng tâm **`T-3.1`**, **`T-3.2`**, **`T-3.3`** thuộc nhóm **3. Giao tiếp Hệ thống, Dự phòng & Chịu tải** trong [Master Checklist Testing](./README.md) (hợp nhất từ các mục `15–18`, `20`, `25–27` cũ).
>
> **Nguyên tắc kiểm thử:** Chỉ kiểm chứng **cơ chế & hợp đồng thiết kế** (`PASS`/`FAIL`) xuyên suốt cả **6 ứng dụng FastAPI thật** (`gateway`, `rag_service`, `telemetry_service`, `document_service`, `intent_service`, `conversation_service`) trên SQLite WAL cô lập (`TemporaryDirectory`). Kiểm thử này **tách biệt hoàn toàn** với diễn tập ngắt container Docker thật khi deploy (`docker stop`, kiểm tra port/env hạ tầng).

---

## 1. Bảng Tóm tắt 3 Hạng mục Trọng tâm

| Mã | Tên hạng mục | Kiểm chứng cơ chế nào? | Trạng thái |
| :--- | :--- | :--- | :--- |
| **`T-3.1`** | **Kênh Chat Thường, Chạy chữ & Dữ liệu Biên** | • **Hợp đồng biên & giờ VN (`+07:00`):** Xác minh `/retrieve` trả JSON array `List[RetrievedDocument]`, round-trip `GatewayResponse` biên (`citations: []`, `EMPTY_RETRIEVAL`), và sắp xếp trộn timestamp cũ (naive) + ISO `+07:00` + UTC `Z` không cộng nhầm 12 giờ (`ADR-003`).<br>• **Đồng nhất `/query` vs `/query_stream` (SSE):** Chạy cùng 4 kịch bản (chính sách chuẩn, khóa cứng tài chính, chặn xem trộm IDOR, hậu kiểm lời hứa tiền trái phép) — 2 kênh phải cho kết quả bảo vệ, `[POL-...]` citations và telemetry y hệt nhau.<br>• **Ngắt kết nối & phục hồi SSE:** Giả lập `http.disconnect` ASGI giữa chừng (không lưu nháp dở lên `/staff`), gãy luồng sinh chữ giữa câu (loại bỏ câu cụt, giữ bản fallback đầy đủ), và `gateway` tự tổng hợp `meta -> token -> done` khi `:8006` sập. | `[Đã có]` |
| **`T-3.2`** | **Phát hiện Lỗi (`/health`), Ngắt mạch & Dự phòng** | • **6/6 `/health` trung thực:** Xác minh từng dịch vụ (`gateway`, `rag_service`, `telemetry_service`, `document_service`, `intent_service`, `conversation_service`) báo `healthy` khi bình thường và chuyển sang `degraded` ngay khi hỏng model/index/policy/DB/CircuitBreaker.<br>• **Chuỗi dự phòng `ADR-002`:** Giữ nguyên nhãn `out_of_scope` từ LLM chính; LLM sập $\to$ lùi về ML nội bộ; sập kép LLM + thiếu ML $\to$ fail-closed `ESCALATE_HUMAN` (`HTTP 200`); bật `DISABLE_EXTERNAL_LLM=true` phát sinh **0 outbound HTTP request**.<br>• **Circuit Breaker & cô lập lỗi:** Sau 3 lỗi `:8006`, Circuit Breaker chuyển `OPEN`, fast-fail không gọi sang `:8006`, giữ nguyên khóa tài chính & IDOR ở nhánh dự phòng Gateway, tự hồi phục `HALF_OPEN -> CLOSED`, và cô lập khi `RAG` timeout / `Telemetry` `503`. | `[Đã có]` |
| **`T-3.3`** | **Chịu tải Đồng thời & Luồng Khách $\leftrightarrow$ Nhân viên** | • **Đa luồng SQLite WAL (30 workers):** Bật đúng `PRAGMA journal_mode=wal` và chạy 30 luồng đọc/ghi đồng thời giữa `/customer` và `/staff` với **0 lỗi** `database is locked`.<br>• **Hàng đợi FIFO & chống nhân đôi:** `Q1 -> Q2` giữ đúng thứ tự chờ duyệt, bấm trùng cùng câu hỏi cập nhật tại chỗ (1 bản nháp), `/fast_ack` tách câu đệm khỏi trí nhớ LLM.<br>• **Luồng E2E xuyên 6 dịch vụ:** Đi trọn vòng `/fast_ack` $\to$ `/query` (sinh nháp `[POL-...]` & đẩy khách lên đầu hàng đợi) $\to$ `/action (APPROVE)` + `/message` $\to$ polling `/details` (nháp xóa sạch không nhấp nháy lại) & `/stats`. | `[Đã có]` |

---

## 2. Phân ranh với Diễn tập Lỗi trên Bản Deploy thật

| Lớp kiểm tra | Mục đích | Cách chạy |
| :--- | :--- | :--- |
| **Part 3 Automated Suite (`T-3.1`..`T-3.3`)** | Xác minh logic xử lý lỗi, hợp đồng JSON/SSE, Circuit Breaker và luồng E2E trong code luôn đúng thiết kế. | Chạy in-process qua `MultiServiceASGIHarness` (`evaluation/testing_suite/system_resilience/`) từ UI `/staff` $\to$ `Testing` hoặc `pytest`, an toàn không đụng container hay DB thật. |
| **Live Deployment Fault Drill** | Nghiệm thu cấu hình hạ tầng thực tế (`docker-compose.yml`, mạng nội bộ Docker, port, `.env`, restart policy). | Tắt container thật (`docker stop`), giả lập lỗi biến môi trường hoặc DNS/mạng trên môi trường deploy. |
