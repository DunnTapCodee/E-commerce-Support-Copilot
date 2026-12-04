# Session Handoff: Cô lập `tests/test_policy_audit_rollback.py` để Test Offline An toàn

> **Quy tắc Trọng yếu:**
> 1. Tuyệt đối không chèn secrets, API keys, tokens, credentials, PII thô hoặc log terminal dài.
> 2. Repository Snapshot dưới đây chỉ ghi nhận trạng thái **tại thời điểm bàn giao**. Agent tiếp nhận **bắt buộc** phải chạy kiểm tra Git trực tiếp (`git status --short`, nhánh, `HEAD`) để đối chiếu lại trước khi hành động.

---

## 1. Định danh Handoff & Trạng thái 4 Trục

- **Task ID:** `TASK-20261122-isolate-policy-audit-test`
- **Tên tác vụ:** `Cô lập tests/test_policy_audit_rollback.py cho kiểm thử offline an toàn`
- **Thời điểm Handoff:** `2026-11-22T21:48:00+07:00`
- **Execution Plan Liên kết:** [TASK-20261122-isolate-policy-audit-test-plan.md](TASK-20261122-isolate-policy-audit-test-plan.md)
- **Task Status:** `COMPLETED`
- **Implementation Status:** `IMPLEMENTED`
- **Verification Status:** `LOCALLY_VERIFIED`
- **Approval Status:** `NOT_REQUIRED (R1 — cô lập test theo phạm vi, cập nhật tài liệu verification và đồng bộ offline CI có thể hoàn tác mà không đổi hành vi production)`

---

## 2. Mục tiêu, Phạm vi & Ràng buộc cần Bảo toàn

- **Mục tiêu Tác vụ:** Cô lập `tests/test_policy_audit_rollback.py` khỏi các lời gọi HTTP ra ngoài tới `rag_service` (`/api/v1/rag/sync-kb`) và xác minh an toàn đĩa/env để bộ test pass tất định ở chế độ offline mà không sửa code production của `document_service`.
- **Ràng buộc Cứng:**
  - Không reset, clean, commit, push hoặc ghi đè chỉnh sửa có sẵn trên working tree hay `docs.zip`.
  - Không sửa code production hoặc schemas của `services/document_service/`.
  - Chỉ chạy test offline (`DISABLE_EXTERNAL_LLM=true`, `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=true`); không khởi chạy `rag_service` hay chạm vào `data/knowledge_base/`.

---

## 3. Repository Snapshot lúc Handoff (Phải kiểm tra lại khi Resume)

- **Nhánh lúc Handoff:** `harness`
- **Commit HEAD lúc Handoff:** `d3b2e8b`
- **Files đã Tạo / Sửa bởi Tác vụ này:**
  - `tests/test_policy_audit_rollback.py` — `VERIFIED` (patch `PolicyManager.trigger_rag_sync` bằng `AsyncMock`, chặn `httpx.AsyncClient.post` / `httpx.AsyncClient.request`, patch `doc_main.policy_manager` song song với `document_router.policy_manager`, đồng bộ kiểm tra ngày theo `get_vn_today()`, xóa unused imports, và bổ sung test `delete_policy` + no-op batch sync)
  - `docs/development/verification.md` — `VERIFIED` (cập nhật ghi chú `FR-POL-001`, đưa `tests/test_policy_audit_rollback.py` lên §2.1, gỡ khỏi §2.2, và cập nhật §5 CI baseline từ 7 lên 8 offline suites)
  - `.github/workflows/ci-offline.yml` — `VERIFIED` (thêm `tests/test_policy_audit_rollback.py` vào `backend-offline-tests`)
  - `docs/tasks/TASK-20261122-isolate-policy-audit-test-plan.md` — `COMPLETED`
  - `docs/tasks/TASK-20261122-isolate-policy-audit-test-handoff.md` — `COMPLETED` (hồ sơ tác vụ đã đóng)
- **Thay đổi Có sẵn / Không liên quan trên Working Tree cần Bảo vệ:**
  - `AGENTS.md` (modified)
  - `docs/agent/REPO_GUIDE.md` (modified)
  - `docs/agent/RISK_AND_APPROVAL.md` (modified)
  - `docs/agent/TASK_PROTOCOL.md` (modified)
  - `docs/agent/CONTEXT_AND_MEMORY.md` (modified ở Phase IV)
  - `docs/agent/templates/EXECUTION_PLAN.md` (modified ở Phase IV)
  - `docs/agent/templates/SESSION_HANDOFF.md` (modified ở Phase IV)
  - `docs.zip` (untracked)

---

## 4. Công việc Đã xong & Phát hiện Chính

- **Hoàn thành ở Session A:**
  - Khảo sát `tests/test_policy_audit_rollback.py` và các phụ thuộc trực tiếp trong `services/document_service/src/` mà không sửa file code hay test nào.
  - Chuẩn bị Execution Plan liên kết (`TASK-20261122-isolate-policy-audit-test-plan.md`) và Handoff này.
- **Hoàn thành ở Session B:**
  - Đối chiếu Git state trực tiếp (`harness` @ `d3b2e8b`) với Mục 3 và bảo toàn toàn bộ chỉnh sửa sẵn có cùng `docs.zip`.
  - Cô lập `tests/test_policy_audit_rollback.py` bằng `AsyncMock` trên `PolicyManager.trigger_rag_sync`, khóa `httpx.AsyncClient.post` và `httpx.AsyncClient.request` (kiểm chứng 0 lần gọi trong `tearDown` và từng test), cô lập cả `document_router.policy_manager` lẫn `doc_main.policy_manager` sang file tạm, chuyển ngày kiểm tra hết hạn sang `get_vn_today()`, dọn unused imports, và thêm độ phủ cho `DELETE /api/v1/documents/policies/{doc_id}` cùng no-op `sync-active-status` (`0` sync awaits).
  - Cập nhật `docs/development/verification.md` (`FR-POL-001`, §2.1, §2.2, §5) và `.github/workflows/ci-offline.yml`.
- **Quyết định Đã Xác nhận được Áp dụng:**
  - `ADR-003`: Xử lý múi giờ trong `calculate_active_status` và ngày test dùng giờ Việt Nam tường minh (`+07:00` / `get_vn_today()`) bỏ độ lệch `+12h` cũ.
  - Đáp ứng quy tắc kiểm chứng offline trong `docs/development/verification.md` (mock `PolicyManager.trigger_rag_sync` trước khi đưa vào CI).
- **Phát hiện Kỹ thuật Quan trọng (`Observed`):**
  1. `tests/test_policy_audit_rollback.py` cô lập thao tác ghi đĩa theo từng test case bằng `tempfile.mkdtemp()` (dọn dẹp qua `addCleanup`) và tiêm `PolicyManager` tạm vào cả `document_router.policy_manager` lẫn `doc_main.policy_manager`.
  2. `PolicyManager.trigger_rag_sync` được mock bằng `AsyncMock` và `httpx.AsyncClient.post` / `httpx.AsyncClient.request` không hề bị gọi qua toàn bộ 10 test methods.
  3. `data/knowledge_base/` (`new_policy.json`, `policies.json`, `policy_audit_logs.json`) và `services/document_service/` giữ nguyên vẹn (`git diff` rỗng).

---

## 5. Bằng chứng Kiểm chứng

- **Các Lệnh đã Chạy & Kết quả Quan sát (`Session B`):**
  - `$env:DISABLE_EXTERNAL_LLM="true"; $env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"; python -m pytest tests/test_policy_audit_rollback.py -v` -> `10 passed in 2.86s`
  - `$env:DISABLE_EXTERNAL_LLM="true"; $env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"; $env:CONVERSATIONS_DB_PATH="$env:TEMP\ci_copilot_conversations.sqlite3"; python -m pytest tests/test_contracts_and_integration.py tests/test_architecture_decisions_alignment.py tests/test_llm_failover_and_offline_isolation.py tests/test_gateway_rag_fallback.py tests/test_guardrails.py tests/test_rbac_step1.py tests/test_conversation_order_pipeline.py tests/test_policy_audit_rollback.py -v` -> `75 passed in 33.25s`
  - Static guard check (`verify=False|hours=12`) -> `CLEAN: zero verify=False or hours=12` (exit `0`)
  - Docs link check (`docs/**/*.md`) -> `DOCS LINKS OK` (exit `0`)
  - `git diff services/document_service/` -> rỗng; `git status --short data/knowledge_base/` -> sạch
- **Tests / Checks Chưa chạy hoặc Bị chặn:**
  - Tích hợp live `document_service` <-> `rag_service /api/v1/rag/sync-kb` và bóc tách LLM của `policy_filter` (nằm ngoài phạm vi offline CI).
  - `frontend` `npx tsc --noEmit` (không thay đổi trong tác vụ này).
- **Giới hạn Bằng chứng:**
  - Offline tests chỉ xác minh số lần gọi RAG sync đã mock và 0 traffic `httpx.AsyncClient`; việc lập lại chỉ mục RAG live đa service đòi hỏi khởi chạy cả hai service.

---

## 6. Việc Còn lại, Blockers & Hành động Kế tiếp

- **Các bước Còn lại:**
  - `Không — toàn bộ acceptance criteria của tác vụ đã hoàn thành và kiểm chứng cục bộ.`
  - *(Ghi chú theo dõi)*: `docs/agent/REPO_GUIDE.md` trước đó vẫn nhắc `test_policy_audit_rollback.py` trong ngoặc liệt kê test loại trừ; chủ đích giữ nguyên lúc bàn giao để bảo toàn chỉnh sửa sẵn có trên `docs/agent/REPO_GUIDE.md`.
- **Blockers hiện tại:** `Không`
- **Quyết định Mở cần từ Người dùng:** `Không`
- **Hành động Khuyến nghị Tiếp theo:** Review/chấp nhận diff khi sẵn sàng (`COMPLETED` / `LOCALLY_VERIFIED`).

---

## 7. Hướng dẫn Khôi phục cho Agent Tiếp nhận

Tuân thủ **Session Recovery Protocol** trong `docs/agent/CONTEXT_AND_MEMORY.md` (§6):

1. **Tập file Tối thiểu cần Đọc Trước (Nạp tăng dần):**
   - `AGENTS.md`, `docs/agent/REPO_GUIDE.md`, và `docs/development/verification.md` (§1 `FR-POL-001` & §2.1–§2.2)
   - File Handoff này và [TASK-20261122-isolate-policy-audit-test-plan.md](TASK-20261122-isolate-policy-audit-test-plan.md)
   - `tests/test_policy_audit_rollback.py` và `services/document_service/src/policy_manager.py` (quanh `trigger_rag_sync`)
2. **Checklist Đối chiếu Trạng thái (Bắt buộc trước khi Sửa file):**
   - Chạy `git status --short`, `git rev-parse --abbrev-ref HEAD`, và `git rev-parse --short HEAD`.
   - Xác nhận `harness` @ `d3b2e8b` (hoặc ghi nhận commits/thay đổi mới) và bảo toàn mọi mục dirty/untracked liệt kê ở Mục 3.
3. **Các Hành động Tự động bị Cấm:**
   - Không chạy `git reset`, `git clean`, `git checkout --`, hoặc xóa `docs.zip`.
   - Không sửa hành vi production của `services/document_service/` để ép test pass.
   - Không đánh dấu `Verification Status` là verified nếu chưa có kết quả `pytest` pass chạy sau lần sửa cuối.
