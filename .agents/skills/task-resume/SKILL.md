---
name: task-resume
description: >-
  Cross-session task recovery workflow from an Execution Plan or Session
  Handoff. Use when continuing a paused or handed-off task, reconciling
  recorded progress with live Git state, or verifying whether a handed-off task
  is already completed or has stale notes. Do not use for general repository
  onboarding (use repo-onboarding) or standalone pre-edit impact analysis (use
  change-impact-analysis).
---

# Nối lại Tác vụ & Khôi phục Session (Task Resume)

Tiếp tục một tác vụ cũ hoặc bàn giao một cách an toàn, luôn coi Git trực tiếp và kết quả kiểm chứng mới có thẩm quyền cao hơn ghi chú handoff cũ.

## Ràng buộc

- **Trạng thái thực tế thắng (Live state wins):** Không bao giờ coi snapshot handoff là bằng chứng cho trạng thái repo hiện tại hay tình trạng test hiện tại.
- **Idempotency & Bảo vệ:** Không áp lại chỉnh sửa đã có sẵn trên đĩa, và không bao giờ reset, clean hay ghi đè file dirty/untracked có sẵn.
- **Thẩm quyền & Vệ sinh theo dõi:** Tuân thủ cổng [RISK_AND_APPROVAL.md](../../../docs/agent/RISK_AND_APPROVAL.md) và không tạo thêm tracker tiến độ toàn cục trùng lặp.

## Quy trình

1. **Xác định Tác vụ Mục tiêu**
   - Tìm file handoff mục tiêu và execution plan liên kết (thường nằm dưới `docs/tasks/`).
   - Nếu có nhiều tác vụ chưa xong và mục tiêu chưa rõ, hỏi ngắn gọn để làm rõ trước khi sửa file.

2. **Nạp Ngữ cảnh Tăng dần**
   - Đọc [AGENTS.md](../../../AGENTS.md), [CONTEXT_AND_MEMORY.md](../../../docs/agent/CONTEXT_AND_MEMORY.md) (nếu có), và [REPO_GUIDE.md](../../../docs/agent/REPO_GUIDE.md) (nếu có).
   - Đọc Session Handoff và Execution Plan mục tiêu, cộng thêm đúng các specs, ADRs hoặc quy tắc kiểm chứng được nêu trong mục khôi phục của handoff.

3. **Đối chiếu Snapshot với Repo Trực tiếp**
   - Chạy `git status --short`, nhánh hiện tại, commit `HEAD` và `git diff --stat`.
   - Kiểm tra các file liệt kê ở mục đã xong và còn lại trên đĩa để xác minh phần nào đã commit, sửa, revert hoặc để untracked.
   - Báo cáo mọi sai lệch giữa snapshot và trạng thái trực tiếp trước khi hành động.

4. **Kiểm tra Trạng thái 4 Trục & Chọn Hành động An toàn**
   - Kiểm tra trạng thái `Task`, `Implementation`, `Verification` và `Approval`.
   - Nếu tác vụ đã `COMPLETED` (hoặc mọi acceptance criteria đã thỏa trên đĩa), chuyển sang chế độ chỉ đọc để đối chiếu, báo cáo trạng thái hiện tại cùng độ lệch tài liệu (nếu có) và dừng lại không sửa lại việc đã xong.
   - Ngược lại, thực thi bước tiếp theo chưa hoàn thành trong phạm vi `R0`–`R2` được ủy quyền; dừng xin phép cho `R3` hoặc cổng phê duyệt.

5. **Kiểm chứng & Cập nhật Task Memory**
   - Chạy các kiểm tra đã đánh giá side-effect trên trạng thái file cuối cùng.
   - Chỉ cập nhật Plan/Handoff bằng kết quả kiểm chứng quan sát được, và đánh dấu đóng (`COMPLETED`) khi toàn bộ acceptance criteria đã pass.
