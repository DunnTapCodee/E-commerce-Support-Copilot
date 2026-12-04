# ADR-001: Chọn React/Vite làm UI chính và giữ Streamlit làm Legacy

- **Trạng thái:** `Accepted` (`Confirmed` bởi chủ dự án; hoãn di chuyển UI trong Docker Compose)
- **Requirements liên kết:** `PG-002`, `FR-UI-001`, `FR-UI-002`, `OD-001`
- **Architecture / Specs liên kết:** [Architecture Overview](../architecture/overview.md), [Copilot Workflow Spec](../specs/copilot-workflow.md)

## Bối cảnh (Context)
Kho mã nguồn chứa hai triển khai UI tách biệt (`Observed`):
1. `frontend/` — ứng dụng SPA React 18 / TypeScript / Vite (`:5173`) hỗ trợ chọn vai trò (`/`), Customer Portal (`/customer`), Staff Workspace (`/staff`), SSE streaming (`/query_stream`), phân quyền RBAC customer/staff, quản lý policy, thông báo audit, telemetry và evaluation dashboards.
2. `services/ui_service/` — ứng dụng Streamlit (`:8501`) hiện vẫn được cấu hình trong `docker-compose.yml` và `run_dev.py`.

Lý do lịch sử của việc duy trì song song cả hai UI hiện **chưa được xác minh** trong hồ sơ repo.

## Quyết định (Decision)
- Chỉ định **React/Vite (`frontend/`)** là UI chính thức cho mọi hoạt động phát triển sản phẩm tiếp theo.
- Giữ lại **Streamlit (`services/ui_service/`)** làm UI legacy phục vụ tham chiếu và các luồng hiện hữu.
- **Không** xóa `services/ui_service/` hay tự ý sửa cấu trúc container UI trong `docker-compose.yml` chỉ vì quyết định này.

## Các phương án đã cân nhắc
- **Phương án A — Xóa ngay Streamlit và containerize React vào Compose:** Bị từ chối cho baseline v1 để tránh xáo trộn deployment/hạ tầng ngoài yêu cầu trước khi có kế hoạch containerize riêng (`OD-001`).
- **Phương án B — Duy trì song song cả hai làm primary:** Bị từ chối vì các tính năng mới (RBAC views, SSE streaming) hiện đều tập trung chính ở `frontend/`.

## Hệ quả (Consequences)
- **Tích cực:** Có mục tiêu rõ ràng cho toàn bộ công việc UI mới và chuẩn hóa contract phía frontend (`frontend/src/types/index.ts`, `frontend/src/lib/time.ts`).
- **Tiêu cực / Theo dõi tiếp:** `docker-compose.yml` có thể vẫn giữ cấu hình legacy cho tới khi chốt `OD-001`; cần đảm bảo tài liệu khởi chạy (`README.md`) phản ánh rõ vai trò của `frontend/`.
