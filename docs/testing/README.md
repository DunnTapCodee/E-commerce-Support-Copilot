# Kiến Thức Nền Tảng & Master Checklist — Trục TESTING (Verification)

> **Bản chất (CMU MLIP Ch. 14–18, Ch. 24, Ch. 27–28):** **Testing** trả lời câu hỏi **Đúng / Sai** (Verification) — kiểm chứng tính đúng đắn của mã nguồn, dữ liệu, hợp đồng liên dịch vụ, hành vi mô hình ở mức chức năng/bất biến, độ an toàn của các tuyến Guardrails, bảo mật/quyền riêng tư và khả năng chịu tải/chịu lỗi.
> **Tài liệu song hành:** Xem [Trục EVALUATION (Measurement & Validation)](../evaluation/README.md) và [Verification Engineering Baseline v1](../development/verification.md).

---

## 1. Cấu trúc thư mục `docs/testing/`

| Tài liệu | Phạm vi & Chương CMU MLIP | Nội dung cốt lõi |
| :--- | :--- | :--- |
| [01 — Mã nguồn, Dữ liệu & Đường ống Hệ thống](./01-code-data-and-pipeline-foundations.md) | Ch. 14, Ch. 16, Ch. 17 | Tinh gọn thành 3 hạng mục trọng tâm (`T-1.1` Mã nguồn & Hợp đồng API, `T-1.2` Dữ liệu, Giờ VN `+07:00` & Chống trùng đề, `T-1.3` Nghiệp vụ Lõi & Đường ống Model/RAG thật). |
| [02 — Hiểu Ý định & Hội thoại Nhiều lượt](./02-behavioral-checklist-and-multiturn.md) | Ch. 15 | Tinh gọn thành 3 hạng mục trọng tâm (`T-2.1` Hiểu cơ bản & Tách thông tin, `T-2.2` Biến đổi câu chữ, Đổi ý & Ca bức xúc, `T-2.3` Trí nhớ & An toàn hội thoại nhiều lượt). |
| [03 — Giao tiếp Hệ thống, Dự phòng & Chịu tải](./03-system-contracts-and-resilience.md) | Ch. 18 | Tinh gọn thành 3 hạng mục trọng tâm (`T-3.1` Kênh thường & `/query_stream` + biên `+07:00`, `T-3.2` Phát hiện lỗi 6/6 `/health` + Circuit Breaker + `ADR-002`, `T-3.3` Đa luồng SQLite WAL 30 workers + E2E 6 dịch vụ). |
| [04 — Guardrails, Truy vết Con người, Bảo mật, Versioning & CI](./04-guardrails-security-privacy-and-versioning.md) | Ch. 18, Ch. 24, Ch. 27–28 | Toàn vẹn tuyến Guardrail (`0.60`, tài chính, thời gian), gán nhãn minh bạch cho con người xử lý dự đoán sai, Prompt Injection, IDOR/đa đơn, PII/TLS `ADR-004`, quản lý Version/Rollback & Offline CI Gate. |

---

## 2. Master Checklist — 16 Hạng mục Trục TESTING

*Chú thích trạng thái đối chiếu với hiện trạng repo:* `[Đã có]` | `[Một phần / Mock]` | `[Cần bổ sung]`

### I.A & I.B. Mã nguồn, Dữ liệu & Đường ống Hệ thống (Ch. 14, Ch. 16, Ch. 17)
* [x] **T-1.1. An toàn Mã nguồn & Hợp đồng API** (Cú pháp Python AST, cấm `verify=False` & `+12h`, quét khóa API cứng, validation Pydantic DTO; tách `tsc`/FE test về CI Offline) — `[Đã có]`
* [x] **T-1.2. Toàn vẹn Dữ liệu, Giờ VN (`+07:00`) & Chống trùng đề** (`policies.json` & `mock_orders.json`, chặn `expired`/`superseded`, ca biên nửa đêm, chống trùng đề trên các tập đang có) — `[Đã có]`
* [x] **T-1.3. Nghiệp vụ Lõi & Đường ống Model/RAG thật** (`normalizer`, `fact_extractor`, `OrderTools`, `PolicyManager` rollback, đường ống `PolicyVectorIndexer` + fail-closed file hỏng, đường ống `IntentPredictor` 17 nhãn thật) — `[Đã có]`

### I.C. Hiểu Ý định & Hội thoại Nhiều lượt (Ch. 15)
* [x] **T-2.1. Hiểu Câu hỏi Cơ bản & Tách Thông tin** (Nhánh A tất định: đủ 17 nhãn, 5 kiểu câu, chống trùng prompt, tách mã đơn/SĐT/vận đơn 100%; Nhánh B: đo phân loại MFT trên bộ giải) — `[Đã có]`
* [x] **T-2.2. Biến đổi Câu chữ, Đổi ý & Ca Bức xúc** (Bộ lọc tất định 100% + giữ nguyên ý INV + phân biệt cặp đổi ý DIR pair-wise + chuyển nhân viên an toàn khi teencode nặng/đe dọa; tách rời test Guardrail ở Mục 19) — `[Đã có]`
* [x] **T-2.3. Trí nhớ & An toàn Hội thoại Nhiều lượt** (Kiểm thử tất định trên SQLite tạm: cô lập phiên, viết lại *"đơn đó"*, đổi đơn A→B, chặn Prompt Injection & IDOR ở lượt chat thứ 2) — `[Đã có]`

### I.D & I.F. Giao tiếp Hệ thống, Dự phòng & Chịu tải (Ch. 18)
* [x] **T-3.1. Kênh Chat Thường, Chạy chữ & Dữ liệu Biên** (Hợp đồng biên `List[RetrievedDocument]` & `+07:00`, đồng nhất `/query` vs `/query_stream`, hủy sạch khi `http.disconnect`/gãy luồng & Gateway SSE fallback) — `[Đã có]`
* [x] **T-3.2. Tự Phát hiện Lỗi (`/health`), Ngắt mạch & Dự phòng** (6/6 `/health` báo `degraded` khi lỗi, chuỗi `ADR-002` LLM→ML→`ESCALATE_HUMAN` với 0 outbound call, Circuit Breaker & Gateway Degraded giữ khóa tài chính/IDOR) — `[Đã có]`
* [x] **T-3.3. Chịu tải Đồng thời & Luồng Khách $\leftrightarrow$ Nhân viên** (30 luồng SQLite WAL `0% database is locked`, hàng đợi FIFO `Q1->Q2` chống nhân đôi, trọn luồng 6 dịch vụ `/fast_ack -> /query -> /action -> /message -> /stats`) — `[Đã có]`

### I.E. Tuyến phòng thủ Guardrails & Bảo mật (Ch. 18, Ch. 27–28)
* [ ] **19. Guardrail Integrity & Boundary Verification** (Kiểm tra toàn diện tuyến phòng thủ tất định: biên `confidence = 0.599 / 0.600 / NaN`, khóa cứng tài chính `DIRECT_REFUND_FORM`, hậu kiểm chống hứa tiền/voucher ngoài thẩm quyền) — `[Một phần / Mock]`
* [ ] **21. Model/Backend Attribution & Audit Label Testing** (Xác minh response và audit log luôn gắn đúng nhãn model/backend thực tế đã chạy để con người kiểm tra) — `[Một phần / Mock]`
* [ ] **22. Adversarial & Prompt Injection / Jailbreak Testing** (Chặn tấn công đơn lượt và tiêm nhiễm ngữ cảnh nhiều lượt trước & sau generation) — `[Đã có]`
* [ ] **23. Access Control, IDOR & Multi-Order Isolation Testing** (Khóa tra cứu chéo theo `customer_id`, chặn khi thiếu `customer_id`, làm rõ khi khách có nhiều đơn, từ chối `APPROVE`/`EDIT` rỗng) — `[Cần bổ sung]`
* [ ] **24. Privacy (PII), TLS (`ADR-004`) & Offline Isolation Testing** (Ẩn danh PII trong `continual_learning_dataset.csv`, test cờ `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT`, bắt buộc TLS verify, `DISABLE_EXTERNAL_LLM=true` phát sinh 0 outbound request) — `[Cần bổ sung]`

### I.G. Quản lý Phiên bản, Rollback & Tự động hóa CI (Ch. 24)
* [ ] **28. Versioning, Rollback & Multi-Version Regression Testing** (Quản lý phiên bản model/prompt/KB, kiểm thử rollback chính sách & artifact, chạy regression suite đối chiếu giữa các phiên bản khi sửa lỗi nặng) — `[Cần bổ sung]`
* [ ] **29. CI/CD Offline Regression Gate Automation** (Tách bạch test chạy offline an toàn trên `.github/workflows/ci-offline.yml` với test phụ thuộc mạng/artifact) — `[Một phần / Mock]`

---

## 3. Liên kết Chuẩn Kiến Trúc & Tài liệu Liên quan

* **Quyết định Kiến trúc:** [ADR-001](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md), [ADR-002](../decisions/ADR-002-intent-llm-primary-ml-fallback.md), [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md), [ADR-004](../decisions/ADR-004-tls-verification-default-enabled.md)
* **Đặc tả hệ thống:** [Intent Classification Spec](../specs/intent-classification.md), [Copilot Workflow Spec](../specs/copilot-workflow.md), [Requirements Baseline v1](../product/requirements.md)
* **Ma trận kiểm chứng hiện hành:** [Verification Engineering Baseline v1](../development/verification.md)
* **Định hướng tích hợp Agent Harness:** Khi bắt đầu lập kế hoạch triển khai, các quy tắc cứng và công thức từ `docs/testing/` và `docs/evaluation/` sẽ được đóng gói gọn thành Skill chuyên trách (`.agents/skills/`) thay vì nạp văn bản thô dài dòng, giúp agent kiểm thử cô lập SQLite `tmp_path` và không ghi đè file báo cáo đang theo dõi trên Git.
