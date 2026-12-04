# E-commerce Support Copilot — Baseline Yêu cầu Sản phẩm v1

> **Mục đích:** Tập hợp yêu cầu sản phẩm và hệ thống nền tảng cho `E-commerce-Support-Copilot`, liên kết với [Architecture Overview v1](../architecture/overview.md), [Intent Classification Spec](../specs/intent-classification.md), [Copilot Workflow Spec](../specs/copilot-workflow.md), [Assumptions Register](../assumptions.md), [ADRs](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md) và [REPO_GUIDE.md](../agent/REPO_GUIDE.md).
>
> **Phân loại Trạng thái (áp dụng nghiêm ngặt):**
> - **`Confirmed`** — Đã được chủ dự án/người dùng xác nhận tường minh.
> - **`Observed`** — Hiện đang triển khai trong code, contracts, tests hoặc evaluation artifacts (**không** tự động coi là requirement sản phẩm đã duyệt).
> - **`Proposed`** — Requirement đề xuất suy ra từ năng lực/kiến trúc hiện tại; chờ chủ dự án xác nhận.
> - **`Open Decision`** — Câu hỏi sản phẩm hoặc kiến trúc chưa chốt, cần định hướng từ chủ dự án.
>
> **Quy tắc Target:** Các chỉ tiêu định lượng (latency, accuracy, availability, cost) chưa có SLA được chủ dự án xác nhận đều ghi là **`TBD`**. Mọi ngưỡng số trích từ code/script đánh giá đều gắn nhãn `Observed` (mặc định triển khai/eval), không phải SLA sản phẩm `Confirmed`.

---

## 1. Mục tiêu Sản phẩm & Phạm vi (`PG-*`)

| ID | Nội dung | Trạng thái | Nguồn / Bằng chứng |
| --- | --- | --- | --- |
| `PG-001` | Cung cấp Copilot hỗ trợ CSKH E-commerce bằng AI, hỗ trợ hỏi đáp song ngữ (Việt/Anh), soạn thảo phản hồi dựa trên chính sách, tra cứu đơn hàng và duyệt Human-in-the-Loop. | `Proposed` (khớp `Observed`) | `README.md`, `services/conversation_service/src/main.py`, `services/gateway/src/main.py` |
| `PG-002` | Thiết lập **React/Vite (`frontend/`)** là UI chính thức để phát triển tiếp, đồng thời giữ **Streamlit (`services/ui_service/`)** làm UI legacy để tham chiếu và hỗ trợ luồng Compose hiện tại mà không xóa hay tái cấu trúc Docker Compose UI trong baseline này. | `Confirmed` | Quyết định chủ dự án; `docs/architecture/overview.md` §1, §2 |
| `PG-003` | Ưu tiên hỗ trợ khách hàng an toàn, fail-closed: khi yêu cầu không thể xử lý tin cậy (nghiệp vụ tài chính, ngoài phạm vi, AI backend lỗi, chính sách hết hạn, hoặc prompt injection), chuyển an toàn cho nhân viên thay vì tự sinh câu trả lời vô căn cứ. | `Confirmed` | Quyết định chủ dự án; `services/gateway/src/guardrails.py`, `services/conversation_service/src/policies/response_dispatcher.py` |
| `PG-004` | **Ngoài phạm vi (Non-Goal):** Copilot không được tự ý gửi phản hồi cuối chưa qua duyệt tới khách hàng hoặc tự động thực thi hoàn tiền/bồi thường tài chính; thao tác duyệt của nhân viên (`APPROVE`/`EDIT`/`REJECT`/`ESCALATE`) chỉ ghi nhận quyết định audit. | `Observed` / `Proposed` | `README.md`, `services/telemetry_service/src/repository.py` |

---

## 2. Yêu cầu Nghiệp vụ (`BR-*`)

| ID | Yêu cầu Nghiệp vụ | Trạng thái | Nguồn / Bằng chứng |
| --- | --- | --- | --- |
| `BR-001` | **Kiểm soát Human-in-the-Loop:** AI sinh câu trả lời gợi ý và hướng dẫn (`agent_guidance`) để nhân viên CSKH rà soát thay vì hành động như agent tự trị không kiểm soát. | `Proposed` (`Observed`) | `README.md`, `services/conversation_service/src/main.py`, `services/telemetry_service/src/repository.py` |
| `BR-002` | **Chuyển nhân viên An toàn khi Xử lý Không tin cậy:** Mọi yêu cầu không thể phân loại hoặc đối chiếu chính sách tin cậy (ngoài phạm vi, confidence thấp, thiếu/hết hạn chính sách, hoặc backend sập) phải fallback an toàn về nhân viên. | `Confirmed` | Quyết định chủ dự án; `docs/architecture/overview.md` §1.2, §7 |
| `BR-003` | **Phòng ngừa Rủi ro Tài chính:** Yêu cầu hoàn tiền và lỗi thanh toán không được LLM tự xử lý; nhân viên phải kiểm tra hồ sơ đơn/thanh toán thủ công (`DIRECT_REFUND_FORM`), và thao tác hủy đơn phải tuân thủ điều kiện trạng thái đơn. | `Proposed` (`Observed`) | `services/gateway/src/guardrails.py`, `services/conversation_service/src/policies/response_dispatcher.py`, `services/telemetry_service/src/repository.py` |
| `BR-004` | **Hiệu lực & Căn cứ Chính sách:** Hướng dẫn cho khách có trích dẫn chính sách cửa hàng chỉ được dùng các chính sách đang bật, còn hiệu lực và chưa bị thay thế (`superseded`), đối chiếu theo lịch Việt Nam. | `Proposed` (`Observed`) | `services/gateway/src/guardrails.py`, `services/document_service/src/policy_manager.py` |
| `BR-005` | **Truy vết Chính xác & Quy ước Giờ Việt Nam:** Mọi timestamp nghiệp vụ mới (sessions, turns, telemetry logs, policy audit trails, order cancellations) phải dùng giờ Việt Nam thực (`Asia/Ho_Chi_Minh`, `UTC+07:00`) bỏ độ lệch nhân tạo `+12 hours`, đồng thời giữ nguyên dữ liệu lịch sử cũ. | `Confirmed` | Quyết định chủ dự án; `contracts/schemas.py`, `docs/architecture/overview.md` §5.2 |
| `BR-006` | **Tách biệt Cổng Khách hàng & Bàn làm việc Nhân viên theo Vai trò:** Khách hàng tương tác qua Customer Portal (`/customer`), còn nhân viên CSKH quản lý khách phụ trách, live/copilot chat, chính sách, thông báo audit và telemetry qua Staff Workspace (`/staff`). | `Proposed` (`Observed`) | `frontend/src/App.tsx`, `services/gateway/src/routers/rbac_router.py` |

---

## 3. Yêu cầu Chức năng (`FR-*`)

### 3.1 Giao diện Người dùng (`FR-UI-*`)

| ID | Yêu cầu | Trạng thái | Nguồn / Bằng chứng |
| --- | --- | --- | --- |
| `FR-UI-001` | **UI React/Vite chính:** Cung cấp màn chọn vai trò (`/`), Customer Portal (`/customer`), và Staff Workspace (`/staff`) với các tab Copilot Chat, Customer Management, Policy Management, Audit Notifications, Telemetry Dashboard và Evaluation Dashboard, giao tiếp với API Gateway qua `/api/v1/copilot/*`. | `Confirmed` (`frontend/` primary); tính năng `Observed` | Quyết định chủ dự án; `frontend/src/App.tsx`, `frontend/src/lib/api-client.ts` |
| `FR-UI-002` | **Giữ UI Streamlit Legacy:** Duy trì `services/ui_service/` hoạt động cho các luồng Docker Compose và `run_dev.py` hiện tại (Chat, Policy Management, Audit Notifications, Telemetry) mà không xóa hay ép di chuyển container trong giai đoạn này. | `Confirmed` | Quyết định chủ dự án; `services/ui_service/src/app.py`, `docker-compose.yml` |
| `FR-UI-003` | **UX Streaming & Câu đệm Tức thời:** Hỗ trợ gửi câu đệm cho khách ngay lập tức (`/api/v1/copilot/fast_ack`) và stream token qua SSE (`/api/v1/copilot/query_stream`) kèm fallback mượt sang `/api/v1/copilot/query`. | `Proposed` (`Observed`) | `services/gateway/src/main.py`, `services/conversation_service/src/main.py` |
| `FR-UI-004` | **Hiển thị Đúng Model & Thành phần Thực thi trên UI:** Hiển thị nhãn thành phần/model lấy từ telemetry backend (`components_used`) mà không hardcode tên model cũ (VD: đã bỏ `openai-gpt-oss-20b`). | `Confirmed` (`Observed` trong `ChatView.tsx` & `conversation_service`) | `frontend/src/features/chat/ChatView.tsx`, `services/conversation_service/src/main.py` |

### 3.2 Phân loại Intent (`FR-INT-*`)

| ID | Yêu cầu | Trạng thái | Nguồn / Bằng chứng |
| --- | --- | --- | --- |
| `FR-INT-001` | **Bộ phân loại LLM chính qua CKEY.VN:** Phân loại câu hỏi khách hàng bằng LLM qua CKEY.VN (`LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=https://api.xah.io/v1`, `OPENAI_MODEL=vantoanbk57/deepseek-v4.1-flash`, `INTENT_BACKEND=llm`). | `Confirmed` | Quyết định chủ dự án; `.env.example`, `services/intent_service/src/llm_classifier.py`, `predictor.py` |
| `FR-INT-002` | **Thứ tự LLM-Primary -> ML-Fallback -> Từ chối An toàn:** Khi LLM chính thành công (kể cả `out_of_scope`), trả kết quả đó không để ML ghi đè. Khi LLM không khả dụng (thiếu key, lỗi mạng/HTTP, lỗi parse), fallback sang local ML (`_predict_ml`) **chỉ khi** đã nạp ML artifacts (`has_ml_artifacts`). Nếu cả hai đều lỗi, trả `unknown_query` (`confidence=0.0`, `is_in_scope=False`, `model_name="unavailable_fallback"`) để guardrails chuyển nhân viên. | `Confirmed` | Quyết định chủ dự án; `services/intent_service/src/predictor.py`, `tests/test_architecture_decisions_alignment.py` |
| `FR-INT-003` | **Không Tự ý Đổi Provider:** Không âm thầm fallback sang Gemini hay nhà cung cấp khác khi `LLM_PROVIDER=openai_compatible` và CKEY.VN lỗi. | `Confirmed` | Quyết định chủ dự án; `services/intent_service/src/llm_classifier.py`, `services/rag_service/src/generator.py`, `copilot_draft_engine.py` |
| `FR-INT-004` | **Khả năng Quan sát Intent Backend:** Ghi nhận đúng backend/model thực tế vào `IntentPredictionResponse.model_name` (VD: `vantoanbk57/deepseek-v4.1-flash`, `legacy_baseline`, `semantic_rule_fallback`, `unavailable_fallback`) và trả `model_loaded`, `ml_artifacts_loaded`, `intent_backend` qua `GET /health`. | `Confirmed` (`Observed`) | `services/intent_service/src/main.py`, `predictor.py` |
| `FR-INT-005` | **Hỗ trợ Song ngữ & Tiếng Việt Không dấu:** Hỗ trợ tiếng Việt (gồm chuẩn hóa không dấu/lỗi gõ qua `normalizer.py`) và tiếng Anh trên **16** `TARGET_INTENTS` chuẩn (`pipeline/dataset.py`) + `out_of_scope` (đã chốt `OD-004` và đồng bộ trong `llm_classifier.py`, `tracker.py`). | `Confirmed` (`OD-004`) / `Observed` | `services/intent_service/src/normalizer.py`, `llm_classifier.py`, `pipeline/dataset.py`, `tests/test_intent_llm.py` |

### 3.3 Điều phối Hội thoại, Truy xuất & Soạn thảo (`FR-DLG-*`, `FR-RAG-*`, `FR-ORD-*`)

| ID | Yêu cầu | Trạng thái | Nguồn / Bằng chứng |
| --- | --- | --- | --- |
| `FR-DLG-001` | **Trạng thái Hội thoại Đa lượt & Lưu trữ:** Lưu sessions và turns vào SQLite (`copilot_conversations.sqlite3`), duy trì active intent/order/facts qua các lượt, viết lại câu hỏi theo ngữ cảnh (`QueryRewriter`), và hỗ trợ chế độ live-chat handover. | `Proposed` (`Observed`) | `services/conversation_service/src/main.py`, `sqlite_state_store.py`, `tracker.py` |
| `FR-DLG-002` | **Gateway Fallback Độc lập:** Khi `conversation_service` mất kết nối, Gateway `/api/v1/copilot/query` chạy pipeline đơn lượt suy giảm gọi `intent_service`, `telemetry_service` và `rag_service` (`/retrieve` JSON array + `/generate`) dưới bảo vệ của Gateway guardrails. | `Confirmed` (safe fallback) / `Observed` | `services/gateway/src/main.py`, `services/gateway/src/clients.py`, `tests/test_gateway_rag_fallback.py` |
| `FR-RAG-001` | **Truy xuất Chính sách (`POST /retrieve`):** Truy xuất top-k `RetrievedDocument` dạng mảng JSON với `RETRIEVAL_METHOD=bm25` mặc định (hỗ trợ `tfidf`, `dense`, `hybrid`, `reranked`), đồng thời gắn cờ/loại bỏ bẫy chính sách hết hạn hoặc superseded. | `Proposed` (`Observed`) | `services/rag_service/src/main.py`, `retriever.py`, `README.md` |
| `FR-RAG-002` | **Sinh Bản nháp Trích dẫn Chính sách:** Soạn phản hồi CSKH tiếng Việt có trích dẫn `[doc_id]` bằng CKEY.VN LLM (`vantoanbk57/deepseek-v4.1-flash`), fallback sang template/macro tất định bám trích dẫn khi LLM lỗi (`no_citations_available`, `llm_timeout`, `all_llm_providers_failed`). | `Confirmed` (provider/safe fallback) / `Observed` | `services/rag_service/src/generator.py`, `services/conversation_service/src/policies/copilot_draft_engine.py` |
| `FR-ORD-001` | **Tra cứu & Hủy Đơn hàng:** Tra cứu đơn theo `order_id`, `phone`, `tracking_code` hoặc `customer_id` qua `telemetry_service` (SQLite + LRU cache, có fallback `OrderTools` cục bộ trong `conversation_service`), và chỉ cho phép hủy qua `POST /orders/{order_id}/cancel` khi trạng thái đơn hợp lệ (`can_cancel` / chưa `cancelled`/`delivered`/`shipping`). | `Proposed` (`Observed`) | `services/telemetry_service/src/repository.py`, `services/conversation_service/src/tools/order_tools.py` |

### 3.4 Vòng đời Chính sách, Telemetry & Audit (`FR-POL-*`, `FR-TEL-*`)

| ID | Yêu cầu | Trạng thái | Nguồn / Bằng chứng |
| --- | --- | --- | --- |
| `FR-POL-001` | **Soạn thảo, Phân tích & Đồng bộ Chính sách:** Hỗ trợ tạo, sửa, xóa và lọc hàng loạt chính sách từ văn bản thô hoặc file tải lên (`.docx`, `.txt`, `.json`, `.md`, `.csv`), tự tính `is_active` theo `get_vn_today()`, ghi audit snapshot (`CREATE`, `UPDATE`, `SUPERSEDE`, `AUTO_EXPIRE`, `AUTO_ACTIVATE`, `ROLLBACK`, `DELETE`), hỗ trợ rollback và gọi `rag_service /api/v1/rag/sync-kb`. | `Proposed` (`Observed`) | `services/document_service/src/policy_manager.py`, `policy_filter.py`, `routers/document_router.py` |
| `FR-TEL-001` | **Audit Tương tác, Drift & Shadow Telemetry:** Lưu interaction telemetry (`POST /audit/log`) và thao tác duyệt của nhân viên (`POST /audit/action` yêu cầu `final_text` khác rỗng cho `APPROVE`/`EDIT`), tính Levenshtein edit distance chuẩn hóa, gắn cờ rubber-stamping và continual-learning; cung cấp thống kê `/audit/stats`, phân tích drift `GET /audit/drift` và đánh giá shadow `POST /audit/shadow/evaluate`. | `Confirmed` (`Observed` trong code/tests) | `services/telemetry_service/src/main.py`, `repository.py`, `metrics.py`, `tests/test_production_drift_and_shadow.py` |
| `FR-TEL-002` | **Xuất Dataset Continual Learning:** Ghi thêm bản ghi tương tác ở nền vào `data/continual_learning_dataset.csv` và cung cấp tiện ích trích xuất phục vụ rà soát huấn luyện offline. | `Observed` (cross-boundary script import) | `services/conversation_service/src/main.py`, `scripts/export_continual_learning_dataset.py` |

---

## 4. Yêu cầu Phi chức năng (`NFR-*`)

| ID | Nhóm | Yêu cầu | Chỉ tiêu / Trạng thái | Nguồn / Bằng chứng |
| --- | --- | --- | --- | --- |
| `NFR-SEC-001` | Security (TLS) | Bắt buộc xác thực chứng chỉ TLS (`verify=True`) mặc định cho mọi HTTP/HTTPS LLM clients (`contracts/llm_failover.py`, `llm_classifier.py`, `generator.py`, `copilot_draft_engine.py`), hỗ trợ tùy chọn CA bundle qua `LLM_CA_BUNDLE`, `REQUESTS_CA_BUNDLE`, hoặc `SSL_CERT_FILE` (fail-closed nếu thiếu file). | `Confirmed` (Đã triển khai local; chờ xác minh handshake CKEY.VN online) | Quyết định chủ dự án; `tests/test_architecture_decisions_alignment.py` |
| `NFR-SEC-002` | Security (Secrets & Offline) | Chỉ lưu API keys trong biến môi trường/`.env` được ignore (không hardcode hay làm lộ trong logs/tests/docs). `DISABLE_EXTERNAL_LLM=true` phải đảm bảo 0 outbound LLM HTTP calls. | `Confirmed` / `Observed` | `contracts/llm_failover.py`, `tests/test_llm_failover_and_offline_isolation.py` |
| `NFR-TIME-001` | Tính nhất quán Thời gian | Dùng giờ thực `Asia/Ho_Chi_Minh` (`UTC+07:00`) bỏ độ lệch `+12 hours`; ghi ISO 8601 (`+07:00`) cho bản ghi mới; phân biệt UTC naive cũ (`telemetry_logs`) và wall-clock cũ khi đọc/sắp xếp/hiển thị mà không migrate hàng loạt lịch sử. | `Confirmed` | Quyết định chủ dự án; `contracts/schemas.py`, `frontend/src/lib/time.ts`, `repository.py`, `sqlite_state_store.py` |
| `NFR-REL-001` | Độ tin cậy & Fail-Closed | Sự cố tầng dưới (LLM, Intent, RAG, Conversation Service) phải hạ cấp an toàn về chuyển nhân viên hoặc template tất định mà không làm sập endpoint đầu vào. | `Confirmed` (safe fallback) / `Observed` | `services/gateway/src/main.py`, `services/conversation_service/src/main.py` |
| `NFR-REL-002` | Sẵn sàng & Circuit Breaker | SLA availability production: **`TBD`** (`OD-006`). `CircuitBreaker` (`services/gateway/src/circuit_breaker.py`, mặc định fail max `3`, reset `30s`) đã gắn vào ủy quyền `conversation_service` tại Gateway (`/api/v1/copilot/query`, `/query_stream`, `/health`) và điền `GatewayResponse.circuit_breaker_tripped` (`OD-007`). | `TBD` (SLA) / `Implemented` (`CircuitBreaker`) | `services/gateway/src/circuit_breaker.py`, `main.py`, `tests/test_contracts_and_integration.py` |
| `NFR-PERF-001` | Hiệu năng & Độ trễ | SLA latency đầu-cuối production: **`TBD`**. *Chỉ số tham chiếu local/eval (`Observed`, không phải SLA xác nhận):* `README.md` nêu mục tiêu truy xuất CPU `p95 < 15 ms` (BM25 `< 1 ms`); `run_release_gates.py` đặt cảnh báo P90 intent inference `> 2500 ms`; `fast_ack` hướng tới phản hồi đệm dưới 50ms; timeout HTTP của Gateway là `10s` (chung) / `35s` (RAG generate) / `60s` (Conversation proxy). | `TBD` (chỉ có giá trị `Observed` trong code/eval) | `README.md`, `evaluation/run_release_gates.py`, `services/gateway/src/clients.py` |
| `NFR-QUAL-001` | Chất lượng ML / Hành vi | Chỉ tiêu accuracy/F1 production được xác nhận: **`TBD`**. *Ngưỡng eval (`Observed`, không phải SLA sản phẩm):* `run_release_gates.py` dùng `typo_acc >= 75%`, `macro_f1 >= 60%`, `MFT >= 80%`, `INV >= 75%`, `DIR >= 85%`. | `TBD` (chỉ là cổng eval `Observed`) | `evaluation/run_release_gates.py`, `docs/architecture/overview.md` §5.1 |
| `NFR-COST-001` | Chi phí & Ngân sách Token | Ngân sách LLM API hàng tháng, giới hạn token mỗi request và ngưỡng tỷ lệ fallback: **`TBD`** (`max_tokens` quan sát trong code: `2048` ở `llm_classifier.py`, `4096` ở `generator.py` và `copilot_draft_engine.py`, `150` ở `tracker.py`). | `TBD` | `services/intent_service/src/llm_classifier.py`, `rag_service/src/generator.py` |
| `NFR-OBS-001` | Khả năng Quan sát | Mỗi microservice cung cấp `GET /health`; response từ Gateway/Conversation điền đủ `components_used`, `guardrail`, `retrieval_status` và `interaction_id` phục vụ audit truy vết. | `Observed` / `Proposed` | Tất cả `services/*/src/main.py`, `contracts/schemas.py` |

---

## 5. Ràng buộc An toàn & Nghiệp vụ (`Observed` vs. `Confirmed`)

> **Quan trọng:** Các quy tắc an toàn dưới đây là hành vi **đã quan sát** trong triển khai hiện tại (`services/gateway/src/guardrails.py`, `services/conversation_service/src/policies/`). Trong khi nguyên tắc *fail-closed / fallback an toàn* là **`Confirmed`**, danh sách intent chi tiết, ngưỡng số và quy tắc regex cần được chủ dự án chốt chính thức trước khi coi là đặc tả sản phẩm bất biến.

| ID | Ràng buộc | Hành vi Hiện tại (`Observed`) | Trạng thái Xác nhận Sản phẩm |
| --- | --- | --- | --- |
| `SC-001` | **Chặn Intent Tài chính** | Các intent thuộc `FINANCIAL_INTENTS` (`{"request_refund", "payment_issue"}`) chặn sinh câu trả lời bằng LLM (`allow_llm=False`, `action_type="DIRECT_REFUND_FORM"`). | Nguyên tắc `Confirmed`; tập intent cụ thể `Proposed` |
| `SC-002` | **Chốt chặn Lời hứa Tài chính Runtime** | `evaluate_runtime_safety_envelope()` chặn bản nháp LLM hứa hoàn tiền/bồi thường bằng tiền trừ khi `order_data.status` thuộc `{"REFUND_PENDING", "CANCELLED", "RETURN_APPROVED"}` (`is_hard_fail=True`). | `Observed` / `Proposed` |
| `SC-003` | **Chốt chặn Phạm vi Intent, Unavailable & Confidence** | `out_of_scope`, `human_agent`, `unknown_query`, `unavailable_fallback`, confidence lỗi/`NaN`, `is_in_scope=False`, hoặc confidence `< INTENT_CONFIDENCE_THRESHOLD` (mặc định `0.60` thống nhất qua Gateway, Conversation Tracker và Dispatcher; chỉ bỏ qua cho câu trong phạm vi có confidence thấp nếu bật `DISABLE_CONFIDENCE_GUARD=true`) đều chuyển `ESCALATE_HUMAN`. `is_in_scope` tách khỏi confidence và kiểm tra tư cách 16 intent chuẩn (`contracts/safety.py`). | `Confirmed` (thống nhất `0.60` + tách scope, `OD-005`) |
| `SC-004` | **Kiểm soát Thời hạn & Chính sách bị Thay thế** | `policy_type="superseded"` luôn bị chặn; `is_active=False` luôn bị chặn; `temporary` yêu cầu `effective_date` và `expiration_date` hợp lệ bao gồm `get_vn_today()`; `permanent` bỏ qua việc thiếu `expiration_date`. | `Observed` / `Proposed` |
| `SC-005` | **Chốt chặn Độ trung thực Phản hồi / Ảo giác** | Cả Gateway fallback và luồng chính Conversation Service (`/chat` và `/chat_stream`) đều gọi kiểm tra faithfulness & numeric-grounding dùng chung trong `contracts/safety.py` với `citations` + `order_data` (`FAITHFULNESS_THRESHOLD=0.70`). Cơ chế HITL 2 nhánh (`TASK-20261204`, `Observed Implementation`): giữ nguyên bản nháp ở Nhánh 2 khi có cảnh báo grounding/faithfulness đồng thời chỉ rõ `violations` + 100% `ground_truth_hints` cho nhân viên; dùng `is_hard_fail=True` thay bản nháp cho Nhánh 1 (cam kết trái thẩm quyền/injection/nháp rỗng). | `Confirmed` (`TASK-20261204` đã triển khai) |
| `SC-006` | **Phòng thủ Prompt Injection** | `evaluate_prompt_injection()` chặn các mẫu regex jailbreak/moi system-prompt ở cả tiền kiểm và hậu kiểm (`ESCALATE_HUMAN`, `is_hard_fail=True`). | `Observed` / `Proposed` |
| `SC-007` | **Toàn vẹn Audit Duyệt của Con người** | `telemetry_service` từ chối thao tác `APPROVE` hoặc `EDIT` với `final_text` rỗng (`HTTP 422`), tính edit distance và gắn cờ rubber-stamping (`detect_rubber_stamping`). | `Observed` / `Proposed` |

---

## 6. Tiêu chí Nghiệm thu cho các Yêu cầu Trọng tâm

| AC ID | Bao phủ | Tiêu chí Nghiệm thu (Điều kiện Kiểm chứng được) | Bằng chứng Kiểm chứng Hiện tại |
| --- | --- | --- | --- |
| `AC-INT-001` | `FR-INT-001`, `FR-INT-002` | **Given** câu hỏi nghiệp vụ và phản hồi hợp lệ từ CKEY.VN LLM (gồm `out_of_scope`), **when** `IntentPredictor.predict()` chạy ở chế độ `llm` hoặc `hybrid`, **then** trả về kết quả LLM với `model_name` thật và không gọi ML fallback. | Đã kiểm chứng với HTTP mock (`test_architecture_decisions_alignment.py`); chờ gọi live CKEY.VN |
| `AC-INT-002` | `FR-INT-002`, `FR-INT-004` | **Given** LLM chính không khả dụng và đã nạp ML artifacts (`has_ml_artifacts=True`), **when** `IntentPredictor.predict()` chạy, **then** fallback sang `_predict_ml()`, gắn `model_name` của ML và thực hiện 0 lần gọi Gemini. | Đã kiểm chứng với ML/LLM mock (`test_architecture_decisions_alignment.py`) |
| `AC-INT-003` | `FR-INT-002`, `BR-002`, `SC-003` | **Given** cả LLM và ML artifacts đều không khả dụng, **when** câu hỏi đi vào `IntentPredictor`, `ConversationService` (kể cả lượt 2 đã có `active_intent`) hoặc `Gateway` fallback, **then** trả `intent="unknown_query"`, `confidence=0.0`, `is_in_scope=False`, `model_name="unavailable_fallback"`, và guardrail trả `allow_llm=False`, `action_type="ESCALATE_HUMAN"`. | Đã kiểm chứng offline (`test_architecture_decisions_alignment.py`) |
| `AC-GW-001` | `FR-DLG-002`, `FR-RAG-001` | **Given** `conversation_service` mất kết nối và `rag_service /retrieve` trả mảng JSON `[...]`, **when** `POST /api/v1/copilot/query` chạy, **then** Gateway parse citations thành `List[RetrievedDocument]`, qua `evaluate_policy_guard` và trả `draft_text` có căn cứ; nếu `/retrieve` trả `[]`, Gateway chuyển nhân viên qua `blocked_policy_guard`. | Đã kiểm chứng bằng `httpx.MockTransport` (`test_gateway_rag_fallback.py`) |
| `AC-TIME-001` | `BR-005`, `NFR-TIME-001` | **Given** giờ hệ thống, **when** tạo mới sessions, turns, telemetry audit logs, order cancellations hoặc policy audit logs, **then** timestamps dùng `Asia/Ho_Chi_Minh` (`+07:00`) không lệch `+12h`, các dòng `telemetry_logs` UTC cũ và sessions naive sắp xếp đúng thứ tự qua nửa đêm, và dòng cũ giữ nguyên. | Đã kiểm chứng offline (`test_architecture_decisions_alignment.py`, `frontend` `tsc --noEmit`) |
| `AC-SEC-001` | `NFR-SEC-001`, `NFR-SEC-002` | **Given** cấu hình mặc định không có custom CA env vars, **when** OpenAI-compatible hoặc Gemini HTTP clients thực thi, **then** truyền `verify=True`; nếu `LLM_CA_BUNDLE` trỏ file hợp lệ thì sử dụng, thiếu file trên đĩa thì báo `FileNotFoundError`; và `DISABLE_EXTERNAL_LLM=true` phát sinh 0 outbound LLM HTTP calls. | Đã kiểm chứng offline với mocks (`test_architecture_decisions_alignment.py`, `test_llm_failover_and_offline_isolation.py`) |
| `AC-SAF-001` | `BR-003`, `SC-001`..`005` | **Given** intent tài chính (`request_refund`, `payment_issue`), citations hết hạn/superseded, prompt injection payloads, hoặc số liệu bịa đặt trong Gateway fallback, **when** guardrails đánh giá request/draft, **then** trả `allow_llm=False` và `DIRECT_REFUND_FORM` hoặc `ESCALATE_HUMAN`. | Đã kiểm chứng offline (`test_guardrails.py`, `test_robustness.py`, `test_mlip_evaluation.py`) |

---

## 7. Giả định & Quyết định Mở (`OD-*`)

### Giả định (`ASM-*`)
Các giả định chưa kiểm chứng chi tiết, bằng chứng, tác động, kế hoạch kiểm chứng và độ ưu tiên được duy trì tập trung tại [docs/assumptions.md](../assumptions.md) (`ASM-001`..`ASM-007`) để tránh trùng lặp.

### Quyết định Mở (`OD-*` — Cần ý kiến Chủ dự án)
- `OD-001` (**Lộ trình UI Deployment**): React (`frontend/`) có thay thế hoàn toàn Streamlit (`ui_service`) trong `docker-compose.yml` hay không, và kế hoạch ngừng dùng Streamlit ra sao?
- `OD-002` (**Module 1 ML Fallback Artifacts**): Khi nào và dùng bộ dữ liệu/họ mô hình nào (ONNX PhoBERT/MiniLM hay sklearn) để huấn luyện & triển khai bản Module 1 artifacts hoàn chỉnh vào `artifacts/models/intent/`?
- `OD-003` (**Kiểm chứng TLS Online**): Xác nhận trong môi trường online được cấp quyền xem `https://api.xah.io/v1` có xác thực sạch với CA gốc chuẩn hay cần cấu hình `LLM_CA_BUNDLE`.
- `OD-004` (**Kích thước Taxonomy Intent — ĐÃ CHỐT: 16 Intent chuẩn**): Chủ dự án đã xác nhận đủ **16** `TARGET_INTENTS` trong `services/intent_service/src/pipeline/dataset.py` (12 intent nghiệp vụ cốt lõi + `warranty`, `get_discounts`, `create_account`, `recover_password`) cùng `out_of_scope` là taxonomy chuẩn. `llm_classifier.py`, `tracker.py`, `test_intent_llm.py` và specs đã đồng bộ.
- `OD-005` (**Chốt Quy tắc Guardrail & Ngưỡng — ĐÃ CHỐT TRONG CODE/DOCS**): Chủ dự án duyệt thống nhất `INTENT_CONFIDENCE_THRESHOLD = 0.60`, tách `is_in_scope` qua `contracts/safety.py::is_intent_in_scope`, chuẩn hóa prompt LLM/clamp `[0.0, 1.0]`, và áp dụng chung `FAITHFULNESS_THRESHOLD=0.70` / numeric-grounding trong `conversation_service` (`evaluate_runtime_safety_envelope`). Việc chọn cutoff cho Module 1 ML thật vẫn gắn với `OD-002`.
- `OD-006` (**SLAs Định lượng (`TBD` Targets)**): Xác định chỉ tiêu nghiệm thu sản phẩm cho độ trễ đầu-cuối, độ sẵn sàng, chất lượng intent/retrieval và ngân sách token/chi phí LLM.
- `OD-007` (**Circuit Breaker & Dọn Contract — ĐÃ CHỐT TRONG CODE**): Đã đối soát các trường tùy chọn trên `frontend/src/types/index.ts` (`retrieval_status`, `circuit_breaker_tripped`, `is_hard_fail`, `violations`, `all_probabilities`), gỡ bỏ kwargs dư trong `conversation_service/src/main.py`, chuẩn hóa docstring Port `8006`, đồng bộ `handover_session` + `/api/v1/conversation/handover`, và đấu nối `CircuitBreaker` vào Gateway (`/query`, `/query_stream`, `/health`), kiểm chứng tại `tests/test_contracts_and_integration.py`.
- `OD-008` (**Quản trị Timestamp Lịch sử & Continual Learning**): Xác nhận việc giữ nguyên timestamps SQLite/JSON/CSV cũ không migrate có đủ cho dài hạn không, và chốt quy tắc quản trị/PII cho `data/continual_learning_dataset.csv`.
