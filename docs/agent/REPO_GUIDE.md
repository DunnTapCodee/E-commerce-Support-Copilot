# E-commerce-Support-Copilot — Hướng dẫn Repository (`REPO_GUIDE` v0.2 — Baseline v1)

> **Trạng thái:** Project-Specific Adapter đang hiệu lực cho Agent Harness v0.2, đồng bộ với Project Knowledge System v1 và Verification Baseline v1. Luôn kiểm tra Git trực tiếp (`git status --short`, nhánh hiện tại, `HEAD`) cùng code/config hiện hành trước khi hành động. Tài liệu này định hướng điều hướng và nhận diện rủi ro; requirements, decisions và quy tắc kiểm chứng chuẩn nằm trong các tài liệu liên kết bên dưới.

## Ảnh chụp & Điều hướng Repository

- `services/gateway/` — Cổng vào HTTP (`:8000`), định tuyến, guardrails, RBAC.
- `services/conversation_service/` — Trạng thái hội thoại đa lượt và điều phối (`:8006`).
- `services/intent_service/` — Phân loại intent (`:8005`: LLM primary -> ML fallback -> từ chối fail-closed).
- `services/rag_service/` — Truy xuất chính sách (`:8002`, mảng JSON `/retrieve`) và soạn thảo có căn cứ (`/generate`).
- `services/document_service/` — Vòng đời chính sách (`:8004`) và đồng bộ RAG KB.
- `services/telemetry_service/` — Đơn hàng, audit logs, dữ liệu RBAC (`:8003`).
- `services/ui_service/` — UI Streamlit legacy (`:8501`, giữ lại trong Docker Compose theo `ADR-001`).
- `frontend/` — **UI chính thức được xác nhận** (`:5173`, React/Vite/TypeScript SPA theo `ADR-001`).
- `contracts/` — Shared Pydantic DTOs, safety envelope (`contracts/safety.py`), helper múi giờ Việt Nam (`ADR-003`), và client LLM failover có xác thực TLS (`ADR-004`).
- `tests/`, `evaluation/` — Các bộ test unit, contract, mocked integration, đồng thời/E2E SQLite WAL, chất lượng dữ liệu (`policies.json`/`mock_orders.json`), telemetry drift/shadow, Agent Harness eval và MLIP evaluation.
- `reports/`, `data/`, `artifacts/` — Kết quả runtime/eval và artifacts; không coi là file tạm tùy ý xóa.
- `docs/architecture/overview.md` — Tổng quan Kiến trúc v1 (ranh giới, lưu trữ, kiểm tra cấu hình LLM và sai lệch code/docs đã biết).
- `docs/product/requirements.md` — Baseline Yêu cầu v1 (mục tiêu, requirements, ràng buộc an toàn, tiêu chí nghiệm thu và quyết định mở `OD-001`..`OD-008`).
- `docs/specs/intent-classification.md` & `docs/specs/copilot-workflow.md` — Các đặc tả triển khai chi tiết.
- `docs/assumptions.md` — Sổ đăng ký Giả định chuẩn (`ASM-001`..`ASM-007`).
- `docs/decisions/` — Architecture Decision Records (`ADR-001` UI, `ADR-002` Intent LLM/ML fallback, `ADR-003` Giờ Việt Nam, `ADR-004` Xác thực TLS).
- `docs/development/verification.md` — **Ma trận Kiểm chứng chuẩn, phân loại side-effect của test, lệnh offline/CI an toàn và blockers đánh giá AI/ML.**
- `docs/testing/` — **Đặc tả Kiểm thử Kiến trúc Service & Luồng Liên lạc (`00-service-and-flow-testing-overview.md` + `README.md`, 15 hạng mục theo 6 Services, 7 Tuyến liên lạc & Live Ops, đối chiếu CMU MLIP Ch. 14–19, 24, 27–28).**
- `docs/evaluation/` — **Lý thuyết Evaluation, Thang đo 3 Tầng & Master Checklist (20 hạng mục đo lường theo Ch. 5, 9, 14–15, 18–19, 29 + schema benchmark).**
- `docs/agent/CONTEXT_AND_MEMORY.md` & `docs/agent/templates/` (`EXECUTION_PLAN.md`, `SESSION_HANDOFF.md`) — Giao thức Reusable Core và templates cho nạp ngữ cảnh tăng dần, bộ nhớ task và khôi phục đa phiên.
- `.agents/skills/`, `scripts/validate_skills.py`, `docs/agent/SKILLS_AND_AUTOMATION.md` — Repository-scoped Agent Skills (`repo-onboarding`, `task-resume`, `change-impact-analysis`), validator bằng stdlib, activation evals và đánh giá hooks/subagents.
- `docs/agent/AGENT_EVALUATION.md`, `evaluation/agent_harness/` — Giao thức đánh giá Coding Agent Harness, task manifest, deterministic graders và offline smoke runner (tách biệt với product AI/ML evaluations trong `evaluation/*.py`).

## Đường dẫn Nhạy cảm — Đánh giá Consumer & Side Effects Trước

| Vùng | Vì sao nhạy cảm |
| --- | --- |
| `contracts/schemas.py`, `contracts/safety.py` | Shared DTOs và quy tắc safety/faithfulness/canonical-scope thống nhất (`OD-004`, `OD-005`, `OD-007` giữa Gateway, Conversation Service và Frontend). *Ghi chú lịch sử:* độ lệch `+12 hours` cũ trong `get_system_now()` đã được gỡ bỏ theo `ADR-003` (`Asia/Ho_Chi_Minh`, `+07:00`). |
| `services/gateway/src/guardrails.py` | Các bất biến tài chính, thời hạn và faithfulness (`SC-001`..`SC-006`); sửa đổi làm thay đổi hành vi an toàn. |
| `services/document_service/src/policy_manager.py` | Thay đổi file JSON chính sách/audit và kích hoạt đồng bộ RAG KB. |
| `services/conversation_service/src/main.py` | Điều phối SQLite có trạng thái và ghi CSV continual-learning ở nền (`scripts/export_continual_learning_dataset.py`, đã che PII + tắt được qua `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT`). |
| `services/gateway/src/clients.py` | HTTP client wrapper liên service. *Ghi chú lịch sử:* lỗi parse mảng JSON `/retrieve` đã được sửa và phủ test tại `tests/test_gateway_rag_fallback.py`. |

### Tình trạng Bảo mật & Cảnh báo Credential Lịch sử (không bao giờ chép lại secrets)

- **Đã xử lý trong code hiện tại (`Observed`, `ADR-004`):** `DEFAULT_KEYS` đã bị xóa khỏi `contracts/llm_failover.py`, và toàn bộ chỗ tắt TLS `verify=False` đã được thay bằng `verify=True` (kèm tùy chọn `LLM_CA_BUNDLE` / `REQUESTS_CA_BUNDLE` / `SSL_CERT_FILE`) trên `contracts/llm_failover.py`, `services/intent_service/src/llm_classifier.py` và `services/rag_service/src/generator.py`.
- **Cảnh báo lộ lịch sử (vẫn còn hiệu lực):** Mọi credential thật từng xuất hiện trong lịch sử Git vẫn phải coi là có nguy cơ lộ cho tới khi chủ sở hữu thu hồi/xoay vòng và rà soát lịch sử Git. Không bao giờ chép secrets vào chat, issues, tests, handoffs hoặc artifacts, và không bao giờ dùng `verify=False` làm giải pháp tạm.

## Định tuyến Kiểm chứng (Single Source of Truth)

**Không duy trì danh sách test riêng tại đây.** Hãy tra [docs/development/verification.md](../development/verification.md) làm nguồn chuẩn cho:
- Các lệnh test offline & CI an toàn tất định (với `DISABLE_EXTERNAL_LLM=true` và cô lập temp DB).
- Các test loại trừ khỏi CI mặc định do phụ thuộc artifact hoặc tác dụng phụ (`test_robustness.py` / `test_mlip_evaluation.py` phụ thuộc legacy pickle `1.6.1` hoặc local vector index; `test_intent_llm.py` gọi `LLMIntentClassifier.predict()` trừ khi bật `DISABLE_EXTERNAL_LLM=true`; `evaluation/run_release_gates.py` ghi đè `reports/mlip_release_gates_results.json`).
- Kiểm tra TypeScript Frontend (`tsc --noEmit`), kiểm tra link tài liệu và blockers đánh giá AI/ML.

Luôn kiểm tra side effects và cô lập trước khi chạy bất kỳ lệnh nào; không mặc định chạy toàn bộ `pytest` hay khởi chạy live service là vô hại.

## Ngữ cảnh Baseline Lịch sử (`0e471a1` — Chỉ tham chiếu Lịch sử)

> **Ghi chú lịch sử:** Một khảo sát read-only trước đó tại `0e471a1` (`refine`, 2026-11-21) từng ghi nhận các sửa đổi sẵn có trên working tree. Công việc sau đó tiến triển qua nhánh `harness` (`d3b2e8b`) và các nhánh hiện tại. **Không dựa vào snapshot cũ:** luôn chạy `git status --short`, `git rev-parse --abbrev-ref HEAD` và `git rev-parse --short HEAD` ở mỗi session và bảo toàn mọi chỉnh sửa hiện có trên working tree trừ khi được phép rõ ràng.

## Tình trạng Tài liệu

- `README.md` đã được cập nhật cho UI React/Vite chính (`frontend/`, `:5173`) bên cạnh Streamlit legacy (`:8501`) và số lượng `policies.json` hiện tại (`52` tổng / `49` active), đồng thời tham chiếu mốc `47` active policies dùng khi dựng retrieval benchmark baseline.
- `services/intent_service/README_MODULE1.md` giả định artifacts huấn luyện nằm tại `artifacts/models/intent/`; nếu thiếu có thể fallback về legacy sklearn `1.6.1` pickle trong `ML-model/`.
- Các file `reports/*.md` cũ có thể đã lỗi thời về số lượng service, UI và mặc định cấu hình.

Luôn dùng code/config hiện tại để kiểm chứng hành vi runtime và dùng `docs/product/requirements.md` / `docs/specs/*` cho hành vi mong muốn.

## Quyết định đã Chốt & Quyết định Mở Còn lại

### Quyết định đã Chốt (đã triển khai/ghi nhận trong Baseline v1)
1. **Primary UI (`ADR-001`):** React/Vite (`frontend/`) là UI chính thức; Streamlit (`services/ui_service/`) giữ lại làm legacy/tham chiếu mà chưa xóa hay đổi Compose UI deployment.
2. **Intent Classification (`ADR-002`):** `LLM primary -> ML fallback (chỉ khi đã nạp artifacts hợp lệ) -> fail-closed human escalation` dùng CKEY.VN (`https://api.xah.io/v1`, `vantoanbk57/deepseek-v4.1-flash`), không fallback ngầm sang Gemini. Taxonomy chuẩn chốt đủ **16** `TARGET_INTENTS` + `out_of_scope` (`OD-004`).
3. **Xử lý Thời gian (`ADR-003`):** Gỡ bỏ độ lệch `+12 hours`; dùng giờ Việt Nam thực (`Asia/Ho_Chi_Minh`, `+07:00`) cho bản ghi mới mà không batch-migrate lịch sử.
4. **Bảo mật TLS (`ADR-004`):** Bật `verify=True` mặc định kèm tùy chọn CA bundle (`LLM_CA_BUNDLE`, `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE`).

### Quyết định Mở (không tự đoán — xem `docs/product/requirements.md` §7)
1. Quy trình tích hợp nhánh: `main` (ổn định), `refine` (tích hợp), `feature/*`, `fix/*`, `docs/*` đã đề xuất — xác nhận quy tắc CI/merge trước khi thao tác.
2. Thời điểm/phương án containerize `frontend/` trong `docker-compose.yml` (`OD-001`) và triển khai Module 1 artifacts hoàn chỉnh vào `artifacts/models/intent/` (`OD-002`).
3. Kiểm chứng TLS handshake online cho `https://api.xah.io/v1` (`OD-003`, `ASM-001`).
4. Các SLA định lượng (`OD-006`) và chính sách lịch sử timestamp / track CSV trên Git (`OD-008`). (`OD-004` 16-intent taxonomy, `OD-005` unified `0.60` guardrail/faithfulness parity, và `OD-007` dọn contract/CircuitBreaker đã giải quyết trong code/docs.)

## Kiểm tra Tham chiếu cho Tác vụ Liên Repo

Kiểm tra lại `docker-compose.yml`, `run_dev.py`, `frontend/package.json`, `docs/development/verification.md`, các model liên quan trong `contracts/schemas.py` và trạng thái Git hiện tại trước khi thực hiện thay đổi liên ranh giới.
