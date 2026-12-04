# Mẫu Session Handoff (Reusable Core)

> **Cách dùng:** Tạo hoặc cập nhật khi tạm dừng một tác vụ chưa xong giữa các session, dừng ở cổng phê duyệt/phụ thuộc, hoặc bàn giao việc cho Coding Agent khác (`docs/agent/CONTEXT_AND_MEMORY.md`).
> **Quy tắc Trọng yếu:**
> 1. Tuyệt đối không chèn secrets, API keys, tokens, credentials, PII thô hoặc log terminal dài.
> 2. Repository Snapshot dưới đây chỉ ghi nhận trạng thái **tại thời điểm bàn giao**. Agent tiếp nhận **bắt buộc** phải chạy kiểm tra Git trực tiếp (`git status --short`, nhánh, `HEAD`) để đối chiếu lại trước khi hành động.

---

## 1. Định danh Handoff & Trạng thái 4 Trục

- **Task ID:** `<TASK-YYYYMMDD-short-slug>`
- **Tên tác vụ:** `<Tiêu đề ngắn gọn>`
- **Thời điểm Handoff:** `<YYYY-MM-DDTHH:MM:SS±HH:MM>`
- **Execution Plan Liên kết:** `<Đường dẫn file plan, hoặc "None (Standard path)">`
- **Task Status:** `IN_PROGRESS | BLOCKED | COMPLETED`
- **Implementation Status:** `PLANNED | IN_PROGRESS | PARTIAL | IMPLEMENTED`
- **Verification Status:** `NOT_VERIFIED | LOCALLY_VERIFIED | INTEGRATION_VERIFIED | BLOCKED`
- **Approval Status:** `NOT_REQUIRED (R0/R1 hoặc R2 được ủy quyền trong phạm vi) | PENDING_APPROVAL (cổng R3 / phê duyệt hoặc đổi phạm vi) | APPROVED | ACCEPTED`

---

## 2. Mục tiêu, Phạm vi & Ràng buộc cần Bảo toàn

- **Mục tiêu Tác vụ:** `<1–2 câu nêu rõ tác vụ cần đạt được gì>`
- **Ràng buộc Cứng:**
  - Không reset, clean hoặc ghi đè các thay đổi có sẵn trên working tree.
  - `<Các ràng buộc khác: offline-only, không commit/push, không sửa live DB, v.v.>`

---

## 3. Repository Snapshot lúc Handoff (Phải kiểm tra lại khi Resume)

- **Nhánh lúc Handoff:** `<branch-name>`
- **Commit HEAD lúc Handoff:** `<short-sha>`
- **Files đã Tạo / Sửa bởi Tác vụ này:**
  - `<path/to/file1>` — `<trạng thái: IMPLEMENTED | PARTIAL; Verification: NOT_VERIFIED | LOCALLY_VERIFIED>`
  - `<path/to/file2>` — `<trạng thái>`
- **Thay đổi Có sẵn / Không liên quan trên Working Tree cần Bảo vệ:**
  - `<Không | Liệt kê các file modified/untracked đã tồn tại trước task và không được chạm vào>`

---

## 4. Công việc Đã xong & Phát hiện Chính

- **Thay đổi đã Triển khai:**
  - `<Tóm tắt gạch đầu dòng các thay đổi code/doc/test đã áp dụng>`
- **Quyết định Đã Xác nhận được Áp dụng:**
  - `<Các quyết định được người dùng chốt hoặc ADRs>`
- **Phát hiện Kỹ thuật Quan trọng (`Observed`):**
  - `<Nguyên nhân gốc, chi tiết contract hoặc bẫy side-effect phát hiện trong quá trình làm>`

---

## 5. Bằng chứng Kiểm chứng

- **Các Lệnh đã Chạy & Kết quả Quan sát:**
  - `<Lệnh 1>` -> `<Kết quả quan sát: VD X passed trong Ys, exit code 0>`
- **Tests / Checks Chưa chạy hoặc Bị chặn:**
  - `<Tên test/check>` -> `<Lý do bỏ qua hoặc bị chặn: VD cần live API, thiếu artifact, ghi DB gốc>`
- **Giới hạn Bằng chứng:**
  - `<Nêu rõ phần nào chỉ mới mock/kiểm chứng cục bộ so với chưa kiểm chứng tích hợp live>`

---

## 6. Việc Còn lại, Blockers & Hành động Kế tiếp

- **Các bước Còn lại:**
  1. `<Bước 1>`
  2. `<Bước 2>`
- **Blockers hiện tại:** `<Không | Thiếu artifact, credential, service ngoài hoặc cần phê duyệt R3 / approval-gate>`
- **Quyết định Mở cần từ Người dùng:** `<Không | Câu hỏi cụ thể cần chủ dự án quyết định>`
- **Hành động Khuyến nghị Tiếp theo:** `<Bước đầu tiên chính xác mà agent tiếp nhận nên làm sau khi đối chiếu trạng thái>`

---

## 7. Hướng dẫn Khôi phục cho Agent Tiếp nhận

Tuân thủ **Session Recovery Protocol** trong `docs/agent/CONTEXT_AND_MEMORY.md` (§6):

1. **Tập file Tối thiểu cần Đọc Trước (Nạp tăng dần):**
   - `AGENTS.md` và `docs/agent/REPO_GUIDE.md`
   - File Handoff này (và Execution Plan liên kết nếu có)
   - `<2–4 file requirement/spec/source/test cụ thể cần trực tiếp cho bước tiếp theo>`
2. **Checklist Đối chiếu Trạng thái (Bắt buộc trước khi Sửa file):**
   - Chạy `git status --short`, `git rev-parse --abbrev-ref HEAD`, và `git rev-parse --short HEAD`.
   - So sánh output thực tế với Mục 3 ở trên; kiểm tra xem các file ở Mục 3 đã được commit, sửa tiếp hay revert kể từ lúc handoff chưa.
3. **Các Hành động Tự động bị Cấm:**
   - Không chạy `git reset`, `git clean`, `git checkout --`, hoặc tự động chạy data migration.
   - Không áp lại các chỉnh sửa đã có sẵn trên đĩa.
   - Không vượt ranh giới `R3` / approval-gate hoặc tự ý đổi phạm vi khi chưa được người dùng cho phép.
