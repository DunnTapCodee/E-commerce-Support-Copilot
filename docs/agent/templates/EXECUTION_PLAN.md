# Mẫu Execution Plan (Reusable Core)

> **Cách dùng:** Dùng mẫu này cho các tác vụ **Extended** hoặc **Standard** kéo dài nhiều phiên (`docs/agent/TASK_PROTOCOL.md`, `docs/agent/CONTEXT_AND_MEMORY.md`). Bỏ qua cho tác vụ Fast-path nhỏ.
> **Quy tắc:** Ô milestone được tick chỉ thể hiện bước đó đã làm xong; **không** phải bằng chứng kiểm chứng trừ khi có output lệnh thực tế ở Mục 8. Tuyệt đối không lưu secrets, API keys, PII hoặc full raw logs tại đây.

---

## 1. Định danh & Trạng thái Tác vụ

- **Task ID:** `<TASK-YYYYMMDD-short-slug>`
- **Tên tác vụ:** `<Tiêu đề ngắn gọn hướng hành động>`
- **Thời điểm Tạo / Cập nhật:** `<YYYY-MM-DDTHH:MM:SS±HH:MM>`
- **Task Status:** `NOT_STARTED | IN_PROGRESS | BLOCKED | COMPLETED | ARCHIVED`
- **Implementation Status:** `PLANNED | IN_PROGRESS | PARTIAL | IMPLEMENTED`
- **Verification Status:** `NOT_VERIFIED | LOCALLY_VERIFIED | INTEGRATION_VERIFIED | BLOCKED`
- **Approval Status:** `NOT_REQUIRED (R0/R1 hoặc R2 được ủy quyền trong phạm vi) | PENDING_APPROVAL (cổng R3 / phê duyệt hoặc đổi phạm vi) | APPROVED | ACCEPTED`

---

## 2. Mục tiêu & Kết quả Kỳ vọng

- **Mục tiêu:** `<1–3 câu mô tả bài toán quan sát được cần giải quyết hoặc năng lực cần bàn giao>`
- **Kết quả kỳ vọng:** `<Sản phẩm cụ thể: files, thay đổi hành vi, tests hoặc docs>`

---

## 3. Phạm vi & Ngoài phạm vi

- **Trong phạm vi (In Scope):**
  - `<Module / thành phần / tài liệu 1>`
  - `<Module / thành phần / tài liệu 2>`
- **Ngoài phạm vi (Out of Scope / Non-Goals):**
  - `<Refactor không liên quan, migration chưa duyệt, gọi API ngoài, v.v.>`

---

## 4. Requirements, Specifications & ADRs Liên quan

- **Requirements:** `<VD: BR-xxx, FR-xxx, NFR-xxx, SC-xxx>`
- **Specifications:** `<Đường dẫn tới các file spec liên quan>`
- **ADRs / Architecture:** `<Đường dẫn tới các ADR và mục kiến trúc liên quan>`

---

## 5. Ràng buộc & Phân loại Rủi ro

- **Mức rủi ro cao nhất (`R0`–`R3`):** `<R1 / R2 / R3 — xem docs/agent/RISK_AND_APPROVAL.md>`
- **Ràng buộc cứng:**
  - Bảo toàn toàn bộ chỉnh sửa sẵn có trên working tree và untracked files.
  - `<Ràng buộc bổ sung: offline-only, không sửa DB, không phá schema, v.v.>`
- **Cổng phê duyệt cần xin:** `<Không (trong phạm vi được ủy quyền) | Nêu rõ hành động R3 / approval-gate cần user duyệt trước khi thực thi>`

---

## 6. Hướng Tiếp cận Đề xuất

`<Thiết kế kỹ thuật ngắn gọn: nguyên nhân gốc hoặc hướng kiến trúc, consumers bị ảnh hưởng, tương thích ngược và chiến lược rollback>`

---

## 7. Các bước Triển khai / Milestones

> Gắn nhãn từng bước với `[PLANNED]`, `[IN_PROGRESS]`, `[IMPLEMENTED]`, `[VERIFIED]`, hoặc `[BLOCKED]`.

- [ ] **M1 (`[PLANNED]`):** `<Mô tả bước 1 — target files>`
- [ ] **M2 (`[PLANNED]`):** `<Mô tả bước 2 — target files>`
- [ ] **M3 (`[PLANNED]`):** `<Bổ sung/cập nhật regression tests có mục tiêu — target test files>`
- [ ] **M4 (`[PLANNED]`):** `<Chạy bộ kiểm chứng an toàn & đối soát tài liệu>`

---

## 8. Chiến lược Kiểm chứng & Bằng chứng Quan sát

- **Các lệnh An toàn Dự kiến:**
  - `<Lệnh 1 — lý do an toàn / cô lập>`
  - `<Lệnh 2 — lý do an toàn / cô lập>`
- **Kết quả Kiểm chứng Quan sát được (chỉ điền sau khi chạy thật):**
  - `Command:` `<lệnh chính xác đã chạy>`
  - `Result:` `<số pass/fail, exit code, timestamp — hoặc NOT_YET_RUN>`
  - `Limitations:` `<phần nào đang mock so với chưa kiểm chứng ở tích hợp live>`

---

## 9. Phụ thuộc & Blockers

- **Blockers hiện tại:** `<Không | Mô tả artifact thiếu, credential, service ngoài hoặc quyết định chờ chủ dự án>`
- **Giả định đang dựa vào:** `<VD: ASM-xxx>`

---

## 10. Tiêu chí Nghiệm thu / Definition of Done

- [ ] `<Tiêu chí 1 — ánh xạ tới requirement/spec>`
- [ ] `<Tiêu chí 2 — regression test đã thêm và pass>`
- [ ] `<Tiêu chí 3 — không có side effects ngoài ý muốn trong git status / diff>`

---

## 11. Nhật ký Quyết định & Thay đổi Plan

| Timestamp | Thay đổi / Quyết định | Lý do / Bằng chứng | Trạng thái (`Confirmed` / `Observed`) |
| --- | --- | --- | --- |
| `<ISO timestamp>` | `<Baseline plan ban đầu>` | `<Khảo sát preflight>` | `Observed` |

---

## 12. Tiến độ Hiện tại & Tham chiếu

- **Đã xong tới hiện tại:** `<Tóm tắt các milestones đã hoàn thành>`
- **Bước tiếp theo:** `<Bước ngay kế tiếp cho agent hiện tại hoặc agent tiếp nhận>`
- **Tham chiếu:**
  - `<Link tới REPO_GUIDE.md, tài liệu verification hoặc SESSION_HANDOFF.md đang mở>`
