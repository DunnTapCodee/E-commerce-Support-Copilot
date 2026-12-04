# ADR-004: Bật Xác thực Chứng chỉ TLS Mặc định cho Toàn bộ LLM HTTP Clients

- **Trạng thái:** `Accepted` (`Confirmed` bởi chủ dự án; đã triển khai & kiểm chứng local với mock; chờ kiểm tra live handshake tới `https://api.xah.io/v1`)
- **Requirements liên kết:** `NFR-SEC-001`, `NFR-SEC-002`, `OD-003`
- **Assumptions liên kết:** [ASM-001](../assumptions.md)

## Bối cảnh (Context)
Các LLM HTTP clients gọi ra ngoài trong `contracts/llm_failover.py` (sync, async và streaming), `services/intent_service/src/llm_classifier.py` và `services/rag_service/src/generator.py` trước đây truyền `verify=False` (`Observed`), vô hiệu hóa kiểm tra chứng chỉ TLS và khiến API keys cùng câu hỏi khách hàng đối mặt rủi ro MITM. Lý do ban đầu vì sao `verify=False` được đưa vào hiện **chưa được xác minh** trong hồ sơ repo.

## Quyết định (Decision)
1. Bật xác thực chứng chỉ TLS (`verify=True`) mặc định trên toàn bộ `requests` và `httpx` LLM clients (`contracts/llm_failover.py`, `llm_classifier.py`, `generator.py`, `copilot_draft_engine.py`).
2. Cung cấp helper dùng chung `get_tls_verify_for_requests()` và `get_tls_verify_for_httpx()` trong `contracts/llm_failover.py` để hỗ trợ tùy chọn custom CA bundle qua `LLM_CA_BUNDLE`, `REQUESTS_CA_BUNDLE` hoặc `SSL_CERT_FILE`.
3. Fail-closed (`FileNotFoundError`) nếu đường dẫn CA bundle được cấu hình không tồn tại trên đĩa. Tuyệt đối không dùng `verify=False` làm giải pháp tạm.

## Các phương án đã cân nhắc
- **Giữ `verify=False` sau một biến môi trường:** Bị từ chối vì việc tắt xác thực TLS vi phạm chuẩn bảo mật nền tảng.
- **Chỉ dựa vào mặc định ngầm của thư viện mà không có helper CA bundle:** Bị từ chối vì `httpx` ưu tiên `ssl.SSLContext(cafile=...)` tường minh trong khi `requests` nhận đường dẫn chuỗi; tập trung vào helper giúp đảm bảo hành vi fail-closed đồng nhất.

## Hệ quả (Consequences)
- **Tích cực:** Loại bỏ lỗ hổng bỏ qua TLS trên toàn bộ các đường gọi LLM (đã kiểm chứng tĩnh `0` chỗ dùng `verify=False`).
- **Tiêu cực / Rủi ro:** Kết nối TLS trực tiếp tới `https://api.xah.io/v1` **chưa** được kiểm tra online chính thức (`ASM-001`, `OD-003`). Nếu endpoint dùng chuỗi CA không chuẩn, người vận hành phải cấu hình `LLM_CA_BUNDLE` trong `.env` thay vì tắt xác thực.
