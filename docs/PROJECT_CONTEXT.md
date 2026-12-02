# E-commerce Support Copilot — Project Context

> Tài liệu tổng hợp bối cảnh dự án để onboarding và tiếp tục công việc trong repository. Được biên soạn từ tài liệu trong repo tại thời điểm 2026-11-25 (Asia/Bangkok). Đây là bản đồ tham khảo có liên kết nguồn, không thay thế yêu cầu hoặc ADR đang được duy trì. Luôn đối chiếu Git và mã nguồn hiện tại trước khi sửa.

## 1. Mục tiêu sản phẩm

E-commerce Support Copilot là trợ lý CSKH thương mại điện tử song ngữ Việt–Anh. Hệ thống phân loại yêu cầu, tìm chính sách phù hợp, tạo bản nháp có dẫn chứng, và giúp nhân viên xem, sửa, duyệt. Hệ thống cần bảo vệ dữ liệu khách hàng, tránh hứa quyền lợi hoặc thực hiện giao dịch ngoài thẩm quyền, và chuyển nhân viên khi thiếu căn cứ.

UI tạo bản nháp cho người duyệt. Approve/Edit ghi audit; không tự gửi tin nhắn cho khách và không tự thực hiện giao dịch tài chính. Đơn hàng và chính sách trong repo là dữ liệu demo. Nguồn: [Yêu cầu sản phẩm](product/requirements.md), [Quy trình copilot](specs/copilot-workflow.md).

## 2. Kiến trúc tổng quan

```mermaid
flowchart LR
  UI[React/Vite — UI chính] --> GW[API Gateway]
  LEG[Streamlit — UI cũ] --> GW
  GW --> CS[Conversation Service]
  GW --> DOC[Document Service]
  GW --> TEL[Telemetry Service]
  CS --> INT[Intent Service]
  CS --> RAG[RAG Service]
  CS --> TEL
  DOC --> RAG
  DOC --> KB[(Kho chính sách JSON)]
  RAG --> KB
  TEL --> TDB[(SQLite telemetry)]
  CS --> CDB[(SQLite hội thoại)]
  INT -. LLM .-> EXT[Nhà cung cấp LLM]
  CS -. tạo bản nháp .-> EXT
```

| Thành phần | Trách nhiệm | Vị trí / cổng |
|---|---|---|
| React/Vite | UI chính: customer portal, staff workspace, SSE, quản lý chính sách và đánh giá | `frontend/`, dev `:5173` |
| Streamlit | Workbench cũ, giữ để tham khảo và tương thích | `services/ui_service/`, `:8501` |
| API Gateway | Điểm vào HTTP, proxy chat/policy/RBAC/telemetry, guardrails | `services/gateway/`, `:8000` |
| Conversation | Điều phối hội thoại, tiền xử lý, ngữ cảnh đơn hàng, tạo nháp, SSE và lưu phiên | `services/conversation_service/`, container `:8006` |
| Intent | Phân loại intent song ngữ và fallback | `services/intent_service/`, `:8005` |
| RAG | Index, truy xuất policy, sinh nháp trong một số luồng fallback | `services/rag_service/`, `:8002` |
| Document | CRUD/vòng đời policy, audit, rollback và đồng bộ RAG | `services/document_service/`, `:8004` |
| Telemetry | Đơn hàng, hồ sơ, audit và metrics | `services/telemetry_service/`, `:8003` |
| Contracts | DTO Pydantic, timezone, safety và client LLM dùng chung | `contracts/` |

Luồng chính là UI → Gateway → Conversation → Intent/RAG/Telemetry. Gateway có một số đường fallback riêng. Document Service quản lý policy và báo RAG cập nhật index. Xem [Architecture Overview](architecture/overview.md) và `contracts/schemas.py` để biết chi tiết route/schema.

## 3. Quyết định kiến trúc đã chốt

- **UI — ADR-001:** React/Vite (`frontend/`) là UI chính. Giữ Streamlit làm legacy; không xóa hoặc đổi cấu trúc Docker Compose chỉ dựa trên quyết định này.
- **Intent — ADR-002:** LLM là chính; chỉ dùng ML fallback khi LLM lỗi/không sẵn sàng và artifact ML hợp lệ đã nạp. Nếu cả hai không khả dụng, fail closed và chuyển nhân viên. Không tự đổi sang Gemini/provider khác. Ghi đúng backend/model đã dùng. Artifact Module 1 cần được train/deploy riêng.
- **Thời gian — ADR-003:** Dùng `Asia/Ho_Chi_Minh` (UTC+07:00), ghi timestamp ISO 8601 có timezone. Không cộng giả 12 giờ. Giữ nguyên dữ liệu lịch sử; xử lý tương thích khi đọc/sắp xếp/hiển thị.
- **TLS — ADR-004:** Xác minh chứng chỉ TLS bật mặc định. Có thể cấu hình CA bundle qua `LLM_CA_BUNDLE`, `REQUESTS_CA_BUNDLE` hoặc `SSL_CERT_FILE`. Không tắt xác minh TLS để chữa lỗi kết nối.
- **RAG:** BM25 là mặc định theo README/architecture. Có thể cấu hình `tfidf`, `dense`, `hybrid`, `reranked`. Điểm số giữa các phương pháp không cùng thang đo. Dense/reranked cần thư viện và tải model; lỗi khởi tạo phải hiện rõ, không âm thầm đổi phương pháp.
- **Human review:** Sinh bản nháp không đồng nghĩa nhân viên đã duyệt. Thao tác đơn hàng cần kiểm tra quyền, trạng thái, audit và cập nhật nhất quán.

Nguồn: [ADR-001](decisions/ADR-001-primary-ui-react-legacy-streamlit.md), [ADR-002](decisions/ADR-002-intent-llm-primary-ml-fallback.md), [ADR-003](decisions/ADR-003-vietnam-time-no-12h-offset.md), [ADR-004](decisions/ADR-004-tls-verification-default-enabled.md).

## 4. Dữ liệu và trạng thái

- Chính sách nằm trong `data/knowledge_base/`; Document Service quản lý vòng đời và audit. Chỉ chính sách còn hiệu lực mới được dùng để trả lời. Dựa vào metadata thời hạn/loại policy, không đoán từ tên hoặc mã tài liệu.
- Đơn demo nằm trong `data/mock_orders.json`. Telemetry Service lưu SQLite và dùng cache. Các kế hoạch gần đây hướng tới một nguồn sự thật duy nhất cho trạng thái đơn sau khi cập nhật.
- Conversation state và telemetry dùng các SQLite riêng. Database local có thể chứa nội dung truy vấn khách hàng; không đưa dữ liệu nhạy cảm vào báo cáo, log hoặc commit.
- `data/continual_learning_dataset.csv` có đường ghi runtime. Tài liệu verification ghi nhận có redaction PII và cờ `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT`. Kế hoạch trước có nêu quyết định owner về việc untrack/chuyển file còn mở; hãy kiểm tra trạng thái thực tế trước khi sửa.
- `artifacts/vector_store/policy_index.pkl` có thể là artifact local/sinh ra, không mặc định là nguồn dữ liệu chuẩn.

## 5. NLU, policy và an toàn

Đặc tả intent nằm ở [Intent Classification Spec](specs/intent-classification.md). Kết quả LLM hợp lệ, kể cả `out_of_scope`, không được bị ML/heuristic ghi đè. Nếu không có LLM lẫn ML hợp lệ, kết quả `unknown_query`/`unavailable_fallback` phải dẫn đến chuyển nhân viên. Gateway và Conversation đều có guardrails, nên khi sửa cần rà cả hai tầng.

RAG trả citations; bản nháp cần dựa trên citations và không tự hứa hoàn tiền, voucher hoặc ngoại lệ ngoài chính sách. Guardrails xử lý yêu cầu ngoài phạm vi, thiếu nguồn dẫn, policy hết hạn và hành động nhạy cảm.

Tra cứu đơn phải giới hạn theo khách hàng của phiên hiện tại. Không suy ra quyền sở hữu từ mã ID, tên sản phẩm hay dữ liệu của khách khác. Luồng nhân viên tra cứu có chủ đích cần được phân quyền riêng. Action thay đổi đơn phải kiểm tra trạng thái và quyền sở hữu, cần duyệt/audit, và cập nhật dữ liệu nhất quán.

## 6. Quy trình làm việc và xác minh

- Đọc `AGENTS.md`, kiểm tra Git status/branch/HEAD và giữ nguyên mọi chỉnh sửa tracked/untracked hiện có.
- Dùng [REPO_GUIDE](agent/REPO_GUIDE.md) để tìm entrypoint và vùng dễ vỡ. Dùng [TASK_PROTOCOL](agent/TASK_PROTOCOL.md) cho việc nhiều bước; [RISK_AND_APPROVAL](agent/RISK_AND_APPROVAL.md) cho thay đổi rủi ro; [CONTEXT_AND_MEMORY](agent/CONTEXT_AND_MEMORY.md) khi handoff/resume. Skills liên quan ở `.agents/skills/`.
- Sửa quy tắc tổng quát, không thêm nhánh chỉ để khớp một câu test. Xem paraphrase, trường hợp biên và negative case. Không bịa KPI hoặc báo thành công khi dữ liệu thiếu/lệnh lỗi.
- Đọc [Verification Guide](development/verification.md) trước khi chạy test/evaluation. Một số lệnh phụ thuộc artifact, service, mạng hoặc có side effect; không mặc định chạy toàn bộ suite/build/start/release gate.
- CI offline được mô tả ở `.github/workflows/ci-offline.yml`; hãy đối chiếu file hiện tại trước khi dựa vào.
- Báo cáo phân biệt implementation, local verification, integration verification, acceptance và deployment.

## 7. Kế hoạch công việc gần đây

Execution plan là ghi chép theo từng task, không phải tất cả đều còn mở. Trạng thái phải đối chiếu Git và nội dung file trước khi tiếp tục.

### Lộ trình 6 phần ngày 24/11

- **Task 1 — Guardrails/ADR-002:** [plan](tasks/TASK-20261124-guardrail-integrity-and-intent-adr002-alignment-plan.md). File ghi COMPLETED / IMPLEMENTED / LOCALLY_VERIFIED / APPROVED. Phạm vi: bypass guardrail ở khách nhiều đơn, intent fallback và policy hết hạn.
- **Task 2 — Hợp nhất NLU:** [plan](tasks/TASK-20261124-nlu-pipeline-consolidation-and-anti-hardcoding-plan.md). File ghi COMPLETED / IMPLEMENTED / LOCALLY_VERIFIED / APPROVED. Phạm vi: giảm regex chồng chéo, lượt gọi LLM dư và mã/provider chết.
- **Task 2b — Tách fallback NLU offline:** [plan](tasks/TASK-20261125-decouple-nlu-offline-fallbacks-plan.md). File ghi COMPLETED / IMPLEMENTED / LOCALLY_VERIFIED / APPROVED.
- **Task 3 — Hợp nhất chat/memory/order SSoT:** [plan](tasks/TASK-20261124-unify-chat-execution-memory-and-order-ssot-plan.md). File ghi COMPLETED / IMPLEMENTED / LOCALLY_VERIFIED / APPROVED.
- **Task 3b — Tách hardcode order/document/telemetry:** [plan](tasks/TASK-20261125-decouple-order-doc-telemetry-hardcoding-plan.md). File ghi COMPLETED / IMPLEMENTED / LOCALLY_VERIFIED / APPROVED.
- **Task 4 — Mô-đun hóa Chat UI:** [plan](tasks/TASK-20261124-frontend-chat-modularization-and-state-cleanup-plan.md). Xem trạng thái trong file trước khi bắt đầu.
- **Task 5 — Evaluation/release gates:** [plan](tasks/TASK-20261124-overhaul-evaluation-suite-and-release-gates-plan.md). File đang ghi NOT_STARTED / PLANNED / NOT_VERIFIED / PENDING_APPROVAL.
- **Task 6 — UI/E2E/CI:** [plan](tasks/TASK-20261124-automated-testing-e2e-and-ci-hardening-plan.md). Xác minh trạng thái hiện tại trong file.

### Các kế hoạch khác

Có thêm kế hoạch về IDOR/order isolation, guardrails chống thao túng, tách luồng LLM/fallback, lỗi polling/race của draft, evaluation dashboard, duyệt nhanh action đơn, incident clustering/delay agent, xử lý nhiều đơn, replay/rollback và cô lập policy audit test. Danh sách đầy đủ: `rg --files docs/tasks`. Một số kế hoạch có thể đã hoàn thành; mục tiêu ghi trong plan không phải bằng chứng triển khai.

## 8. Việc cần xác minh khi tiếp tục

1. Kiểm tra Git trước khi sửa vì plan có thể cũ so với code.
2. Xác định trạng thái và phê duyệt hiện tại của Task 4/5/6; Task 5 đang ghi pending approval trong bản tham khảo này.
3. Kiểm tra artifact intent, cấu hình `.env` và dependencies khi đánh giá khả năng chạy online/offline; không in secret.
4. Với thay đổi order/policy/intent/guardrails, rà caller-consumer và contract trên UI, Gateway, Conversation cùng service sở hữu dữ liệu.
5. Trước evaluation/release gate, kiểm tra output path và side effect trong verification guide. Metric phải phản ánh kết quả thật.
6. Thận trọng với continual-learning CSV, local DB và artifact; chúng có thể chứa dữ liệu hoặc chỉnh sửa người dùng.

## 9. Nguồn tham khảo

- [README](../README.md)
- [Yêu cầu sản phẩm](product/requirements.md)
- [Kiến trúc](architecture/overview.md)
- [Quy trình copilot](specs/copilot-workflow.md)
- [Đặc tả intent](specs/intent-classification.md)
- [Giả định](assumptions.md)
- Các ADR: `docs/decisions/ADR-*.md`
- Hướng dẫn agent: `AGENTS.md`, `docs/agent/`
- [Hướng dẫn xác minh](development/verification.md)
- Kế hoạch và handoff: `docs/tasks/`
- Hướng dẫn Module 1: `services/intent_service/README_MODULE1.md`

---

**Cập nhật tài liệu:** Sửa nguồn maintained trước khi cập nhật bản tổng hợp này. Không ghi secrets, API key, PII khách hàng hoặc log thô vào tài liệu.

