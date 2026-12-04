# Execution Plan: Cô lập `tests/test_policy_audit_rollback.py` để Test Offline An toàn

> **Quy tắc:** Ô milestone được tick chỉ thể hiện bước đó đã làm xong; **không** phải bằng chứng kiểm chứng trừ khi có output lệnh thực tế ở Mục 8. Tuyệt đối không lưu secrets, API keys, PII hoặc full raw logs tại đây.

---

## 1. Định danh & Trạng thái Tác vụ

- **Task ID:** `TASK-20261122-isolate-policy-audit-test`
- **Tên tác vụ:** `Cô lập tests/test_policy_audit_rollback.py cho kiểm thử offline an toàn`
- **Thời điểm Tạo / Cập nhật:** `2026-11-22T21:48:00+07:00`
- **Task Status:** `COMPLETED`
- **Implementation Status:** `IMPLEMENTED`
- **Verification Status:** `LOCALLY_VERIFIED`
- **Approval Status:** `NOT_REQUIRED (R1 — cô lập test theo phạm vi, cập nhật tài liệu verification và đồng bộ offline CI có thể hoàn tác mà không đổi hành vi production)`

---

## 2. Mục tiêu & Kết quả Kỳ vọng

- **Mục tiêu:** Loại bỏ side effects HTTP ngoài/cục bộ (`POST {RAG_SERVICE_URL}/api/v1/rag/sync-kb`) và xác minh cô lập đĩa/env sạch trong `tests/test_policy_audit_rollback.py` mà không làm thay đổi hành vi production của `document_service`, giúp bộ test chạy an toàn trong offline CI tất định.
- **Kết quả kỳ vọng:**
  - `tests/test_policy_audit_rollback.py` mock `PolicyManager.trigger_rag_sync` (qua `AsyncMock`) và assert 0 traffic HTTP ra ngoài (`httpx.AsyncClient` không được gọi) đồng thời kiểm chứng số lần gọi/hành vi sync khi thêm/sửa/rollback và tính lại trạng thái hết hạn hàng loạt.
  - Ghi nhận kết quả pytest local pass trong Mục 8 và Handoff.
  - `docs/development/verification.md` (`FR-POL-001`, §2.1 / §2.2) được đối soát theo kết quả kiểm chứng quan sát được (và cân nhắc đưa vào `.github/workflows/ci-offline.yml`).

---

## 3. Phạm vi & Ngoài phạm vi

- **Trong phạm vi (In Scope):**
  - `tests/test_policy_audit_rollback.py`
  - `docs/development/verification.md` (§1 `FR-POL-001`, §2.1 / §2.2)
  - Đồng bộ tùy chọn trong `.github/workflows/ci-offline.yml` (thêm `tests/test_policy_audit_rollback.py` vào `backend-offline-tests` sau khi xác minh an toàn offline)
  - Tài liệu theo dõi tác vụ: Execution Plan này và `docs/tasks/TASK-20261122-isolate-policy-audit-test-handoff.md`
- **Ngoài phạm vi (Out of Scope / Non-Goals):**
  - Sửa hành vi production trong `services/document_service/src/policy_manager.py`, `document_router.py`, `main.py`, `policy_filter.py` hoặc `services/rag_service/`
  - Refactor các tests không an toàn khác (`test_module3_orders.py`, `test_conversation_service.py`)
  - Khởi chạy live services (`rag_service`, `document_service`) hoặc gọi LLM/mạng thật
  - Chạy `git commit`, `git push`, `git reset`, `git clean` hoặc xóa `docs.zip`

---

## 4. Requirements, Specifications & ADRs Liên quan

- **Requirements:** `FR-POL-001` (Policy CRUD, `is_active` động, audit log, rollback, RAG sync), `NFR-TIME-001` (giờ Việt Nam `+07:00`, không lệch `+12h`) — xem [Requirements Baseline v1](../product/requirements.md) và [Verification Baseline v1](../development/verification.md)
- **Specifications:** Không có file riêng ngoài [Architecture Overview v1](../architecture/overview.md) (ranh giới `document_service` & `rag_service`)
- **ADRs / Architecture:** [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md), [Architecture Overview v1](../architecture/overview.md)

---

## 5. Ràng buộc & Phân loại Rủi ro

- **Mức rủi ro cao nhất (`R0`–`R3`):** `R1` (chỉ cô lập test & cập nhật tài liệu kiểm chứng; cập nhật `.github/workflows/ci-offline.yml` thuộc `R1`/`R2` cấu hình CI hoàn tác được — xem `docs/agent/RISK_AND_APPROVAL.md`)
- **Ràng buộc cứng:**
  - Bảo toàn mọi chỉnh sửa sẵn có trên working tree và untracked files (gồm `AGENTS.md`, `docs/agent/*`, `docs.zip`).
  - **Không** sửa hành vi runtime production của `document_service`.
  - Chỉ chạy offline (`DISABLE_EXTERNAL_LLM=true`, `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=true`); không kích hoạt đồng bộ `rag_service` thật hay chạm vào `data/knowledge_base/policies.json` / `policy_audit_logs.json`.
- **Cổng phê duyệt cần xin:** `Không (trong phạm vi R1/R2 được ủy quyền; chỉ xin phép nếu cần đổi code production hoặc phạm vi)`

---

## 6. Hướng Tiếp cận Đề xuất

### Phân tích Side-Effect đã Xác minh (`Observed` trong Session A)
1. **HTTP RAG Sync chưa Mock (`Blocker chính`):**
   - `services/document_service/src/policy_manager.py` gọi `await self.trigger_rag_sync()` (HTTP `POST {RAG_SERVICE_URL}/api/v1/rag/sync-kb`, mặc định `http://127.0.0.1:8002`) trong `create_policy`, `update_policy`, `delete_policy`, `rollback_policy` và `recompute_all_active_statuses(trigger_rag_sync=True)`.
   - Bốn tests trong `tests/test_policy_audit_rollback.py` chạm tới các nhánh chưa mock này:
     - `test_create_policy_auto_computes_active_and_records_audit`
     - `test_update_policy_date_automatically_recalculates_is_active`
     - `test_rollback_policy_restores_state_and_recomputes_active`
     - `test_batch_sync_active_status_detects_expired_and_logs_auto_expire`
   - Nếu `rag_service` đang chạy ở cổng `8002`, bài test sẽ âm thầm kích hoạt lập chỉ mục lại KB trên `policies.json`.
2. **Singleton lúc Import & Import dư thừa (`Kiểm tra phụ`):**
   - `services/document_service/src/config.py` gọi `load_dotenv(PROJECT_ROOT / ".env")` khi import.
   - `services/document_service/src/policy_manager.py` khởi tạo `policy_manager = PolicyManager()` ở cấp module khi import bằng `POLICIES_PATH` và `AUDIT_LOGS_PATH`.
   - `tests/test_policy_audit_rollback.py` import `filter_raw_policy` từ `policy_filter.py` (không dùng).
   - `self.client = TestClient(doc_main.app)` được khởi tạo không có block `with`, nên FastAPI `lifespan` không chạy trong `setUp`.

### Thiết kế Cô lập Dự kiến
1. Trong `tests/test_policy_audit_rollback.py`, patch `PolicyManager.trigger_rag_sync` bằng `unittest.mock.patch.object(..., new_callable=AsyncMock)` trong `setUp` và dọn qua `addCleanup` / `tearDown`.
2. Khóa/kiểm chứng `httpx.AsyncClient.post` không bao giờ bị gọi trong suite, đồng thời kiểm tra số lần gọi `trigger_rag_sync` khớp kỳ vọng (`FR-POL-001`).
3. Đảm bảo `test_policy_audit_rollback.py` chạy sạch với `POLICIES_PATH` / `AUDIT_LOGS_PATH` cô lập trong `setUp` mà không sửa `policy_manager.py` production.
4. Chạy `pytest` trên `tests/test_policy_audit_rollback.py` và kiểm tra lại `git status --short` + `data/knowledge_base/` để xác nhận 0 thay đổi đĩa/DB.

---

## 7. Các bước Triển khai / Milestones

> Gắn nhãn từng bước với `[PLANNED]`, `[IN_PROGRESS]`, `[IMPLEMENTED]`, `[VERIFIED]`, hoặc `[BLOCKED]`.

- [x] **M1 (`[VERIFIED]`):** Đối chiếu trạng thái Git/filesystem qua Handoff (`TASK-20261122-isolate-policy-audit-test-handoff.md`), khảo sát `tests/test_policy_audit_rollback.py` & `services/document_service/src/policy_manager.py` quanh `trigger_rag_sync`.
- [x] **M2 (`[VERIFIED]`):** Patch `PolicyManager.trigger_rag_sync` bằng `AsyncMock` và khóa `httpx.AsyncClient.post` / `httpx.AsyncClient.request` trong `tests/test_policy_audit_rollback.py`; patch cả `doc_main.policy_manager`, đồng bộ offset ngày theo `get_vn_today()`, xóa unused imports và phủ test `delete_policy` + no-op batch sync (`0` sync calls).
- [x] **M3 (`[VERIFIED]`):** Chạy cô lập `pytest tests/test_policy_audit_rollback.py -v` (`10 passed in 2.86s`) và cả 8-suite offline CI `pytest` (`75 passed in 33.25s`) với biến môi trường offline, xác nhận `data/knowledge_base/` và `services/document_service/` giữ nguyên.
- [x] **M4 (`[VERIFIED]`):** Cập nhật `docs/development/verification.md` (`FR-POL-001`, §2.1, §2.2, §5), thêm `tests/test_policy_audit_rollback.py` vào `.github/workflows/ci-offline.yml`, và đánh dấu Plan/Handoff `COMPLETED` / `LOCALLY_VERIFIED`.

---

## 8. Chiến lược Kiểm chứng & Bằng chứng Quan sát

- **Các lệnh An toàn Dự kiến:**
  - `DISABLE_EXTERNAL_LLM=true DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=true python -m pytest tests/test_policy_audit_rollback.py -v`
  - `git status --short data/knowledge_base/`
  - Bộ CI tất định hiện hành trong `docs/development/verification.md` §2.1
- **Kết quả Kiểm chứng Quan sát được:**
  - `Command:` `$env:DISABLE_EXTERNAL_LLM="true"; $env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"; python -m pytest tests/test_policy_audit_rollback.py -v` -> `10 passed in 2.86s` (`git status --short data/knowledge_base/` sạch).
  - `Command:` `$env:DISABLE_EXTERNAL_LLM="true"; $env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"; $env:CONVERSATIONS_DB_PATH="$env:TEMP\ci_copilot_conversations.sqlite3"; python -m pytest tests/test_contracts_and_integration.py tests/test_architecture_decisions_alignment.py tests/test_llm_failover_and_offline_isolation.py tests/test_gateway_rag_fallback.py tests/test_guardrails.py tests/test_rbac_step1.py tests/test_conversation_order_pipeline.py tests/test_policy_audit_rollback.py -v` -> `75 passed in 33.25s`.
  - `Command:` Static guard check (`verify=False|hours=12`) -> `CLEAN: zero verify=False or hours=12` (exit code `0`).
  - `Command:` Docs internal link check (`docs/**/*.md`) -> `DOCS LINKS OK` (exit code `0`); `git diff services/document_service/` -> rỗng.
  - `Limitations:` `tests/test_policy_audit_rollback.py` chỉ kiểm chứng vòng đời/CRUD/audit/rollback của `PolicyManager` và `trigger_rag_sync` đã mock ở chế độ offline; bóc tách LLM/heuristic của `policy_filter` và tích hợp HTTP live `document_service -> rag_service /api/v1/rag/sync-kb` nằm ngoài phạm vi offline CI.

---

## 9. Phụ thuộc & Blockers

- **Blockers hiện tại:** `Không`
- **Giả định đang dựa vào:** `Không (đã kiểm tra trực tiếp hành vi trigger_rag_sync và cấu hình TestClient trong code)`

---

## 10. Tiêu chí Nghiệm thu / Definition of Done

- [x] `tests/test_policy_audit_rollback.py` phát sinh 0 outbound HTTP requests (`trigger_rag_sync` đã mock và xác minh; `httpx.AsyncClient.post` và `httpx.AsyncClient.request` không bị gọi).
- [x] `python -m pytest tests/test_policy_audit_rollback.py -v` pass toàn bộ dưới `DISABLE_EXTERNAL_LLM=true` mà không sửa `data/knowledge_base/`.
- [x] Code production của `services/document_service/` giữ nguyên vẹn.
- [x] `docs/development/verification.md` phản ánh chính xác trạng thái kiểm chứng mới của `tests/test_policy_audit_rollback.py` (và `.github/workflows/ci-offline.yml` đã thêm vào `backend-offline-tests`).
- [x] `git status --short` chỉ hiện đúng các thay đổi dự kiến của task đồng thời bảo toàn toàn bộ chỉnh sửa cũ và `docs.zip`.

---

## 11. Nhật ký Quyết định & Thay đổi Plan

- `2026-11-22T21:42:00+07:00` — Tạo Execution Plan ở Session A phục vụ chuẩn bị Cross-Session Pilot. Chủ đích dời phần sửa code/test sang Session B để kiểm chứng khôi phục đa phiên qua Session Handoff.
- `2026-11-22T21:48:00+07:00` — Hoàn tất thực thi Session B: cô lập `tests/test_policy_audit_rollback.py` (`10 passed`), đồng bộ `docs/development/verification.md` và `.github/workflows/ci-offline.yml`, kiểm chứng cả 8 bộ offline CI (`75 passed`), và bảo toàn các chỉnh sửa có sẵn (`AGENTS.md`, `docs/agent/*`, `docs.zip`).
