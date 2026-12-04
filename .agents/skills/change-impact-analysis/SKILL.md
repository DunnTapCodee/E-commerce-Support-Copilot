---
name: change-impact-analysis
description: >-
  Read-only pre-implementation dependency, contract, risk, and verification
  impact analysis before editing code, schemas, configs, or policies. Use when
  evaluating proposed changes to shared DTOs, APIs, guardrails, persistence, or
  cross-module boundaries to map callers, consumers, breaking risks, and
  minimal tests. Do not use for whole-repo onboarding (use repo-onboarding),
  resuming a handoff (use task-resume), or unrelated trivial Fast-path edits.
---

# Phân tích Tác động Thay đổi (Change Impact Analysis)

Đánh giá callers, contracts, bất biến, ranh giới rủi ro và nhu cầu kiểm chứng trước khi sửa code nhạy cảm hoặc liên ranh giới.

## Ràng buộc

- **Chỉ đọc trước khi triển khai (Read-only analysis first):** Không sửa source, schemas hay configs trừ khi đã được phép triển khai.
- **Truy vết có mục tiêu:** Dùng tìm kiếm symbol/reference (`git grep` / `Select-String`) thay vì quét toàn bộ codebase.
- **Không phát sinh side effects chưa đánh giá:** Không chạy live services, bộ test chưa cô lập hay lời gọi ngoài trong lúc phân tích tác động.
- **Không lặp lại giao thức:** Tuân thủ [TASK_PROTOCOL.md](../../../docs/agent/TASK_PROTOCOL.md) cho luồng thực thi tổng thể.

## Quy trình

1. **Khoanh vùng Bề mặt Đề xuất**
   - Xác định chính xác target files, symbols, endpoints, schemas hoặc config keys.
   - Đọc [AGENTS.md](../../../AGENTS.md), [RISK_AND_APPROVAL.md](../../../docs/agent/RISK_AND_APPROVAL.md), và (nếu có) [REPO_GUIDE.md](../../../docs/agent/REPO_GUIDE.md) cùng [verification.md](../../../docs/development/verification.md).

2. **Ánh xạ Callers, Consumers & Trạng thái**
   - Lần theo callers phía trên, clients phía dưới, shared DTOs/types, persistent storage schemas và consumers của cấu hình/env.
   - Kiểm tra trực tiếp cả code producer và consumer trước khi kết luận tương thích interface.

3. **Kiểm tra Requirements, Specs & Bất biến**
   - Định vị requirements, specs, ADRs và bất biến an toàn bị ảnh hưởng (bảo mật/TLS, auth/RBAC, quy tắc tài chính/thời hạn, fail-closed fallbacks).

4. **Phân loại Tác động & Mức Rủi ro**
   - Tách bạch **Tác động `Confirmed`** (đã xác minh trong code/tests) khỏi **Tác động `Plausible`** (suy luận hoặc chưa kiểm chứng).
   - Gắn mức rủi ro cao nhất (`R0`–`R3`) và đánh dấu cổng phê duyệt nếu có (breaking schema change, data migration, đổi credential/bảo mật).

5. **Đề xuất Kiểm chứng An toàn Tối thiểu**
   - Liệt kê tập checks nhỏ nhất, an toàn side-effect bao phủ các file được sửa và consumers phía sau, kèm các vùng test bị chặn hoặc còn thiếu.
