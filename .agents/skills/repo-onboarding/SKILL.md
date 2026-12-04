---
name: repo-onboarding
description: >-
  Read-only repository orientation workflow for mapping structure, entrypoints,
  tests, agent instructions, and knowledge gaps while separating Confirmed facts
  from Observed and Assumed findings. Use when onboarding onto an unfamiliar
  repository or establishing baseline project context. Do not use to resume a
  paused task handoff (use task-resume) or analyze a proposed code edit (use
  change-impact-analysis).
---

# Làm quen Repository (Repository Onboarding)

Định hướng an toàn và tiết kiệm trong repository mà không tự bịa requirements hay gây side effects ngoài ý muốn.

## Ràng buộc

- **Mặc định chỉ đọc (Read-only by default):** Chỉ đọc file và chạy kiểm tra Git chỉ đọc; không sửa code hay ghi đè tài liệu trừ khi được phép rõ ràng.
- **Không bịa requirements:** Gắn nhãn mọi phát hiện là `Confirmed`, `Observed`, `Assumed`, hoặc `Unknown`.
- **Nạp tăng dần (Progressive loading):** Tránh quét toàn bộ repo khi đọc có mục tiêu manifest, doc và entrypoint đã đủ trả lời.

## Quy trình

1. **Kiểm tra Trực tiếp Trạng thái Git**
   - Chạy `git status --short`, kiểm tra nhánh hiện tại và commit `HEAD`.
   - Ghi nhận các file đang sửa dở hoặc untracked cần được bảo toàn.

2. **Nạp Agent Harness & Project Adapter**
   - Đọc [AGENTS.md](../../../AGENTS.md) (và `GEMINI.md` hoặc `README.md` ở gốc nếu có).
   - Nếu repo có tài liệu Agent Harness, đọc [REPO_GUIDE.md](../../../docs/agent/REPO_GUIDE.md) để điều hướng và [verification.md](../../../docs/development/verification.md) trước khi chạy bất kỳ test hay build nào.

3. **Lập bản đồ Cấu trúc, Stack & Entrypoints**
   - Liệt kê các thư mục cấp cao, manifests build/dependency, entrypoints service/app, mẫu cấu hình và thư mục test.
   - Xác định ngôn ngữ chính, frameworks, ports/processes runtime và ranh giới lưu trữ bền vững.

4. **Đối chiếu Tài liệu với Code**
   - Định vị tổng quan kiến trúc, requirements, specs và ADRs (`docs/` nếu có).
   - Ghi nhận mâu thuẫn giữa tài liệu và code/config hiện tại thay vì âm thầm chọn một bên.
   - Phân loại lệnh test/eval theo side effects (offline so với LLM/API ngoài, ghi đĩa/DB) theo [RISK_AND_APPROVAL.md](../../../docs/agent/RISK_AND_APPROVAL.md).

5. **Bàn giao Tóm tắt Onboarding**
   - Báo cáo ngắn gọn: stack & entrypoints, hành vi `Confirmed` so với `Observed`, lệnh kiểm chứng an toàn, điểm nhạy cảm, quyết định mở/khoảng trống, và đề xuất cập nhật adapter nếu tài liệu điều hướng thiếu hoặc cũ.
