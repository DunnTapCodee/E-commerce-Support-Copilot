# Execution Plan — Giao diện Testing & Evaluation (Phong cách Facebook) & Lộ trình Cuốn chiếu

> **Cách dùng:** Execution Plan mở rộng / đa phiên theo lộ trình cuốn chiếu (`docs/agent/TASK_PROTOCOL.md`, `docs/agent/CONTEXT_AND_MEMORY.md`).
> **Quy tắc:** Ô milestone được tick chỉ thể hiện bước đó đã làm xong; **không** phải bằng chứng kiểm chứng trừ khi có output lệnh thực tế ở Mục 8. Tuyệt đối không lưu secrets, API keys, PII hoặc full raw logs tại đây.

---

## 1. Định danh & Trạng thái Tác vụ

- **Task ID:** `TASK-20261202-testing-evaluation-ui-shell-and-roadmap-plan`
- **Tên tác vụ:** Xây dựng thanh icon điều hướng phong cách Facebook, bộ giao diện kép Testing & Evaluation Dashboard và Lộ trình Tích hợp Cuốn chiếu
- **Thời điểm Tạo / Cập nhật:** `2026-12-03T23:07:00+07:00`
- **Task Status:** `IN_PROGRESS` *(Wave 0 UI Shell, Nhóm 1 hợp nhất `T-1.1`..`T-1.3`, Nhóm 2 Behavioral `T-2.1`..`T-2.3`, và Nhóm 3 System Contracts/Resilience/E2E `T-3.1`..`T-3.3` đã hoàn thành và kiểm chứng cục bộ; các giai đoạn `S2`, `S5`–`S6` và `T-28`/`T-29` vẫn ở trạng thái planned)*
- **Implementation Status:** `PARTIAL` *(Wave 0 + Nhóm 1–3 `T-1.1`..`T-3.3` `IMPLEMENTED`; `S2`, `S5`–`S6` `PLANNED`)*
- **Verification Status:** `LOCALLY_VERIFIED` *(Offline 94/94 pytest qua các nhóm 1–3 & bộ tích hợp/ADR cốt lõi; frontend `tsc`, 8/8 `npm run test:unit`, `vite build`; `docs-link-check` & `validate_skills.py` đều pass)*
- **Approval Status:** `NOT_REQUIRED` *(Phạm vi UI shell frontend, unit test và tài liệu tác vụ `R1`/đã ủy quyền `R2`)*

---

## 2. Mục tiêu & Kết quả Kỳ vọng

- **Mục tiêu:** Xây dựng bộ khung UI rõ ràng, minh bạch trên `/staff`, tách biệt **Testing** (Verification: Đúng/Sai trên 29 hạng mục checklist) và **Evaluation** (Measurement & Release Gates: Dataset Explorer + 20 hạng mục đo lường qua 3 tầng metrics + production gates), theo bố cục thanh icon trên cùng + Professional Dashboard kiểu Facebook, và tách rạch ròi giữa `UI Preview` minh họa với kết quả `Live API` thật.
- **Kết quả kỳ vọng:**
  1. Execution Plan chuẩn tại [tài liệu này](./TASK-20261202-testing-evaluation-ui-shell-and-roadmap-plan.md) dẫn dắt lộ trình cuốn chiếu (`Wave 0`..`Wave 4`).
  2. Module danh mục thuần & phân giải chế độ nghiêm ngặt tại [qa-catalog.ts](../../frontend/src/lib/qa-catalog.ts) phủ đủ 29 mục Testing (`T-01`..`T-29`), Dataset Explorer (`E-00A`..`E-00C`) và 20 mục Evaluation (`E-01`..`E-20`).
  3. Các components dashboard dạng mô-đun trong `frontend/src/features/qa/` (`QaWorkspaceShell.tsx`, `QaVisualRenderer.tsx`, `TestingWorkspaceView.tsx`, `EvaluationWorkspaceView.tsx`) hỗ trợ sidebar accordion thu gọn, KPI cards chọn được, biểu đồ/bảng tương tác SVG, trình xem mẫu/bằng chứng mở rộng và thanh phải live probe.
  4. Thanh điều hướng icon kiểu Facebook kèm tooltip tức thời trên `/staff` trong [App.tsx](../../frontend/src/App.tsx).
  5. Unit tests trong [qa-catalog.test.mjs](../../frontend/src/lib/__tests__/qa-catalog.test.mjs) chứng minh tính đầy đủ và cô lập chống tô hồng số liệu giữa chế độ `preview` và `live`.

---

## 3. Phạm vi & Ngoài phạm vi

- **Trong phạm vi (In Scope):**
  - Giai đoạn 0 (`Wave 0`) khung UI cho 2 tab `Testing` và `Evaluation` nằm ngang hàng ở thanh điều hướng cấp cao nhất trên `/staff`.
  - Biểu diễn trực quan sạch (ở chế độ `UI Preview`) cho toàn bộ mẫu checklist/evaluation từ [Tài liệu Testing](../testing/README.md) và [Tài liệu Evaluation](../evaluation/README.md).
  - Tích hợp `Live API` trung thực nối các endpoint `/evaluation/summary`, `/evaluation/run` và `/evaluation/probe` qua [api-client.ts](../../frontend/src/lib/api-client.ts).
  - Lộ trình cuốn chiếu (`W1`–`W4`) ánh xạ các runner backend, benchmark do thành viên nhóm tạo và kết nối UI.
- **Ngoài phạm vi (Out of Scope / Non-Goals):**
  - **Hoãn theo chỉ đạo người dùng:** Điều khiển Chaos / Sandbox Fault Simulation tương tác trên UI (giữ ngoài Wave 0).
  - Tự tạo hay bịa đặt các bộ benchmark production cuối cùng (được đội ngũ chuẩn bị và review riêng).
  - Xóa file legacy [EvaluationDashboardView.tsx](../../frontend/src/features/evaluation/EvaluationDashboardView.tsx).

---

## 4. Requirements, Specifications & ADRs Liên quan

- **Requirements:** `FR-UI-001`, `FR-UI-004` ([Requirements Baseline v1](../product/requirements.md))
- **Specifications & Kho Tri thức:**
  - [Testing Master Checklist (29 hạng mục)](../testing/README.md)
  - [Evaluation Master Checklist (20 hạng mục)](../evaluation/README.md)
  - [Verification Engineering Baseline v1](../development/verification.md)
- **ADRs & Hướng dẫn Repo:**
  - [ADR-001 Primary UI React/Vite](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md)
  - [ADR-002 Intent LLM Primary & ML Fallback](../decisions/ADR-002-intent-llm-primary-ml-fallback.md)
  - [ADR-003 Vietnam Timezone +07:00](../decisions/ADR-003-vietnam-time-no-12h-offset.md)
  - [ADR-004 TLS Verification Default Enabled](../decisions/ADR-004-tls-verification-default-enabled.md)
  - [Repository Guide](../agent/REPO_GUIDE.md)

---

## 5. Ràng buộc & Phân loại Rủi ro

- **Mức rủi ro cao nhất (`R0`–`R3`):** `R2` (Tái cấu trúc điều hướng UI liên thành phần trên `/staff` + plan quản trị tác vụ bền vững; không sửa đổi DB/policy).
- **Ràng buộc cứng:**
  - Bảo toàn toàn bộ chỉnh sửa sẵn có trên working tree và untracked files (`artifacts/vector_store/policy_index.pkl`, `docs/agent/REPO_GUIDE.md`, `docs/Lý thuyết.docx`, `docs/PROJECT_CONTEXT.md`, `docs/PROJECT_DOSSIER.md`, `docs/evaluation/`, `docs/testing/`).
  - **Không tô hồng số liệu ngầm (`AGENTS.md`):** Dữ liệu mẫu minh họa CHỈ được xuất hiện trong chế độ `UI Preview` tường minh kèm nhãn `[MẪU MINH HỌA UI]`; chế độ `Live API` bắt buộc hiển thị dữ liệu thật từ backend hoặc trạng thái *"Chưa nạp Benchmark / Đang chờ tích hợp cuốn chiếu"*.
  - Toàn bộ link Markdown nội bộ trong `docs/**/*.md` phải phân giải sạch cho `docs-link-check` của `.github/workflows/ci-offline.yml`.
  - Giữ nguyên [EvaluationDashboardView.tsx](../../frontend/src/features/evaluation/EvaluationDashboardView.tsx) trên đĩa để tránh gãy tham chiếu cũ.
- **Cổng phê duyệt cần xin:** Không cần cho Wave 0 (`R1`/`R2` được ủy quyền theo yêu cầu của người dùng). Các đợt sau khi đưa vào bộ benchmark thật hoặc release gates sẽ đánh giá lại ranh giới `R2`/`R3` riêng.

---

## 6. Hướng Tiếp cận & Lộ trình Cuốn chiếu

### Kiến trúc Wave 0
1. **Thanh Điều hướng Trên (`App.tsx`):** Dải tab chỉ gồm icon căn giữa kiểu Facebook cho 7 màn hình Staff (`Copilot`, `Khách hàng`, `Chính sách`, `Biến động`, `Telemetry`, vạch ngăn, `Testing`, `Evaluation`) kèm thanh xanh dưới tab đang chọn, hiệu ứng hover bo tròn và tooltip nổi tức thời (`overflow-visible` trên `<nav>`).
2. **Khung Workspace Kép (`QaWorkspaceShell.tsx`):** Bố cục Facebook Professional Dashboard với sidebar accordion thu gọn bên trái (`Trang tổng quan` + nhóm mục checklist kèm chấm trạng thái) và lưới 12 cột bất đối xứng bên phải (`8` cột phân tích & bảng bằng chứng + `4` cột thanh readiness/live-probe/spec).
3. **An toàn Chế độ (`qa-catalog.ts`):** Danh mục TypeScript thuần + hàm `resolveSelectionView()` đảm bảo số liệu preview không bao giờ lọt sang chế độ `live`.

### Lộ trình Tích hợp Cuốn chiếu (6 Giai đoạn đã Chốt)
Thực hiện trụ cột **Testing** trước (Giai đoạn 1–4, không phụ thuộc benchmark ngoài) trong khi đồng đội chuẩn bị và duyệt benchmark, sau đó lấp đầy trụ cột **Evaluation** (Giai đoạn 5–6):

- **Giai đoạn 1 (`[PLANNED]` — Testing Nhóm 1: Nền tảng Code, Dữ liệu & Pipeline `T-01`..`T-09`):**
  - *Không bị chặn bởi benchmark — chạy 100% trên codebase, `policies.json` và `mock_orders.json` hiện tại.*
  - **Nhịp 1A (`T-01`..`T-05`):** Static Analysis (`verify=False`, `+12h`), Type Checking (`tsc --noEmit`), Data Schema & Integrity, Temporal/Timezone `+07:00`, và **Data Leakage & Split Check (`T-05`)**.
  - **Nhịp 1B (`T-06`..`T-09`):** Backend Unit, Frontend Unit, Artifact Loading/Repro (`T-08`), và Indexing/Training Smoke (`T-09`).
- **Giai đoạn 2 (`[PLANNED]` — Testing Nhóm 4: Guardrails, Bảo mật & Quyền riêng tư `T-19`..`T-24`):**
  - Biên Confidence `0.599`/`0.600`/`NaN` & khóa tài chính, phát hiện lỗi `/health`, gán nhãn model/backend trung thực, Prompt Injection/Jailbreak, cô lập IDOR & nhiều đơn (`T-23`), che PII & TLS `ADR-004` (`T-24`).
- **Giai đoạn 3 (`[PLANNED]` — Testing Nhóm 2: Behavioral CheckList & Đa lượt `T-10`..`T-14`):**
  - MFT (16+1 intents), Hard Invariance (`INV`), Controlled Non-Invariance (`T-12`), Directional Minimal Pairs (`DIR`), và Hội thoại đa lượt có trạng thái (`T-14`).
- **Giai đoạn 4 (`[PLANNED]` — Testing Nhóm 3, 5, 6 + Tổng quan Testing `T-15`..`T-18`, `T-25`..`T-29`):**
  - DTO/schema contracts, Fail-closed `ADR-002`, parity SSE `/query_stream` vs `/query` (`T-17`), Gateway fallback suy giảm, Circuit Breaker, đồng thời SQLite WAL, E2E `/customer` ↔ `/staff`, Versioning/Rollback (`T-28`), CI Offline Gate (`T-29`), và Testing Overview (`29/29`).
- **Giai đoạn 5 (`[BLOCKED chờ benchmark được người duyệt]` — Evaluation Nhóm 0, Tier 1 & Tier 2 `BM-*`, `E-01`..`E-11`):**
  - Nạp benchmarks đã duyệt (`nlu_benchmark.csv`, RAG 60–80 queries, `e2e_eval_dataset.jsonl`) vào Nhóm 0; tính & trực quan hóa Tier 1 và Tier 2 (3-Layer Test Oracle funnel + Wilson 95% CI).
- **Giai đoạn 6 (`[PLANNED]` — Evaluation Tier 3, Tier 4 & Tổng quan Evaluation `E-12`..`E-20`):**
  - Đấu nối telemetry nhân viên sửa nháp vào Tiered NED (`E-12`), Rubber-Stamping $T_{\min}(d)$ (`E-13`), Human Error Triage (`E-14`), UAT & Honeypot (`E-15`), Live `PSI` Drift & Shadow Mode (`E-16`..`E-17`), Canary/A-B (`E-18`), System Quality Card (`E-19`) và cổng `GO / NO-GO` 4 tầng (`E-20`).

---

## 7. Các bước Triển khai / Milestones

> Gắn nhãn từng bước với `[PLANNED]`, `[IN_PROGRESS]`, `[IMPLEMENTED]`, `[VERIFIED]`, hoặc `[BLOCKED]`.

### Giai đoạn / Wave 0 — Khung UI & Baseline Plan
- [x] **M1 (`[VERIFIED]`):** Tạo Execution Plan chuẩn (`docs/tasks/TASK-20261202-testing-evaluation-ui-shell-and-roadmap-plan.md`) và QA catalog + mode resolver nghiêm ngặt (`frontend/src/lib/qa-catalog.ts`).
- [x] **M2 (`[VERIFIED]`):** Xây dựng khung dashboard kiểu Facebook, SVG/table visual renderer, Testing workspace và Evaluation workspace (`frontend/src/features/qa/QaVisualRenderer.tsx`, `QaWorkspaceShell.tsx`, `TestingWorkspaceView.tsx`, `EvaluationWorkspaceView.tsx`, `useLiveQaReport.ts`).
- [x] **M3 (`[VERIFIED]`):** Nâng cấp thanh điều hướng `/staff` lên icon tabs căn giữa kiểu Facebook với tooltip tức thời (`frontend/src/App.tsx`).
- [x] **M4 (`[VERIFIED]`):** Bổ sung unit tests (`frontend/src/lib/__tests__/qa-catalog.test.mjs`, cập nhật `frontend/package.json`) và chạy toàn bộ kiểm tra offline an toàn.

### Các Giai đoạn Thực thi Cuốn chiếu (Theo dõi Đa phiên)
- [x] **S1A (`[VERIFIED]`):** Testing Nhóm 1A (`T-01`..`T-05`: Static product code, Typecheck, Schema, Temporal `+07:00` + kiểm tra đồng hồ UI, Data Leakage) — `evaluation/testing_suite/` + Gateway `POST /api/v1/copilot/testing/run` + `FoundationsTestPanel.tsx` + `tests/test_testing_foundations.py`.
- [x] **S1B (`[VERIFIED]`):** Testing Nhóm 1B (`T-06`..`T-09`: Backend/Frontend Unit, Artifact Repro, Indexing/Training Smoke) + đặt tên 1-1 `t01_`..`t09_` trong `evaluation/testing_suite/foundations/`.
- [ ] **S2 (`[PLANNED]` — Tiếp theo):** Testing Nhóm 4 (`T-19`..`T-24`: Guardrails `0.60`, Attribution, Injection, IDOR, PII/TLS).
- [x] **S3 (`[VERIFIED]`):** Testing Nhóm 2 (`T-2.1`..`T-2.3`: Hiểu cơ bản & Tách thông tin, Biến đổi câu chữ/Đổi ý/Ca bức xúc, Trí nhớ & An toàn hội thoại nhiều lượt) + bảng `TestingSpecimen` & thanh phân bố trên `T-1.1`..`T-2.3`.
- [x] **S4A (`[VERIFIED]`):** Testing Nhóm 3 Hợp nhất (`T-3.1`..`T-3.3`: parity REST vs SSE & `+07:00`/disconnect, phát hiện lỗi `/health` 6 service + `ADR-002` + Circuit Breaker, 30-worker SQLite WAL + FIFO queue + E2E 6-app). Phần còn lại ở Nhóm 5 (`T-28`–`T-29`) đang ở trạng thái planned.
- [ ] **S5 (`[BLOCKED]` chờ benchmarks do con người tuyển chọn):** Evaluation Nhóm 0 (`BM-*`), Tier 1 (`E-01`..`E-07`) & Tier 2 (`E-08`..`E-11`).
- [ ] **S6 (`[PLANNED]`):** Evaluation Tier 3 (`E-12`..`E-15`), Tier 4 (`E-16`..`E-20`) & Evaluation Overview (`GO / NO-GO`).

---

## 8. Chiến lược Kiểm chứng & Bằng chứng Quan sát

- **Các lệnh An toàn Dự kiến:**
  - `cd frontend && npx tsc --noEmit` — Kiểm tra tĩnh TypeScript (không side effects).
  - `cd frontend && npm run test:unit` — Chạy `chat-helpers.test.mjs` và `qa-catalog.test.mjs` trong thư mục tạm Node.
  - `cd frontend && npm run build` — Kiểm chứng đóng gói production Vite (xuất ra `frontend/dist/` đã gitignore).
  - `docs-link-check` từ `.github/workflows/ci-offline.yml` — Kiểm tra chỉ đọc toàn bộ link tương đối Markdown dưới `docs/`.
  - `DISABLE_EXTERNAL_LLM=true DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=true python -m pytest tests/test_contracts_and_integration.py tests/test_evaluation_dashboard_runner.py -v` — Kiểm tra hồi quy contract backend & evaluation runner offline.
- **Kết quả Kiểm chứng Quan sát được (Nhóm 3 `T-3.1`..`T-3.3` + hồi quy đầy đủ `T-1.1`..`T-2.3` — chạy ngày 2026-12-03):**
  - `Command:` `$env:DISABLE_EXTERNAL_LLM="true"; $env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"; python -m pytest tests/test_testing_foundations.py tests/test_testing_behavioral.py tests/test_testing_system_resilience.py tests/test_conversation_service.py tests/test_contracts_and_integration.py tests/test_architecture_decisions_alignment.py tests/test_e2e_customer_staff_sync.py tests/test_load_concurrency.py tests/test_llm_failover_and_offline_isolation.py tests/test_gateway_rag_fallback.py -v` -> `exit code 0` (`94/94` passed trong `47.20s`)
  - `Command:` `python -c "from evaluation.testing_suite.runner import run_testing_group; r = run_testing_group('t-contracts'); ..."` -> `GROUP: PASS` (`T-3.1` `PASS` `[3,4,3]` specimens, `T-3.2` `PASS` `[6,4,4]` specimens, `T-3.3` `PASS` `[2,2,3]` specimens)
  - `Command:` `Set-Location frontend; npx tsc --noEmit; npm run test:unit; npm run build` -> `exit code 0` (`8/8` unit tests passed, `tsc --noEmit` sạch, `vite build` trong `5.22s`)
  - `Command:` `docs-link-check` (`BROKEN: []`) & `python scripts/validate_skills.py` (`SKILLS VALID (3)`) -> `exit code 0`
  - `Limitations:` Kiểm chứng Phần 3 chạy trên 6-app ASGI trong tiến trình + SQLite WAL trong `TemporaryDirectory` cô lập; các bài diễn tập lỗi container Docker thực tế (`docker stop`, cấu hình port/env) vẫn tách riêng.

---

## 9. Phụ thuộc & Blockers

- **Blockers hiện tại (chỉ cho Wave 1+, KHÔNG chặn Wave 0 UI shell):**
  - Đồng đội đang tuyển chọn và duyệt thủ công các bộ dữ liệu benchmark chuẩn (`nlu_benchmark.csv`, bộ 60–80 truy vấn RAG, `e2e_eval_dataset.jsonl`).
  - `OD-002` (Module 1 trained ML artifacts trong `artifacts/models/intent/`), `OD-003` (kiểm tra TLS live CKEY.VN), `OD-006` (SLAs định lượng).
- **Giả định đang dựa vào:** `ASM-001`..`ASM-007` trong [docs/assumptions.md](../assumptions.md), cùng `ADR-001` xác nhận `frontend/` là UI React/Vite chính.

---

## 10. Tiêu chí Nghiệm thu / Definition of Done (Wave 0)

- [x] Thanh trên cùng tại `/staff` hiển thị 7 tab icon căn giữa (`Copilot`, `Khách hàng`, `Chính sách`, `Biến động`, `Telemetry`, `Testing`, `Evaluation`) kèm vạch xanh dưới tab đang chọn, hiệu ứng hover bo tròn và tooltip tức thời.
- [x] Cả hai tab `Testing` và `Evaluation` hiển thị khung Facebook Professional Dashboard (sidebar accordion bên trái phủ đủ 29 mục Testing và Dataset Explorer + 20 mục Evaluation, lưới 8+4 bất đối xứng bên phải).
- [x] Chế độ `UI Preview` gắn nhãn tường minh nội dung minh họa (`[MẪU MINH HỌA UI]`), và chế độ `Live API` cô lập tuyệt đối số liệu preview khỏi trạng thái backend thật.
- [x] `npx tsc --noEmit`, `npm run test:unit`, `npm run build`, `docs-link-check` và backend contract tests offline pass sau chỉnh sửa cuối với 0 side effects Git ngoài ý muốn.

---

## 11. Nhật ký Quyết định & Thay đổi Plan

| Timestamp | Thay đổi / Quyết định | Lý do / Bằng chứng | Trạng thái (`Confirmed` / `Observed`) |
| --- | --- | --- | --- |
| `2026-12-02T21:55:00+07:00` | Execution Plan Wave 0 ban đầu + Lộ trình Cuốn chiếu (`W1`–`W4`) | Người dùng chọn tách 2 tab icon `Testing` và `Evaluation` ở cấp cao nhất, bố cục Facebook Professional Dashboard, hoãn fault simulation và giao phần tuyển chọn benchmark cho đồng đội | `Confirmed` |
| `2026-12-02T22:00:00+07:00` | Triển khai và kiểm chứng offline Wave 0 UI shell | `tsc`, `npm run test:unit` (8/8), `vite build`, `docs-link-check` và `pytest` (14/14) đều pass | `Observed` |
| `2026-12-02T22:13:00+07:00` | Làm gọn vùng nội dung bên phải & badges ở sidebar | Người dùng rà soát UI và yêu cầu tạm ẩn các banner preview, ô KPI, thanh mẫu và widget thanh phải để giữ khung Wave 0 sạch sẽ trước khi tích hợp cuốn chiếu | `Confirmed` |
| `2026-12-02T22:39:00+07:00` | Chốt lộ trình cuốn chiếu 6 giai đoạn & khởi động Giai đoạn 1A | Người dùng xác nhận bắt đầu từ Testing Nhóm 1 (`Nhịp 1A: T-01..T-05`) trước Nhóm 4/2/3/5/6 và hoãn Evaluation Giai đoạn 5–6 tới khi có benchmark đã duyệt | `Confirmed` |
| `2026-12-03T08:17:30+07:00` | Triển khai & kiểm chứng Giai đoạn 1A (`T-01`..`T-05`) | Loại trừ kiểm tra docs/skills khỏi `T-01` theo yêu cầu; tách `evaluation/testing_suite/` & `evaluation/evaluation_suite/`; thêm cảnh báo lệch đồng hồ trình duyệt ở `T-04`; mọi kiểm tra đều pass (`20/20` pytest, `tsc`, `8/8` frontend unit, `vite build`) | `Observed` |
| `2026-12-03T08:27:30+07:00` | Mô-đun hóa `foundations/` & áp dụng kiểu chữ Facebook | Tách `foundations.py` thành `evaluation/testing_suite/foundations/{common,code_checks,data_schema,temporal_checks,leakage_checks}.py`, cập nhật font stack Facebook trong `index.css`, nâng cỡ chữ panel QA lên `14px–15px` và thêm thanh công cụ Chạy ở trên | `Confirmed` |
| `2026-12-03T09:04:00+07:00` | Giai đoạn 1B (`T-06`..`T-09`) & đặt tên `t01_`..`t09_` 1-1 | Đổi tên các file Giai đoạn 1A sang `t01_`..`t05_` và thêm `t06_backend_unit.py`..`t09_pipeline_smoke.py`; hoàn tất Nhóm 1 (`24/24` pytest, `8/8` frontend unit, `vite build`) | `Observed` |
| `2026-12-03T23:07:00+07:00` | Hợp nhất Nhóm 2 (`T-2.1`..`T-2.3`) & UI Testing 21 mục | Gộp 5 mục behavioral (`T-10`..`T-14`) thành 3 mục tiếng Việt dễ hiểu (`T-2.1` Hiểu cơ bản & Tách thông tin, `T-2.2` Biến đổi câu chữ/Đổi ý/Ca bức xúc, `T-2.3` Trí nhớ & An toàn hội thoại nhiều lượt) | `Confirmed` |
| `2026-12-03T23:45:00+07:00` | Hợp nhất & Triển khai Nhóm 3 (`T-3.1`..`T-3.3`) trên 6-App ASGI Harness | Gộp `T-15..T-18`, `T-20`, `T-25..T-27` thành 3 mục theo cơ chế (`T-3.1` REST/SSE Parity & Boundary, `T-3.2` 6/6 `/health` + `ADR-002` + Circuit Breaker, `T-3.3` SQLite WAL Concurrency + FIFO + E2E); danh mục testing còn 5 nhóm / 16 mục | `Confirmed` |

---

## 12. Tiến độ Hiện tại & Tham chiếu

- **Đã xong tới hiện tại:** Wave 0 UI shell sạch + **Nhóm 1 (`T-1.1`..`T-1.3`)** + **Nhóm 2 (`T-2.1`..`T-2.3`)** + **Nhóm 3 (`T-3.1`..`T-3.3`)** kèm bảng bằng chứng `TestingSpecimen` (`Input -> Expected -> Observed -> Verdict`), thanh phân bố trực quan và test tự động (`tests/test_testing_foundations.py`, `tests/test_testing_behavioral.py`, `tests/test_testing_system_resilience.py`).
- **Bước tiếp theo:** Đồng đội phụ trách **Nhóm 4 (`T-19`, `T-21`..`T-24`)** và **Nhóm 5 (`T-28`..`T-29`)**.
- **Tham chiếu:**
  - [Repository Guide](../agent/REPO_GUIDE.md)
  - [Verification Engineering Baseline v1](../development/verification.md)
  - [Testing Master Checklist](../testing/README.md)
  - [Evaluation Master Checklist](../evaluation/README.md)
