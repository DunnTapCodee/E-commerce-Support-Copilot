# Execution Plan — Testing & Evaluation UI Shell (Facebook-Style) & Rolling-Wave Roadmap

> **Usage:** Extended / Multi-Session Rolling-Wave Plan (`docs/agent/TASK_PROTOCOL.md`, `docs/agent/CONTEXT_AND_MEMORY.md`).
> **Rule:** A checked milestone box indicates step completion only; it is **not** proof of verification unless backed by observed command output in Section 8. Never store secrets, API keys, PII, or full raw logs here.

---

## 1. Task Identity & Status

- **Task ID:** `TASK-20261202-testing-evaluation-ui-shell-and-roadmap-plan`
- **Task Title:** Build Facebook-Style Icon Top Bar, Dual Testing & Evaluation Dashboard Shells, and Rolling-Wave Integration Plan
- **Created / Updated At:** `2026-12-03T23:07:00+07:00`
- **Task Status:** `IN_PROGRESS` *(Wave 0 UI Shell, Consolidated Group 1 `T-1.1`..`T-1.3`, Group 2 Behavioral `T-2.1`..`T-2.3`, and Group 3 System Contracts/Resilience/E2E `T-3.1`..`T-3.3` completed and locally verified; Stages `S2`, `S5`–`S6` and `T-28`/`T-29` remain planned)*
- **Implementation Status:** `PARTIAL` *(Wave 0 + Groups 1–3 `T-1.1`..`T-3.3` `IMPLEMENTED`; Stages `S2`, `S5`–`S6` `PLANNED`)*
- **Verification Status:** `LOCALLY_VERIFIED` *(Offline 94/94 pytest across Groups 1–3 & core integration/ADR suites; frontend `tsc`, 8/8 `npm run test:unit`, `vite build`; `docs-link-check` & `validate_skills.py` all passed)*
- **Approval Status:** `NOT_REQUIRED` *(R1/authorized R2 frontend UI shell, unit test, and task-documentation scope)*

---

## 2. Goal & Expected Outcome

- **Objective:** Establish a clear, customer-transparent, modular UI shell on `/staff` separating **Testing** (Verification: True/False across 29 checklist items) and **Evaluation** (Measurement & Release Gates: Dataset Explorer + 20 evaluation items across 3 metric tiers + production gates), styled after the user's Facebook-style top icon bar + Professional Dashboard layout, and strictly separating illustrative `UI Preview` layouts from honest `Live API` results.
- **Expected Outcome:**
  1. Canonical persistent plan at [this document](./TASK-20261202-testing-evaluation-ui-shell-and-roadmap-plan.md) guiding rolling-wave implementation (`Wave 0`..`Wave 4`).
  2. Pure catalog & strict mode-resolution module at [qa-catalog.ts](../../frontend/src/lib/qa-catalog.ts) covering all 29 Testing items (`T-01`..`T-29`), Dataset Explorer (`E-00A`..`E-00C`), and 20 Evaluation items (`E-01`..`E-20`).
  3. Modular dashboard components in `frontend/src/features/qa/` (`QaWorkspaceShell.tsx`, `QaVisualRenderer.tsx`, `TestingWorkspaceView.tsx`, `EvaluationWorkspaceView.tsx`) supporting collapsible accordion sidebar, selectable KPI cards, interactive SVG/table visuals, expandable sample/evidence explorer, and right-rail live probe assistant.
  4. Updated Facebook-style icon navigation bar with instant hover tooltips on `/staff` in [App.tsx](../../frontend/src/App.tsx).
  5. Unit tests in [qa-catalog.test.mjs](../../frontend/src/lib/__tests__/qa-catalog.test.mjs) proving completeness and anti-greenwashing isolation between `preview` and `live` modes.

---

## 3. Scope & Non-Goals

- **In Scope:**
  - Phase 0 (`Wave 0`) UI shell for `Testing` and `Evaluation` tabs at the same top-level navigation tier on `/staff`.
  - Clean visual representation (in `UI Preview` mode) of all checklist/evaluation archetypes from [Testing Docs](../testing/README.md) and [Evaluation Docs](../evaluation/README.md).
  - Honest `Live API` integration wiring existing `/evaluation/summary`, `/evaluation/run`, and `/evaluation/probe` endpoints via [api-client.ts](../../frontend/src/lib/api-client.ts).
  - Rolling-wave roadmap (`W1`–`W4`) mapping future backend runners, human-curated benchmarks, and UI hookups.
- **Out of Scope (Non-Goals):**
  - **Deferred per user direction:** Interactive Chaos / Sandbox Fault Simulation controls on the UI (kept out of Wave 0; to be considered later if prioritized).
  - Generating or fabricating final production benchmark datasets (teammates are curating and human-reviewing the benchmarks separately).
  - Modifying backend Python microservices, database schemas, or deleting legacy [EvaluationDashboardView.tsx](../../frontend/src/features/evaluation/EvaluationDashboardView.tsx).

---

## 4. Relevant Requirements, Specifications & ADRs

- **Requirements:** `FR-UI-001`, `FR-UI-004` ([Requirements Baseline v1](../product/requirements.md))
- **Specifications & Knowledge Bases:**
  - [Testing Master Checklist (29 items)](../testing/README.md)
  - [Evaluation Master Checklist (20 items)](../evaluation/README.md)
  - [Verification Engineering Baseline v1](../development/verification.md)
- **ADRs & Repository Guides:**
  - [ADR-001 Primary UI React/Vite](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md)
  - [ADR-002 Intent LLM Primary & ML Fallback](../decisions/ADR-002-intent-llm-primary-ml-fallback.md)
  - [ADR-003 Vietnam Timezone +07:00](../decisions/ADR-003-vietnam-time-no-12h-offset.md)
  - [ADR-004 TLS Verification Default Enabled](../decisions/ADR-004-tls-verification-default-enabled.md)
  - [Repository Guide](../agent/REPO_GUIDE.md)

---

## 5. Constraints & Risk Classification

- **Highest Risk Level (`R0`–`R3`):** `R2` (Cross-cutting UI navigation restructure on `/staff` + persistent task governance plan; zero backend/DB/policy mutations).
- **Hard Constraints:**
  - Preserve all pre-existing working tree edits and untracked files (`artifacts/vector_store/policy_index.pkl`, `docs/agent/REPO_GUIDE.md`, `docs/Lý thuyết.docx`, `docs/PROJECT_CONTEXT.md`, `docs/PROJECT_DOSSIER.md`, `docs/evaluation/`, `docs/testing/`).
  - **Zero Silent Greenwashing (`AGENTS.md`):** Illustrative sample data MUST only appear in explicit `UI Preview` mode with a `[MẪU MINH HỌA UI]` indicator; `Live API` mode must strictly show real backend data or an explicit *"Chưa nạp Benchmark / Đang chờ tích hợp cuốn chiếu"* state.
  - All internal Markdown links under `docs/**/*.md` must resolve cleanly for `.github/workflows/ci-offline.yml` `docs-link-check`.
  - Keep existing [EvaluationDashboardView.tsx](../../frontend/src/features/evaluation/EvaluationDashboardView.tsx) untouched on disk to avoid breaking any external references.
- **Approval Gates Required:** None for Wave 0 (`R1`/`R2` authorized within user's explicit request). Future waves introducing real benchmark datasets or policy/model release gates will assess `R2`/`R3` boundaries individually.

---

## 6. Proposed Approach & Rolling-Wave Roadmap

### Wave 0 Architecture (This Session)
1. **Top Navigation (`App.tsx`):** Centered Facebook-style icon-only tab strip for the 7 Staff views (`Copilot`, `Khách hàng`, `Chính sách`, `Biến động`, `Telemetry`, divider, `Testing`, `Evaluation`) with active blue bottom bar, rounded pill hover highlight, and instant CSS floating hover tooltips (`overflow-visible` on `<nav>`).
2. **Dual Workspace Shell (`QaWorkspaceShell.tsx`):** Facebook Professional Dashboard layout with collapsible accordion sidebar on the left (`Trang tổng quan` + grouped checklist items with readiness dots) and asymmetric 12-column canvas (`8` cols analytics & evidence table + `4` cols readiness/live-probe/spec rail) on the right.
3. **Mode Safety (`qa-catalog.ts`):** Pure TypeScript catalog + `resolveSelectionView()` function guaranteeing preview metrics never leak into `live` mode.

### Rolling-Wave Integration Roadmap (6 Confirmed Stages)
Executing the **Testing** pillar first (Stages 1–4, zero external benchmark dependency) while teammates curate and human-review the benchmarks, then filling the **Evaluation** pillar (Stages 5–6):

- **Stage 1 (`[PLANNED]` — Testing Group 1: Code, Data & Pipeline Foundations `T-01`..`T-09`):**
  - *No benchmark blocker — 100% runnable on existing codebase, `data/policies.json`, and `data/mock_orders.json`.*
  - **Nhịp 1A (`T-01`..`T-05`):** Static Analysis (`verify=False`, `+12h`), Type Checking (`tsc --noEmit`), Data Schema & Integrity, Temporal/Timezone `+07:00` policy check, and **Data Leakage & Split Check (`T-05`)** (ready as the gatekeeper when teammates deliver benchmarks). Minimalist UI pattern: summary bar + `"Run check"` trigger + real evidence table.
  - **Nhịp 1B (`T-06`..`T-09`):** Backend Unit, Frontend Unit, Artifact Loading/Repro (`T-08`), and Indexing/Training Smoke (`T-09`) wired into Group 1.
- **Stage 2 (`[PLANNED]` — Testing Group 4: Guardrails, Security & Privacy `T-19`..`T-24`):**
  - Confidence `0.599`/`0.600`/`NaN` boundary & financial lock, `/health` fault detection, honest model/backend attribution, Prompt Injection/Jailbreak, IDOR & multi-order isolation (`T-23`), PII redaction & TLS `ADR-004` (`T-24`) + compact live probe input.
- **Stage 3 (`[PLANNED]` — Testing Group 2: Behavioral CheckList & Multi-turn `T-10`..`T-14`):**
  - MFT (16+1 intents), Hard Invariance (`INV`), Controlled Non-Invariance (`T-12`), Directional Minimal Pairs (`DIR`), and Multi-turn stateful rewriting (`T-14`).
- **Stage 4 (`[PLANNED]` — Testing Groups 3, 5, 6 + Testing Overview `T-15`..`T-18`, `T-25`..`T-29`):**
  - DTO/schema contracts, Fail-closed `ADR-002`, SSE `/query_stream` vs `/query` parity (`T-17`), Gateway degraded fallback, Circuit Breaker, SQLite WAL concurrency, E2E `/customer` ↔ `/staff`, Versioning/Rollback (`T-28`), CI Offline Gate (`T-29`), and Testing Overview (`29/29`).
- **Stage 5 (`[BLOCKED on human-reviewed benchmarks]` — Evaluation Group 0, Tier 1 & Tier 2 `BM-*`, `E-01`..`E-11`):**
  - Load human-reviewed benchmarks (`nlu_benchmark.csv`, RAG 60–80 queries, `e2e_eval_dataset.jsonl`) into Group 0; compute & visualize Tier 1 (LLM vs ML, 2D Slicing Heatmap with drill-down, INV/DIR metrics, `0.60` calibration curve, RAG ablation, Latency/Cost) and Tier 2 (3-Layer Test Oracle funnel + Wilson 95% CI). *(If a single benchmark like RAG golden queries arrives early, its slice can be pulled forward in parallel.)*
- **Stage 6 (`[PLANNED]` — Evaluation Tier 3, Tier 4 & Evaluation Overview `E-12`..`E-20`):**
  - Wire staff edit telemetry into Tiered NED (`E-12`), Rubber-Stamping $T_{\min}(d)$ (`E-13`), Human Error Triage (`E-14`), UAT & Honeypot Study (`E-15`), Live `PSI` Drift & Shadow Mode (`E-16`..`E-17`), Canary/A-B (`E-18`), System Quality Card (`E-19`), and 4-Layer Release Gate `GO / NO-GO` (`E-20`).

---

## 7. Implementation Steps / Milestones

> Tag each step with `[PLANNED]`, `[IN_PROGRESS]`, `[IMPLEMENTED]`, `[VERIFIED]`, or `[BLOCKED]`.

### Phase / Wave 0 — UI Shell & Plan Baseline
- [x] **M1 (`[VERIFIED]`):** Create canonical Execution Plan (`docs/tasks/TASK-20261202-testing-evaluation-ui-shell-and-roadmap-plan.md`) and QA catalog + strict mode resolver (`frontend/src/lib/qa-catalog.ts`).
- [x] **M2 (`[VERIFIED]`):** Build Facebook-style dashboard shell, SVG/table visual renderer, Testing workspace, and Evaluation workspace (`frontend/src/features/qa/QaVisualRenderer.tsx`, `QaWorkspaceShell.tsx`, `TestingWorkspaceView.tsx`, `EvaluationWorkspaceView.tsx`, `useLiveQaReport.ts`).
- [x] **M3 (`[VERIFIED]`):** Upgrade `/staff` top navigation bar to Facebook-style centered icon tabs with instant hover tooltips (`frontend/src/App.tsx`).
- [x] **M4 (`[VERIFIED]`):** Add unit tests (`frontend/src/lib/__tests__/qa-catalog.test.mjs`, update `frontend/package.json`) and run all safe offline verification checks.

### Rolling-Wave Execution Stages (Multi-Session Tracking)
- [x] **S1A (`[VERIFIED]`):** Testing Group 1A (`T-01`..`T-05`: Static product code, Typecheck, Schema, Temporal `+07:00` + UI clock check, Data Leakage) — modular `evaluation/testing_suite/` + Gateway `POST /api/v1/copilot/testing/run` + minimalist `FoundationsTestPanel.tsx` + `tests/test_testing_foundations.py`.
- [x] **S1B (`[VERIFIED]`):** Testing Group 1B (`T-06`..`T-09`: Backend/Frontend Unit, Artifact Repro, Indexing/Training Smoke) + 1-to-1 `t01_`..`t09_` file naming in `evaluation/testing_suite/foundations/`.
- [ ] **S2 (`[PLANNED]` — Next Up):** Testing Group 4 (`T-19`..`T-24`: Guardrails `0.60`, Attribution, Injection, IDOR, PII/TLS).
- [x] **S3 (`[VERIFIED]`):** Testing Group 2 (`T-2.1`..`T-2.3`: Basic Intent/Entity Extraction, Surface Perturbations/Reversals/Extreme Escalation, Multi-turn Stateful Memory & Safety Harness) + structured `TestingSpecimen` tables & visual distribution bar across `T-1.1`..`T-2.3`.
- [x] **S4A (`[VERIFIED]`):** Testing Group 3 Consolidated (`T-3.1`..`T-3.3`: REST vs SSE parity & `+07:00`/disconnect, 6-service `/health` fault detection + `ADR-002` + Circuit Breaker, 30-worker SQLite WAL + FIFO queue + 6-app E2E). Remaining in Group 5 (`T-28`–`T-29`) planned.
- [ ] **S5 (`[BLOCKED]` on human-curated benchmarks):** Evaluation Group 0 (`BM-*`), Tier 1 (`E-01`..`E-07`) & Tier 2 (`E-08`..`E-11`).
- [ ] **S6 (`[PLANNED]`):** Evaluation Tier 3 (`E-12`..`E-15`), Tier 4 (`E-16`..`E-20`) & Evaluation Overview (`GO / NO-GO`).

---

## 8. Verification Strategy & Observed Evidence

- **Planned Safe Commands:**
  - `cd frontend && npx tsc --noEmit` — TypeScript static check (no side effects).
  - `cd frontend && npm run test:unit` — Runs `chat-helpers.test.mjs` and `qa-catalog.test.mjs` in Node temp dirs.
  - `cd frontend && npm run build` — Verifies Vite production bundling (outputs to gitignored `frontend/dist/`).
  - `docs-link-check` Python inline script from `.github/workflows/ci-offline.yml` — Read-only verification of all Markdown relative links under `docs/`.
  - `DISABLE_EXTERNAL_LLM=true DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=true python -m pytest tests/test_contracts_and_integration.py tests/test_evaluation_dashboard_runner.py -v` — Offline backend contract & evaluation runner regression check.
- **Observed Verification Results (Group 3 `T-3.1`..`T-3.3` + `T-1.1`..`T-2.3` Full Regression — executed 2026-12-03):**
  - `Command:` `$env:DISABLE_EXTERNAL_LLM="true"; $env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"; python -m pytest tests/test_testing_foundations.py tests/test_testing_behavioral.py tests/test_testing_system_resilience.py tests/test_conversation_service.py tests/test_contracts_and_integration.py tests/test_architecture_decisions_alignment.py tests/test_e2e_customer_staff_sync.py tests/test_load_concurrency.py tests/test_llm_failover_and_offline_isolation.py tests/test_gateway_rag_fallback.py -v` -> `exit code 0` (`94/94` passed in `47.20s`)
  - `Command:` `python -c "from evaluation.testing_suite.runner import run_testing_group; r = run_testing_group('t-contracts'); ..."` -> `GROUP: PASS` (`T-3.1` `PASS` `[3,4,3]` specimens, `T-3.2` `PASS` `[6,4,4]` specimens, `T-3.3` `PASS` `[2,2,3]` specimens)
  - `Command:` `Set-Location frontend; npx tsc --noEmit; npm run test:unit; npm run build` -> `exit code 0` (`8/8` unit tests passed, `tsc --noEmit` clean, `vite build` in `5.22s`)
  - `Command:` `docs-link-check` (`BROKEN: []`) & `python scripts/validate_skills.py` (`SKILLS VALID (3)`) -> `exit code 0`
  - `Limitations:` Part 3 verification runs over in-process 6-app ASGI + SQLite WAL in isolated `TemporaryDirectory`; live Docker container chaos drills (`docker stop`, port/env wiring) remain intentionally separated.

---

## 9. Dependencies & Blockers

- **Active Blockers (for Wave 1+ only, does NOT block Wave 0 UI shell):**
  - Teammates are curating and human-reviewing the canonical benchmark datasets (`nlu_benchmark.csv`, RAG 60–80 query set, `e2e_eval_dataset.jsonl`).
  - `OD-002` (Module 1 trained ML artifacts in `artifacts/models/intent/`), `OD-003` (live CKEY.VN TLS check), `OD-006` (quantitative SLAs).
- **Assumptions Relied Upon:** `ASM-001`..`ASM-007` in [docs/assumptions.md](../assumptions.md), plus `ADR-001` confirming `frontend/` as the primary React/Vite UI.

---

## 10. Acceptance Criteria / Definition of Done (Wave 0)

- [x] Top bar on `/staff` renders 7 centered icon-only tabs (`Copilot`, `Khách hàng`, `Chính sách`, `Biến động`, `Telemetry`, `Testing`, `Evaluation`) with active bottom blue bar, rounded hover state, and instant hover tooltips.
- [x] Both `Testing` and `Evaluation` tabs render the Facebook Professional Dashboard shell (collapsible left accordion sidebar covering all 29 Testing items and Dataset Explorer + 20 Evaluation items, right asymmetric 8+4 grid with selectable KPI cards, visual renderer, filterable evidence table, and live probe rail).
- [x] `UI Preview` mode explicitly badges illustrative content (`[MẪU MINH HỌA UI]`), and `Live API` mode strictly isolates preview numbers from live backend state.
- [x] `npx tsc --noEmit`, `npm run test:unit`, `npm run build`, `docs-link-check`, and offline backend contract tests pass after final edits with zero unintended git side effects.

---

## 11. Decisions & Plan Changes Log

| Timestamp | Change / Decision | Rationale / Evidence | Status (`Confirmed` / `Observed`) |
| --- | --- | --- | --- |
| `2026-12-02T21:55:00+07:00` | Initial Wave 0 Execution Plan + Rolling-Wave Roadmap (`W1`–`W4`) | User selected separate `Testing` and `Evaluation` top-level icon tabs, Facebook Professional Dashboard layout, deferred fault simulation, and delegated benchmark curation to teammates | `Confirmed` |
| `2026-12-02T22:00:00+07:00` | Wave 0 UI shell implemented and verified offline | `tsc`, `npm run test:unit` (8/8), `vite build`, `docs-link-check`, and `pytest` (14/14) all passed | `Observed` |
| `2026-12-02T22:13:00+07:00` | Decluttered right content area & sidebar badges | User reviewed UI and asked to temporarily remove preview banners, KPI boxes, sample bars, and right-rail widgets to keep the Wave 0 shell clean before rolling-wave integration | `Confirmed` |
| `2026-12-02T22:39:00+07:00` | Locked 6-stage rolling-wave roadmap & Stage 1A kickoff | User confirmed starting with Testing Group 1 (`Nhịp 1A: T-01..T-05`) before Group 4/2/3/5/6 and deferring Evaluation Stages 5–6 until teammates deliver human-reviewed benchmarks | `Confirmed` |
| `2026-12-03T08:17:30+07:00` | Stage 1A (`T-01`..`T-05`) implemented & verified | Excluded docs/skills checks from `T-01` per user instruction; split `evaluation/testing_suite/` & `evaluation/evaluation_suite/`; added browser clock drift alert in `T-04`; all checks passed (`20/20` pytest, `tsc`, `8/8` frontend unit, `vite build`) | `Observed` |
| `2026-12-03T08:27:30+07:00` | Modularized `foundations/` & applied Facebook typography | Split monolithic `foundations.py` into `evaluation/testing_suite/foundations/{common,code_checks,data_schema,temporal_checks,leakage_checks}.py`, updated `index.css` to Facebook font stack, bumped QA panel text to `14px–15px`, and added top Run toolbar | `Confirmed` |
| `2026-12-03T09:04:00+07:00` | Stage 1B (`T-06`..`T-09`) & 1-to-1 `t01_`..`t09_` naming | Renamed Stage 1A files to `t01_`..`t05_` and added `t06_backend_unit.py`..`t09_pipeline_smoke.py`; Group 1 (`T-01`..`T-09`) complete and verified (`24/24` pytest, `8/8` frontend unit, `vite build`) | `Observed` |
| `2026-12-03T23:07:00+07:00` | Consolidated Group 2 (`T-2.1`..`T-2.3`) & 21-item Testing UI | Merged 5 behavioral items (`T-10`..`T-14`) into 3 plain-Vietnamese items (`T-2.1` Hiểu cơ bản & Tách thông tin, `T-2.2` Biến đổi câu chữ/Đổi ý/Ca bức xúc, `T-2.3` Trí nhớ & An toàn hội thoại nhiều lượt) while preserving `T-15`..`T-29` | `Confirmed` |
| `2026-12-03T23:45:00+07:00` | Consolidated & Implemented Group 3 (`T-3.1`..`T-3.3`) on 6-App ASGI Harness | Merged `T-15..T-18`, `T-20`, `T-25..T-27` into 3 mechanism-focused items (`T-3.1` REST/SSE Parity & Boundary, `T-3.2` 6/6 `/health` + `ADR-002` + Circuit Breaker, `T-3.3` SQLite WAL Concurrency + FIFO + E2E); testing catalog now 5 groups / 16 items | `Confirmed` |

---

## 12. Current Progress & References

- **Completed So Far:** Wave 0 clean UI shell + **Group 1 (`T-1.1`..`T-1.3`)** + **Group 2 (`T-2.1`..`T-2.3`)** + **Group 3 (`T-3.1`..`T-3.3`)** with structured `TestingSpecimen` evidence tables (`Input -> Expected -> Observed -> Verdict`), visual distribution bars, and automated tests (`tests/test_testing_foundations.py`, `tests/test_testing_behavioral.py`, `tests/test_testing_system_resilience.py`).
- **Next Action:** Teammates own **Group 4 (`T-19`, `T-21`..`T-24`)** and **Group 5 (`T-28`..`T-29`)**.
- **References:**
  - [Repository Guide](../agent/REPO_GUIDE.md)
  - [Verification Engineering Baseline v1](../development/verification.md)
  - [Testing Master Checklist](../testing/README.md)
  - [Evaluation Master Checklist](../evaluation/README.md)
