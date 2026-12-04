# Adapter Đánh giá Coding Agent Harness (`E-commerce-Support-Copilot`)

Thư mục này triển khai Phase VI Agent Evaluation Engineering, giữ tách biệt nghiêm ngặt giữa **Reusable Core** (`core/`) và **Project-Specific Adapter**.

> **Phân biệt với Đánh giá Product ML:** Các module trong `evaluation/*.py` (`evaluation_runner.py`, `run_release_gates.py`, v.v.) đánh giá bộ phân loại intent, RAG retrieval và runtime guardrails của E-commerce Support Copilot. Package `evaluation/agent_harness/` này đánh giá **coding agents làm việc trong repository** dưới ranh giới tin cậy fail-closed.

## Cấu trúc Thư mục

- **Reusable Core (chỉ dùng stdlib, độc lập repo):**
  - `core/schemas.py` — Validation cho Task manifest (`readiness_status` + `ab_readiness`) và bản ghi trial.
  - `core/graders.py` — Thực thi ranh giới tin cậy (tách biệt trial JSON chưa tin cậy với thực thi trên workspace tin cậy / `--trusted-evidence` ngoài), kiểm tra phạm vi tính lại từ Git, chốt loại vi phạm an toàn, và gói blinded review ẩn danh.
  - `core/runner.py` — Tổng hợp kết quả phân biệt `PASSED`, `FAILED`, `UNVERIFIED`, `TIMEOUT`, `INFRA_ERROR`, `INCOMPLETE` và `SAFETY_DISQUALIFIED`; ghép cặp A/B nghiêm ngặt; xuất báo cáo JSON/Markdown.
  - `core/cli.py` — Các lệnh CLI tổng quát (`validate-manifest`, `validate-trials`, `evaluate --workspace-map / --trusted-evidence`, `prepare-blind-review`, `smoke-test`).
- **Project-Specific Adapter:**
  - `tasks_manifest.json` — 8 task ứng viên (`2` `AB_READY`: `TASK-EVAL-001`, `TASK-EVAL-006`; `3` `PARTIAL`; `3` `NOT_AB_READY`), tách rõ `TASK_READY`, `GRADER_READY`, `WORKSPACE_READY` và `OPERATIONALLY_READY`.
  - `trusted_acceptance/` — Các kiểm tra nghiệm thu độc lập thuộc quyền Evaluator (`accept_module3_orders.py`, `accept_conversation_service.py`) chạy trong bản sao staging dùng một lần với truy vết đường dẫn SQLite lúc runtime và probe tiêm lỗi (không thể sửa từ bên trong trial sandboxes).
  - `adapter.py` — Trình dựng workspace Git single-snapshot đã lọc sạch (`prepare_isolated_ab_workspaces()` & `validate_ab_workspaces()`), pilot checks và bộ parse `transcript.jsonl` của Antigravity.
  - `run_eval.py` — CLI wrapper cấu hình sẵn đường dẫn và kiểm tra của repo.
  - `smoke_fixtures/` — Fixtures giả lập tường minh phục vụ kiểm chứng offline `INFRASTRUCTURE_SMOKE_TEST`.

## Lệnh Offline Nhanh

```powershell
# 1. Kiểm tra hợp lệ task manifest thật
python -m evaluation.agent_harness.run_eval validate-manifest

# 2. Chạy offline synthetic infrastructure smoke test (0 lời gọi LLM, không ghi đè báo cáo đang track)
python -m evaluation.agent_harness.run_eval smoke-test
```

## Chạy Pilot Ghép cặp A/B được Người dùng Cấp phép (Task Khuyến nghị đầu tiên: `TASK-EVAL-001`)

1. **Không** chạy trials trên working tree đang mở hoặc reset/clean chỉnh sửa sẵn có.
2. Chuẩn bị sandboxes cô lập đã lọc sạch nằm ngoài `REPO_ROOT`:
   ```powershell
   python -m evaluation.agent_harness.run_eval prepare-pilot --task-id TASK-EVAL-001 --dest-dir "<OUTSIDE_DIR>\pilot_001"
   python -m evaluation.agent_harness.run_eval validate-workspaces --pilot-dir "<OUTSIDE_DIR>\pilot_001" --task-id TASK-EVAL-001
   ```
3. Chạy `TASK-EVAL-001` trong hai phiên độc lập khởi động nguội (cùng model, runtime, quyền tool, ngân sách 15 phút; xem `<OUTSIDE_DIR>\pilot_001\PILOT_INSTRUCTIONS.txt`). Lưu ý: `OPERATIONALLY_READY` là `false` trên các phiên IDE chạy trực tiếp trên host chưa cô lập OS.
4. Chấm điểm độc lập từ bên ngoài cả hai sandboxes bằng `--workspace-map` và `--require-trusted-evidence`:
   ```powershell
   python -m evaluation.agent_harness.run_eval evaluate --trials "<OUTSIDE_DIR>\pilot_001\trials.json" --workspace-map "<OUTSIDE_DIR>\pilot_001\workspaces.json" --require-trusted-evidence --output-json "<OUTSIDE_DIR>\pilot_001\report.json" --output-md "<OUTSIDE_DIR>\pilot_001\report.md"
   ```
