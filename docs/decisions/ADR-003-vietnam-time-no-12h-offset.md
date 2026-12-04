# ADR-003: Dùng múi giờ Việt Nam thực (`Asia/Ho_Chi_Minh`) và bỏ độ lệch nhân tạo `+12 Giờ`

- **Trạng thái:** `Accepted` (`Confirmed` bởi chủ dự án; đã triển khai cho ghi mới & đọc/sắp xếp/hiển thị; dữ liệu lịch sử chủ đích giữ nguyên chưa migrate)
- **Requirements liên kết:** `BR-005`, `NFR-TIME-001`, `SC-004`, `OD-008`
- **Architecture / Specs liên kết:** [Architecture Overview](../architecture/overview.md) §5.2, [Copilot Workflow Spec](../specs/copilot-workflow.md)

## Bối cảnh (Context)
Nhiều module backend (`contracts/schemas.py`, `sqlite_state_store.py`, `state.py`, `policy_manager.py`) trước đây tính timestamp bằng `datetime.now() + timedelta(hours=12)` (`Observed`). Lý do ban đầu vì sao `+12 hours` được thêm vào hiện **chưa được xác minh** trong hồ sơ repo. Trong khi đó, `DEFAULT CURRENT_TIMESTAMP` của SQLite trong `telemetry_service` lại ghi chuỗi UTC naive, còn `guardrails.py` / `policy_manager.py` dùng `date.today()` naive.

## Quyết định (Decision)
1. Gỡ bỏ toàn bộ phần cộng lệch nhân tạo `+12 hours` trên toàn bộ codebase.
2. Chuẩn hóa theo giờ Việt Nam có nhận biết múi giờ (`Asia/Ho_Chi_Minh`, `UTC+07:00`) thông qua các hàm chuẩn trong `contracts/schemas.py` (`VN_TZ`, `get_vn_now()`, `get_vn_today()`, `get_system_now()`).
3. Xuất timestamp ISO 8601 kèm `+07:00` tường minh (`YYYY-MM-DDTHH:MM:SS+07:00`) cho mọi bản ghi mới ở `conversation_service`, `telemetry_service` (`insert_audit_log`, `cancel_order`) và `document_service` (`policy_audit_logs.json`), đồng thời kiểm tra hiệu lực chính sách theo `get_vn_today()`.
4. Giữ nguyên các dòng dữ liệu lịch sử đã lưu (không tự động migrate hàng loạt). Dung hòa dữ liệu hỗn hợp giữa UTC cũ (`telemetry_logs`) và wall-clock naive cũ (`conversation_sessions`, `policy_audit_logs.json`) khi đọc, sắp xếp theo thời gian và hiển thị ở frontend (`frontend/src/lib/time.ts`).

## Các phương án đã cân nhắc
- **Lưu toàn bộ timestamp mới theo UTC (`Z`) rồi quy đổi khi hiển thị:** Là phương án chuẩn phổ biến, nhưng ISO 8601 `+07:00` tường minh được chọn để cả parser máy (`datetime.fromisoformat`, JS `new Date`) lẫn thao tác đọc/cắt chuỗi thô trong log/JSON/SQLite (`created_at[11:16]`) đều đọc trực tiếp được theo giờ Việt Nam.
- **Batch-migrate toàn bộ lịch sử SQLite/JSON/CSV ngay lập tức:** Bị từ chối theo ràng buộc của chủ dự án nhằm tránh sửa đổi rủi ro/phá hủy dữ liệu lịch sử khi chưa có kế hoạch migration riêng (`OD-008`).

## Hệ quả (Consequences)
- **Tích cực:** Loại bỏ độ lệch 12 tiếng và lỗi lệch ngày nửa đêm UTC trong Docker containers; giữ tương thích với logic cắt chuỗi `HH:MM` và dữ liệu lịch sử.
- **Tiêu cực / Theo dõi tiếp:** Các dòng cũ trước bản sửa trong `copilot_telemetry.sqlite3`, `copilot_conversations.sqlite3` và `policy_audit_logs.json` vẫn giữ định dạng naive ban đầu (`ASM-003`).
