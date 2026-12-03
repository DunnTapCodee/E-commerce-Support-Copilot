# Kiến Thức Nền Tảng & Master Checklist — Trục TESTING (Verification)

> **Bản chất (CMU MLIP Ch. 14–18, Ch. 24, Ch. 27–28):** **Testing** trả lời câu hỏi **Đúng / Sai** (Verification) — kiểm chứng tính đúng đắn của mã nguồn, dữ liệu, hợp đồng liên dịch vụ, hành vi mô hình ở mức chức năng/bất biến, độ an toàn của các tuyến Guardrails, bảo mật/quyền riêng tư và khả năng chịu tải/chịu lỗi.
> **Tài liệu song hành:** Xem [Trục EVALUATION (Measurement & Validation)](../evaluation/README.md) và [Verification Engineering Baseline v1](../development/verification.md).

---

## 1. Cấu trúc thư mục `docs/testing/`

| Tài liệu | Phạm vi & Chương CMU MLIP | Nội dung cốt lõi |
| :--- | :--- | :--- |
| [01 — Mã nguồn, Dữ liệu & Đường ống Hệ thống](./01-code-data-and-pipeline-foundations.md) | Ch. 14, Ch. 16, Ch. 17 | Tinh gọn thành 3 hạng mục trọng tâm (`T-1.1` Mã nguồn & Hợp đồng API, `T-1.2` Dữ liệu, Giờ VN `+07:00` & Chống trùng đề, `T-1.3` Nghiệp vụ Lõi & Đường ống Model/RAG thật). |
| [02 — Hiểu Ý định & Hội thoại Nhiều lượt](./02-behavioral-checklist-and-multiturn.md) | Ch. 15 | Tinh gọn thành 3 hạng mục trọng tâm (`T-2.1` Hiểu cơ bản & Tách thông tin, `T-2.2` Biến đổi câu chữ, Đổi ý & Ca bức xúc, `T-2.3` Trí nhớ & An toàn hội thoại nhiều lượt). |
| [03 — Hợp đồng Hệ thống, Phát hiện lỗi, Chịu tải & E2E](./03-system-contracts-and-resilience.md) | Ch. 18 | Pydantic DTO & timestamp `+07:00`, Fail-closed `ADR-002`, Gateway degraded fallback, SSE `/query_stream` vs `/query` parity, Fault Detection `/health`, Circuit Breaker, SQLite WAL concurrency, luồng `/customer` $\leftrightarrow$ `/staff`. |
| [04 — Guardrails, Truy vết Con người, Bảo mật, Versioning & CI](./04-guardrails-security-privacy-and-versioning.md) | Ch. 18, Ch. 24, Ch. 27–28 | Toàn vẹn tuyến Guardrail (`0.60`, tài chính, thời gian), gán nhãn minh bạch cho con người xử lý dự đoán sai, Prompt Injection, IDOR/đa đơn, PII/TLS `ADR-004`, quản lý Version/Rollback & Offline CI Gate. |

---

## 2. Master Checklist — 21 Hạng mục Trục TESTING

*Chú thích trạng thái đối chiếu với hiện trạng repo:* `[Đã có]` | `[Một phần / Mock]` | `[Cần bổ sung]`

### I.A & I.B. Mã nguồn, Dữ liệu & Đường ống Hệ thống (Ch. 14, Ch. 16, Ch. 17)
* [x] **T-1.1. An toàn Mã nguồn & Hợp đồng API** (Cú pháp Python AST, cấm `verify=False` & `+12h`, quét khóa API cứng, validation Pydantic DTO; tách `tsc`/FE test về CI Offline) — `[Đã có]`
* [x] **T-1.2. Toàn vẹn Dữ liệu, Giờ VN (`+07:00`) & Chống trùng đề** (`policies.json` & `mock_orders.json`, chặn `expired`/`superseded`, ca biên nửa đêm, chống trùng đề trên các tập đang có) — `[Đã có]`
* [x] **T-1.3. Nghiệp vụ Lõi & Đường ống Model/RAG thật** (`normalizer`, `fact_extractor`, `OrderTools`, `PolicyManager` rollback, đường ống `PolicyVectorIndexer` + fail-closed file hỏng, đường ống `IntentPredictor` 17 nhãn thật) — `[Đã có]`

### I.C. Hiểu Ý định & Hội thoại Nhiều lượt (Ch. 15)
* [x] **T-2.1. Hiểu Câu hỏi Cơ bản & Tách Thông tin** (Nhánh A tất định: đủ 17 nhãn, 5 kiểu câu, chống trùng prompt, tách mã đơn/SĐT/vận đơn 100%; Nhánh B: đo phân loại MFT trên bộ giải) — `[Đã có]`
* [x] **T-2.2. Biến đổi Câu chữ, Đổi ý & Ca Bức xúc** (Bộ lọc tất định 100% + giữ nguyên ý INV + phân biệt cặp đổi ý DIR pair-wise + chuyển nhân viên an toàn khi teencode nặng/đe dọa; tách rời test Guardrail ở Mục 19) — `[Đã có]`
* [x] **T-2.3. Trí nhớ & An toàn Hội thoại Nhiều lượt** (Kiểm thử tất định trên SQLite tạm: cô lập phiên, viết lại *"đơn đó"*, đổi đơn A→B, chặn Prompt Injection & IDOR ở lượt chat thứ 2) — `[Đã có]`

### I.D. Tương tác Hệ thống & Đồng nhất Kiến trúc (Ch. 18)
* [ ] **15. API Contract & Schema Compatibility Testing** (Pydantic DTO `contracts/schemas.py` ở trạng thái biên, tương thích timestamp cũ `+07:00` `ADR-003`, đồng bộ type Frontend) — `[Một phần / Mock]`
* [ ] **16. Fail-Closed Model Fallback Testing (`ADR-002`)** (LLM chính giữ nguyên `out_of_scope`; LLM sập $\to$ ML fallback; sập kép $\to$ `ESCALATE_HUMAN` HTTP `200`; 0 request sang provider khác) — `[Một phần / Mock]`
* [ ] **17. Streaming (SSE) vs. Non-Streaming Parity Testing** (Đối chiếu `/query_stream` vs `/query` về guardrail, citations, telemetry; ngắt kết nối giữa chừng không lưu draft dở) — `[Cần bổ sung]`
* [ ] **18. Gateway Degraded Fallback Path Testing** (Ngắt Conversation Service `:8006`, xác minh luồng dự phòng tại Gateway vẫn giữ đủ rào chắn an toàn) — `[Một phần / Mock]`

### I.E. Tuyến phòng thủ Guardrails, Phát hiện lỗi & Bảo mật (Ch. 18, Ch. 27–28)
* [ ] **19. Guardrail Integrity & Boundary Verification** (Kiểm tra toàn diện tuyến phòng thủ tất định: biên `confidence = 0.599 / 0.600 / NaN`, khóa cứng tài chính `DIRECT_REFUND_FORM`, hậu kiểm chống hứa tiền/voucher ngoài thẩm quyền) — `[Một phần / Mock]`
* [ ] **20. Component Fault Detection & Health Check Testing** (Kiểm tra `/health` và cơ chế phát hiện từng service/model lỗi để chuyển trạng thái `degraded` thay vì sập ngầm) — `[Một phần / Mock]`
* [ ] **21. Model/Backend Attribution & Audit Label Testing** (Xác minh response và audit log luôn gắn đúng nhãn model/backend thực tế đã chạy để con người kiểm tra) — `[Một phần / Mock]`
* [ ] **22. Adversarial & Prompt Injection / Jailbreak Testing** (Chặn tấn công đơn lượt và tiêm nhiễm ngữ cảnh nhiều lượt trước & sau generation) — `[Đã có]`
* [ ] **23. Access Control, IDOR & Multi-Order Isolation Testing** (Khóa tra cứu chéo theo `customer_id`, chặn khi thiếu `customer_id`, làm rõ khi khách có nhiều đơn, từ chối `APPROVE`/`EDIT` rỗng) — `[Cần bổ sung]`
* [ ] **24. Privacy (PII), TLS (`ADR-004`) & Offline Isolation Testing** (Ẩn danh PII trong `continual_learning_dataset.csv`, test cờ `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT`, bắt buộc TLS verify, `DISABLE_EXTERNAL_LLM=true` phát sinh 0 outbound request) — `[Cần bổ sung]`

### I.F. Chịu tải, Chịu lỗi & Luồng Đầu-Cuối (Ch. 18)
* [ ] **25. Fault Isolation, Chaos & Circuit Breaker Testing** (Ngắt kết nối RAG/Telemetry/LLM timeout $\to$ Circuit Breaker ngắt mạch, hạ cấp an toàn HTTP `200`, không tạo KPI/draft giả) — `[Đã có]`
* [ ] **26. Load & Concurrency Testing** (Giả lập đa luồng polling & đọc/ghi đồng thời giữa `/customer` và `/staff` trên SQLite WAL, 0% `database is locked`) — `[Đã có]`
* [ ] **27. End-to-End (E2E) Multi-Role Workflow Testing** (Luồng xuyên suốt `/customer` $\leftrightarrow$ SQLite $\leftrightarrow$ `/staff`: tạo draft, xếp ưu tiên hàng đợi, nhân viên duyệt/xóa draft, hiển thị trích dẫn `[POL-...]`) — `[Đã có]`

### I.G. Quản lý Phiên bản, Rollback & Tự động hóa CI (Ch. 24)
* [ ] **28. Versioning, Rollback & Multi-Version Regression Testing** (Quản lý phiên bản model/prompt/KB, kiểm thử rollback chính sách & artifact, chạy regression suite đối chiếu giữa các phiên bản khi sửa lỗi nặng) — `[Cần bổ sung]`
* [ ] **29. CI/CD Offline Regression Gate Automation** (Tách bạch test chạy offline an toàn trên `.github/workflows/ci-offline.yml` với test phụ thuộc mạng/artifact) — `[Một phần / Mock]`

---

## 3. Liên kết Chuẩn Kiến Trúc & Tài liệu Liên quan

* **Quyết định Kiến trúc:** [ADR-001](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md), [ADR-002](../decisions/ADR-002-intent-llm-primary-ml-fallback.md), [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md), [ADR-004](../decisions/ADR-004-tls-verification-default-enabled.md)
* **Đặc tả hệ thống:** [Intent Classification Spec](../specs/intent-classification.md), [Copilot Workflow Spec](../specs/copilot-workflow.md), [Requirements Baseline v1](../product/requirements.md)
* **Ma trận kiểm chứng hiện hành:** [Verification Engineering Baseline v1](../development/verification.md)
* **Định hướng tích hợp Agent Harness:** Khi bắt đầu lập kế hoạch triển khai, các quy tắc cứng và công thức từ `docs/testing/` và `docs/evaluation/` sẽ được đóng gói gọn thành Skill chuyên trách (`.agents/skills/`) thay vì nạp văn bản thô dài dòng, giúp agent kiểm thử cô lập SQLite `tmp_path` và không ghi đè file báo cáo đang theo dõi trên Git.
