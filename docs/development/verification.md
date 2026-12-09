# Baseline Kỹ thuật Kiểm chứng (Verification Engineering Baseline v1)

> **Mục đích:** Ma trận kiểm chứng chính thức, phân loại tác dụng phụ (side-effect) của test, tách biệt AI/ML evaluation, kiểm tra bảo mật/quyền riêng tư và CI baseline tất định cho `E-commerce-Support-Copilot`.
> **Tài liệu liên kết:** [Requirements Baseline v1](../product/requirements.md), [Architecture Overview v1](../architecture/overview.md), [Intent Classification Spec](../specs/intent-classification.md), [Copilot Workflow Spec](../specs/copilot-workflow.md), [Assumptions Register](../assumptions.md), [REPO_GUIDE.md](../agent/REPO_GUIDE.md)
>
> **Chú giải Trạng thái Kiểm chứng (chỉ dựa trên bằng chứng thực tế):**
> - **`Verified`** — Đã có bằng chứng test tự động pass trên trạng thái code hiện tại cho toàn bộ phạm vi yêu cầu.
> - **`Partially Verified`** — Unit/mock test tất định hoặc test cô lập đã pass, nhưng tích hợp live, ML artifacts đã huấn luyện đầy đủ hoặc xác minh online vẫn đang chờ.
> - **`Not Verified`** — Đã triển khai hoặc ghi tài liệu nhưng chưa có độ phủ test thực thi tương xứng.
> - **`Blocked`** — Không thể kiểm chứng do thiếu ML artifacts, ràng buộc offline/credentials hoặc các quyết định mở (`OD-*`).

---

## 1. Ma trận Kiểm chứng Yêu cầu

| Req ID | Tóm tắt Yêu cầu | Modules | Spec | Tests / Checks Tự động | Trạng thái | Ghi chú / Khoảng trống |
| --- | --- | --- | --- | --- | --- | --- |
| `FR-UI-001`, `FR-UI-004` | UI React/Vite chính & nhãn model chính xác | `frontend/src/`, `conversation_service/src/main.py` | [SPEC-WF-001](../specs/copilot-workflow.md) | `frontend` `tsc --noEmit`; `test_contracts_and_integration.py::test_frontend_required_interface_fields_exist_in_pydantic_contracts` | `Partially Verified` | Đã kiểm chứng typecheck + schema contract; chưa có React component/E2E browser tests tự động hoàn chỉnh. |
| `FR-INT-001`, `FR-INT-002`, `FR-INT-003`, `FR-INT-004` | Luồng `LLM primary -> ML fallback -> safe human escalation`; cấu hình CKEY.VN; không fallback ngầm sang Gemini; `model_name` & `/health` trung thực | `services/intent_service/src/predictor.py`, `llm_classifier.py`, `main.py`; `conversation_service/src/main.py`; `gateway/src/main.py` | [SPEC-INT-001](../specs/intent-classification.md) | `test_architecture_decisions_alignment.py`, `test_llm_failover_and_offline_isolation.py`, `test_contracts_and_integration.py` | `Partially Verified` | Logic định tuyến/fail-closed đã `Verified` qua mocks; kiểm thử live CKEY.VN (`OD-003`) vẫn **Blocked** ở CI offline. |
| `FR-INT-005` | Song ngữ & chuẩn hóa tiếng Việt không dấu (16 `TARGET_INTENTS` chuẩn) | `services/intent_service/src/normalizer.py`, `llm_classifier.py`, `pipeline/dataset.py` | [SPEC-INT-001](../specs/intent-classification.md) | `test_intent_llm.py`, `test_robustness.py`, `test_mlip_evaluation.py` | `Partially Verified` | 16 intent chuẩn + `out_of_scope` đã chốt (`OD-004`) và đồng bộ trong `llm_classifier.py` & `tracker.py`; legacy sklearn `1.6.1` có thể phát warning trên `1.9.1`. |
| `FR-DLG-001`, `FR-DLG-002` | Lưu trữ hội thoại đa lượt + Gateway fallback độc lập & SSE + CircuitBreaker + đồng thời | `conversation_service/src/`, `gateway/src/main.py`, `clients.py`, `circuit_breaker.py` | [SPEC-WF-001](../specs/copilot-workflow.md) | `test_gateway_rag_fallback.py`, `test_contracts_and_integration.py`, `test_rbac_step1.py`, `test_conversation_order_pipeline.py`, `test_conversation_service.py`, `test_e2e_customer_staff_sync.py`, `test_load_concurrency.py` | `Partially Verified` | Đã kiểm chứng mocked Gateway primary/fallback/SSE/CircuitBreaker + handover + 30-worker WAL concurrency + vòng đời xóa nháp + SQLite cô lập; live multi-process E2E chưa chạy trong offline baseline. |
| `FR-RAG-001`, `FR-RAG-002` | Truy xuất chính sách JSON array (`bm25` mặc định) & soạn thảo CKEY.VN không fallback ngầm sang Gemini | `services/rag_service/src/main.py`, `retriever.py`, `generator.py`; `copilot_draft_engine.py` | [SPEC-WF-001](../specs/copilot-workflow.md) | `test_gateway_rag_fallback.py`, `test_contracts_and_integration.py`, `test_architecture_decisions_alignment.py`, `test_data_and_pipeline_quality.py` | `Partially Verified` | Contract `/retrieve`, recall Top-3 `bm25`/`tfidf` & lọc bẫy chính sách (`test_data_and_pipeline_quality.py`), và không fallback Gemini đã xác minh; so sánh `bm25` với `dense` dùng `scripts/benchmark_retrieval.py`. |
| `FR-ORD-001` | Tra cứu đơn & quy tắc hủy đơn | `services/telemetry_service/src/repository.py`, `conversation_service/src/tools/order_tools.py` | [SPEC-WF-001](../specs/copilot-workflow.md) | `test_module3_orders.py`, `test_conversation_order_pipeline.py`, `test_rbac_step1.py`, `test_data_and_pipeline_quality.py` | `Verified` (isolated unit/repo) | `test_module3_orders.py` cô lập qua `tempfile.TemporaryDirectory()` và đưa vào CI; bao phủ migration, tra cứu có index, LRU cache và quy tắc hủy đơn. |
| `FR-POL-001` | Policy CRUD, bóc tách/lọc, `is_active` động, audit log, rollback, đồng bộ RAG | `services/document_service/src/policy_manager.py`, `policy_filter.py`, `routers/` | [Architecture Overview](../architecture/overview.md) | `test_policy_audit_rollback.py`, `test_policy_filter.py`, `test_data_and_pipeline_quality.py` | `Partially Verified` | Schema/CRUD, bóc tách/heuristic fallback, `is_active` động, audit log, xóa, rollback và kích hoạt sync đã xác minh offline; lời gọi HTTP `rag_service /sync-kb` thật chưa kiểm chứng trong CI. |
| `FR-TEL-001`, `FR-TEL-002` | Audit log, chỉ số duyệt của nhân viên, drift/shadow APIs (`/audit/drift`, `/audit/shadow/evaluate`), an toàn PII của continual learning CSV | `services/telemetry_service/src/main.py`, `repository.py`, `metrics.py`; `scripts/export_continual_learning_dataset.py` | [SPEC-WF-001](../specs/copilot-workflow.md) | `test_architecture_decisions_alignment.py`, `test_contracts_and_integration.py`, `test_production_drift_and_shadow.py`, `test_mlip_evaluation.py` | `Verified` (unit/isolated) | Che PII, cờ tắt export, sắp xếp thời gian `+07:00`, phát hiện drift (`recent_records`) và so sánh shadow đã xác minh trên DB/file tạm. |
| `NFR-SEC-001`, `NFR-SEC-002` | `verify=True` mặc định + CA bundle; không hardcode keys; cô lập offline | `contracts/llm_failover.py`, `llm_classifier.py`, `generator.py`, `copilot_draft_engine.py` | [SPEC-INT-001](../specs/intent-classification.md) | Static check (`zero verify=False`), `test_architecture_decisions_alignment.py`, `test_llm_failover_and_offline_isolation.py` | `Partially Verified` | Unit/static checks đã **Verified**; live TLS handshake tới `https://api.xah.io/v1` đang **Blocked** (`ASM-001`, `OD-003`). |
| `NFR-TIME-001` | Giờ thực `Asia/Ho_Chi_Minh` (`+07:00`), không lệch `+12h`, sắp xếp hỗn hợp UTC/VN | `contracts/schemas.py`, `sqlite_state_store.py`, `state.py`, `policy_manager.py`, `repository.py`, `frontend/src/lib/time.ts` | [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md) | Static check (`zero hours=12`), `test_architecture_decisions_alignment.py`, `frontend` `tsc --noEmit` | `Verified` (backend + TS typecheck) | Unit backend + sắp xếp qua nửa đêm đã xác minh; runtime test trình duyệt cho `time.ts` chưa bổ sung. |
| `SC-001`..`SC-007` | Guardrails tài chính, thời hạn/superseded, confidence `0.60`, parity faithfulness (`0.70`), prompt injection, audit duyệt | `contracts/safety.py`, `services/gateway/src/guardrails.py`, `conversation_service/src/policies/` | [SPEC-WF-001](../specs/copilot-workflow.md) | `test_guardrails.py`, `test_conversation_service.py`, `test_robustness.py`, `test_mlip_evaluation.py`, `test_architecture_decisions_alignment.py` | `Verified` (quy tắc hiện tại & parity, đã chốt `OD-005`) | Quy tắc guardrail, tách scope/`0.60` confidence và đối chiếu faithfulness/số liệu đơn đã xác minh offline. |
| `NFR-PERF-001`, `NFR-QUAL-001`, `NFR-REL-002`, `NFR-COST-001` | Độ trễ production, chất lượng ML, availability, chi phí SLAs | Xuyên suốt | [Requirements](../product/requirements.md) §4 | Chưa có (targets đang `TBD`) | `Blocked` | Chờ chủ dự án chốt SLAs (`OD-006`) và Module 1 artifacts chuẩn (`OD-002`). |

---

## 2. Danh mục Test Suite & Phân loại Side-Effect

### 2.1 Bộ Offline Tất định An toàn đã Xác minh (Đủ chuẩn CI)

Chạy bằng lệnh:
```powershell
$env:DISABLE_EXTERNAL_LLM="true"
$env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"
$env:CONVERSATIONS_DB_PATH="$env:TEMP\ci_copilot_conversations.sqlite3"
python -m pytest tests/test_contracts_and_integration.py tests/test_architecture_decisions_alignment.py tests/test_llm_failover_and_offline_isolation.py tests/test_gateway_rag_fallback.py tests/test_guardrails.py tests/test_rbac_step1.py tests/test_conversation_order_pipeline.py tests/test_conversation_service.py tests/test_module3_orders.py tests/test_policy_filter.py tests/test_policy_audit_rollback.py tests/test_data_and_pipeline_quality.py tests/test_e2e_customer_staff_sync.py tests/test_load_concurrency.py tests/test_production_drift_and_shadow.py tests/test_order_actions_and_proactive_delay.py tests/test_replay_and_rollback.py tests/test_live_ops_faults.py tests/test_service_and_flow_testing_suite.py tests/test_tree_testing_suite.py tests/test_agent_skills.py tests/test_agent_harness_eval.py -v
```

| File Test | Loại Test | Mạng / LLM | Side Effects Đĩa / DB | An toàn CI? |
| --- | --- | --- | --- | --- |
| `tests/test_contracts_and_integration.py` | Contract, Integration, Privacy | Mocked (`httpx.MockTransport` / `ASGITransport`) | Chỉ Temp dir | **Có** |
| `tests/test_architecture_decisions_alignment.py` | Unit, Integration, TLS, Time | Mocked (`httpx`/`requests`) | Chỉ Temp SQLite/files | **Có** |
| `tests/test_llm_failover_and_offline_isolation.py` | Unit, Security/Isolation | Mocked; assert 0 calls | Chỉ Temp dir | **Có** |
| `tests/test_gateway_rag_fallback.py` | Integration, Contract | Mocked (`httpx.MockTransport`) | Không | **Có** |
| `tests/test_guardrails.py` | Unit (Safety Invariants) | Không | Không | **Có** |
| `tests/test_rbac_step1.py` | Unit, Integration | Mocked `_get_json` | Chỉ Temp SQLite | **Có** |
| `tests/test_conversation_order_pipeline.py` | Unit | Không | Chỉ đọc `data/mock_orders.json` | **Có** |
| `tests/test_conversation_service.py` | Conversation Unit (`ADR-002` fail-closed + memory/state) | Không | Temp dir SQLite (`CONVERSATIONS_DB_PATH`) | **Có** |
| `tests/test_module3_orders.py` | Order DB Integration | Không | Chỉ Temp dir SQLite | **Có** |
| `tests/test_policy_filter.py` | Policy Extraction & Parser Unit | `DISABLE_EXTERNAL_LLM=true` / `AsyncMock` | Không | **Có** |
| `tests/test_policy_audit_rollback.py` | Unit, Integration | Mocked (`trigger_rag_sync` & `httpx.AsyncClient`) | Chỉ Temp dir | **Có** |
| `tests/test_data_and_pipeline_quality.py` | Data Schema & RAG Index Regression (`bm25` + `tfidf`) | Không | Chỉ Temp dir index | **Có** |
| `tests/test_e2e_customer_staff_sync.py` | SQLite E2E Lifecycle & Draft Clear | Không | Chỉ Temp dir SQLite | **Có** |
| `tests/test_load_concurrency.py` | Concurrency / SQLite WAL Load (30 workers) | Không | Chỉ Temp dir SQLite | **Có** |
| `tests/test_production_drift_and_shadow.py` | Telemetry Drift & Shadow API Unit/Integration | Không (`TestClient` patch vào temp repo) | Chỉ Temp dir SQLite | **Có** |
| `tests/test_order_actions_and_proactive_delay.py` | Order Action HITL, Delay 30k Agent & Incident Clustering | Không | Chỉ Temp dir SQLite | **Có** |
| `tests/test_replay_and_rollback.py` | Read-Only PII-Redacted Replay & Config Rollback Registry | `DISABLE_EXTERNAL_LLM=true` | Read-only SQLite URI & Temp dir | **Có** |
| `tests/test_live_ops_faults.py` | Runtime Multi-Fault Injection & Live Ops Scan | Mocked `_probe_service_health` | Chỉ Temp dir (`RUNTIME_FAULTS_PATH`) | **Có** |
| `tests/test_service_and_flow_testing_suite.py` | Clean-Slate 6 Services & 7 Flows Verification Suite (Positive + Anti-Greenwashing) | Offline / `MultiServiceASGIHarness` | Chỉ Temp dir / SQLite WAL | **Có** |
| `tests/test_tree_testing_suite.py` | Granular Service Tree Leaves, Branches, Internal Flows & System Flow Runner | Offline / `MultiServiceASGIHarness` | Chỉ Temp dir / SQLite WAL | **Có** |
| `tests/test_agent_skills.py` | Unit, Governance | Không | Chỉ đọc `.agents/skills` & temp dir | **Có** |
| `tests/test_agent_harness_eval.py` | Unit, Eval Harness | Không (chỉ synthetic fixtures) | Chỉ đọc manifest/fixtures & temp dir | **Có** |

### 2.2 Các Test Có Điều kiện / Phụ thuộc Artifact / Có Tác dụng phụ (Loại khỏi CI Mặc định)

| File | Nhóm | Rủi ro / Side Effect / Blocker | Điều kiện chạy An toàn |
| --- | --- | --- | --- |
| `tests/test_robustness.py` | Robustness / Legacy ML | Nạp `ML-model/` (sklearn `1.6.1` pickle -> `InconsistentVersionWarning` trên `1.9.1`) và `artifacts/vector_store/policy_index.pkl` (gitignored). | Chạy local offline khi bật `DISABLE_EXTERNAL_LLM=true` và có sẵn `policy_index.pkl`. |
| `tests/test_mlip_evaluation.py` | Behavioral / Safety Eval | Nạp legacy ML + `evaluation/*`; phát cảnh báo sklearn version; kiểm tra heuristic fallback khi `DISABLE_EXTERNAL_LLM=true`. | Chạy local offline với `DISABLE_EXTERNAL_LLM=true`. |
| `tests/test_intent_llm.py` | Intent Benchmark (130+ cases) | Gọi `LLMIntentClassifier.predict()` — phát sinh gọi live LLM ngoài nếu có API keys trong env (rơi về regex heuristic nếu `DISABLE_EXTERNAL_LLM=true`). | Chỉ chạy để kiểm tra heuristic offline (`DISABLE_EXTERNAL_LLM=true`) hoặc live eval được cấp quyền. |
| `tests/benchmark_latency.py`, `tests/evaluate_safety_metrics.py`, `evaluation/end_to_end_evaluator.py` | System / Benchmark | Yêu cầu các service đang chạy hoặc local model/index artifacts. | Chỉ chạy đánh giá thủ công / staging. |
| `evaluation/run_release_gates.py` | Release Gate Runner | **Ghi đè file đang track** `reports/mlip_release_gates_results.json`. | Chỉ chạy khi review phát hành thủ công; tuyệt đối không chạy trong PR CI. |

---

## 3. Chiến lược Đánh giá AI/ML (Tách biệt khỏi Unit Tests)

> **Quy tắc:** Offline unit tests với mocks chỉ kiểm chứng **luồng điều khiển, contracts và an toàn fail-closed** — chúng **không** đo chất lượng mô hình thật. Riêng **Coding Agent Harness evaluation** nằm tại `evaluation/agent_harness/` và [docs/agent/AGENT_EVALUATION.md](../agent/AGENT_EVALUATION.md), tách khỏi product AI/ML release gates (`evaluation/run_release_gates.py`).

| Năng lực | Tài sản Evaluation hiện có (`Observed`) | Chỉ số Khuyến nghị (Targets: **`TBD`** theo `OD-006`) | Blockers hiện tại |
| --- | --- | --- | --- |
| **Intent Classification (LLM & ML)** | `evaluation/behavioral_tests.py` (MFT/INV/DIR), `evaluation/model_benchmarks.py`, `tests/test_intent_llm.py` (130 cases), `data/eval/real_vi_handwritten.csv`. | Macro-F1, Per-Intent Recall (đặc biệt `request_refund`, `payment_issue`, `human_agent`), Unaccented/Typo Slice Accuracy, OOS False-Accept Rate, P50/P95 Latency. | 1) Việc huấn luyện/mở rộng đầy đủ Module 1 ML (`OD-002`); 2) Live CKEY.VN eval cần chạy online được cấp quyền (`OD-003`). |
| **RAG Policy Retrieval** | `scripts/benchmark_retrieval.py`, `data/retrieval_eval.json` (tập truy vấn tiếng Việt có nhãn), `reports/module2_retrieval_benchmark.json`. | Recall@k (`k=1,3`), MRR@k, Expired/Superseded Trap Rejection Rate, P95 Retrieval Latency. | Chế độ dense/hybrid/reranked cần thêm `requirements-retrieval-experiments.txt` và tải model HuggingFace. |
| **Grounded Draft Generation** | `evaluation/oracle_evaluator.py` (hard constraints + rubric), `evaluation/guardrail_evaluator.py`, `contracts/safety.py` (`evaluate_response_faithfulness`, `evaluate_runtime_safety_envelope`). | Citation Precision/Recall (`[doc_id]`), Hallucination Block Rate, Unauthorized Financial Promise Rate (mục tiêu `0%`). | Chất lượng sinh câu trả lời live với `vantoanbk57/deepseek-v4.1-flash` chưa đo đầy đủ do ràng buộc offline. |

---

## 4. Kiểm chứng Quyền riêng tư & Bảo mật

### Kiểm tra Continual Learning CSV (`data/continual_learning_dataset.csv`)
- **Quét mẫu (`Observed`, không làm lộ nội dung):** tổng `83` dòng; `0` khớp SĐT, `0` khớp email, `12` khớp mã đơn (`ORD-...`, đơn demo).
- **Điểm ghi đã xác định:**
  - `services/conversation_service/src/main.py` (`/chat` và `/chat_stream`) gọi `scripts/export_continual_learning_dataset.py::append_single_interaction_to_csv()` ở mỗi lượt.
- **Rủi ro lộ qua Git:** `data/continual_learning_dataset.csv` hiện đang được track trong Git. Nếu người dùng nhập SĐT, email hoặc số định danh thật khi thử nghiệm dev/pilot, dữ liệu có thể bị commit nhầm.
- **Biện pháp phòng ngừa đã triển khai (có thể hoàn tác, không sửa các dòng cũ):**
  1. Thêm `redact_pii()` trong `scripts/export_continual_learning_dataset.py` để che email (`[REDACTED_EMAIL]`), SĐT Việt Nam/chuẩn (`[REDACTED_PHONE]`), và dãy số định danh 9–16 chữ số (`[REDACTED_NUMBER]`) trước khi ghi dòng mới, giữ nguyên mã `ORD-...`.
  2. Thêm biến `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=1|true|yes` để tests, CI và môi trường nghiêm ngặt về quyền riêng tư tắt hoàn toàn việc ghi CSV lúc runtime.
  3. Đã kiểm chứng tại `tests/test_contracts_and_integration.py::TestPrivacyContinualLearningCsvExport`.
- **Hành động chờ Chủ dự án (`OD-008`):** Quyết định xem có bỏ track `data/continual_learning_dataset.csv` khỏi Git và chuyển file xuất runtime sang đường dẫn được ignore hay không.

---

## 5. CI Baseline (`.github/workflows/ci-offline.yml`)

Một workflow GitHub Actions tối giản, tất định và thuần offline đã được tạo tại `.github/workflows/ci-offline.yml` gồm 3 jobs:
1. **`backend-offline-tests`**: Cài đặt dependencies nhẹ của các service (`gateway`, `document_service`, `rag_service`, `pytest`), chạy static guard (`zero verify=False` và `zero hours=12`), validate `.agents/skills/` qua `python scripts/validate_skills.py`, validate Agent Evaluation manifest và offline smoke runner (`python -m evaluation.agent_harness.run_eval validate-manifest` và `smoke-test --quiet`), đồng thời chạy 19 bộ pytest offline tất định với `DISABLE_EXTERNAL_LLM=true`, `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=true` và `CONVERSATIONS_DB_PATH=/tmp/ci_copilot_conversations.sqlite3`.
2. **`frontend-typecheck`**: Chạy `npm ci`, `npx tsc --noEmit` và `npm run test:unit` trong `frontend/`.
3. **`docs-link-check`**: Kiểm tra 0 liên kết nội bộ Markdown bị gãy trên toàn bộ `docs/**/*.md`.

---

## 6. Kiểm toán Tích hợp Chọn lọc từ `origin/testing` (`5be8500`)

Các thành phần sau từ `origin/testing` đã được merge (giữ nguyên lịch sử commit `5be8500` và ghi nhận tác giả), rà soát, gia cố và tích hợp vào `harness`:
- **Đã tích hợp & gia cố:**
  - `services/telemetry_service/src/metrics.py` (`detect_telemetry_drift`, `evaluate_shadow_comparison`) & `main.py` (`GET /audit/drift`, `POST /audit/shadow/evaluate`): Sửa lỗi khóa `stats.get("recent_logs")` -> `stats.get("recent_records")` khiến `/audit/drift` đọc dữ liệu rỗng, đồng thời đồng bộ ngưỡng low-confidence drift mặc định về `0.60`.
  - `tests/test_production_drift_and_shadow.py`: Gia cố `setUp`/`tearDown` patch `repo_instance` & `DB_PATH` vào `tempfile.TemporaryDirectory()`, và thêm HTTP test `/audit/drift` trên dữ liệu tạm.
  - `tests/test_data_and_pipeline_quality.py`: Bổ sung độ phủ `bm25` mặc định runtime song song với `tfidf` cho Top-3 recall và loại bỏ bẫy chính sách hết hạn/superseded.
  - `tests/test_e2e_customer_staff_sync.py` & `tests/test_load_concurrency.py`: Tích hợp kiểm thử SQLite WAL đồng thời và vòng đời xóa nháp vào `.github/workflows/ci-offline.yml`.
  - `evaluation/behavioral_tests.py` (`run_multi_turn_context`), `evaluation/oracle_evaluator.py` (`verify_dynamic_order_grounding`), `evaluation/run_release_gates.py`, và `tests/test_mlip_evaluation.py`: Bổ sung kiểm tra hành vi đa lượt và Tier-4 order grounding oracle.
  - `tests/test_contracts_and_integration.py`: Hợp nhất kiểm tra serialize Pydantic contract khứ hồi (`StaffProfile`, `CustomerProfile`, `AuditLogCreate`, `HumanActionUpdate`, `GatewayResponse`).
  - `frontend/src/lib/chat-helpers.ts` & `frontend/src/lib/__tests__/chat-helpers.test.mjs`: Tái cấu trúc `ChatView.tsx`, `CustomerPortalView.tsx` và `StaffCustomerManagerView.tsx` dùng chung helpers và cập nhật `chat-helpers.test.mjs` (`npm run test:unit`) biên dịch & kiểm thử trực tiếp module TypeScript thật.
- **Chủ đích loại bỏ / thay thế khi Merge:**
  - `.github/workflows/ci.yml`: Thay thế bằng `.github/workflows/ci-offline.yml` đã gia cố.
  - `tests/test_contracts_and_isolation.py`: Thay thế bằng `tests/test_contracts_and_integration.py`.

*Loại trừ có chủ đích khỏi CI:* Live LLM API tests (`test_intent_llm.py`), legacy-pickle/gitignored-index tests (`test_robustness.py`, `test_mlip_evaluation.py`) và `evaluation/run_release_gates.py`.
