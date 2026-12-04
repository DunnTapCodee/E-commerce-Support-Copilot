# E-commerce Support Copilot — Tổng quan Kiến trúc (v1)

> **Mục đích:** Tài liệu kiến trúc tham chiếu cho coding agents và kỹ sư làm việc trong `E-commerce-Support-Copilot`.
> **Nhãn Trạng thái Nhận thức (Epistemic Status Tags):** Mọi nhận định trong tài liệu này được phân loại thành:
> - `Observed` — Đã xác minh trực tiếp trong mã nguồn, cấu hình hoặc schemas của repo.
> - `Confirmed` — Đã được chủ dự án/người dùng xác nhận tường minh.
> - `Assumption` — Giả định kỹ thuật đang dùng suy ra từ cấu hình runtime; chưa phải requirement chính thức.
> - `Proposed` — Đề xuất cải tiến hoặc dọn dẹp; **chưa** được triển khai và **chưa** phải requirement được duyệt.
> - `Open Decision` — Câu hỏi về sản phẩm hoặc kiến trúc chưa chốt, cần định hướng từ chủ dự án.

---

## 1. Các Quyết định Kiến trúc đã Chốt (`Confirmed`)

1. **Primary UI:** React/Vite (`frontend/`) là UI chính thức để tiếp tục phát triển. Streamlit (`services/ui_service/`) là UI legacy được giữ lại để tham chiếu và hỗ trợ các luồng hiện tại; không xóa Streamlit hay tự ý thay đổi cấu trúc UI trong `docker-compose.yml` chỉ vì quyết định này.
2. **Intent Classification:** `LLM làm chính -> ML fallback khi LLM không khả dụng -> chuyển nhân viên an toàn (safe human escalation)`, sử dụng CKEY.VN (`LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=https://api.xah.io/v1`, `OPENAI_MODEL=vantoanbk57/deepseek-v4.1-flash`, `INTENT_BACKEND=llm`). ML chỉ được dùng làm fallback khi local ML artifact hợp lệ đã được nạp; nếu cả LLM và ML đều không khả dụng, hệ thống fail-closed và chuyển cho nhân viên hỗ trợ mà không âm thầm chuyển sang Gemini hay provider khác.
3. **Xử lý Thời gian:** Gỡ bỏ độ lệch nhân tạo `+12 hours` và khôi phục giờ Việt Nam thực (`Asia/Ho_Chi_Minh`, `UTC+07:00`) dùng timestamp ISO 8601 có múi giờ cho bản ghi mới, đồng thời đối chiếu tường minh giữa UTC cũ và `Asia/Ho_Chi_Minh` cho các dòng naive cũ. Dữ liệu lịch sử đã lưu **không** bị migrate hàng loạt hay ghi đè.
4. **Bảo mật TLS:** Bật xác thực chứng chỉ TLS (`verify=True`) mặc định trên mọi HTTP clients (`contracts/llm_failover.py`, `llm_classifier.py`, `generator.py`, `copilot_draft_engine.py`), kèm tùy chọn CA bundle qua các biến môi trường chuẩn (`LLM_CA_BUNDLE` / `REQUESTS_CA_BUNDLE` / `SSL_CERT_FILE`). Tuyệt đối không dùng `verify=False` làm giải pháp tạm.
5. **Git Workflow (Quy ước nhánh Proposed/Confirmed):**
   - `main`: nhánh ổn định (stable)
   - `refine`: nhánh tích hợp hiện tại
   - `feature/*`, `fix/*`, `docs/*`: các nhánh làm việc theo phạm vi

---

## 2. Tổng quan Hệ thống & Trách nhiệm Từng Thành phần (`Observed`)

Hệ thống là một E-commerce Customer Support Copilot đa service hỗ trợ song ngữ Việt/Anh với quy trình duyệt Human-in-the-Loop, deterministic policy/financial guardrails, lưu trữ SQLite và 2 UI clients.

| Thành phần | Port mặc định (Local / Docker Host) | Entrypoint / Modules chính | Trách nhiệm chính (`Observed`) |
| --- | --- | --- | --- |
| **React/Vite SPA (Primary UI)** | `5173` / N/A | `frontend/src/`, `frontend/vite.config.ts` | UI TypeScript/React chính thức (`npm run dev` trên `:5173`) proxy `/api` tới `VITE_API_URL` (mặc định `http://127.0.0.1:8000`), hỗ trợ SSE streaming (`/query_stream`) và giao diện RBAC customer/staff. |
| **Streamlit UI (Legacy UI)** | `8501` / `8501` | `services/ui_service/src/app.py`, `views/` | UI workbench legacy giữ lại trong Docker Compose & `run_dev.py` (Chat, Policy Management, Audit Notifications, Telemetry) giao tiếp với `gateway` qua `GATEWAY_URL`. |
| **API Gateway** | `8000` / `8000, 18000` | `services/gateway/src/main.py`, `clients.py`, `guardrails.py`, `routers/` | Cổng HTTP trung tâm (`/api/v1/copilot/*`); proxy hội thoại sang `conversation_service` kèm fallback độc lập khi suy giảm; proxy CRUD chính sách (`policy_router.py`) và RBAC views (`rbac_router.py`); chứa logic guardrail dùng chung. |
| **Conversation Service** | `8006` / `18006` | `services/conversation_service/src/main.py`, `dialogue_state/`, `input_pipeline/`, `policies/`, `memory/` | Bộ điều phối hội thoại đa lượt chính (`/chat`, `/chat_stream` SSE, `/fast_ack`); tiền xử lý song song (`asyncio.gather` cho phân loại input, dự đoán intent, viết lại câu hỏi); lưu session & turn vào SQLite; khớp đơn hàng; sinh bản nháp; runtime safety envelope; xuất CSV continual-learning ở nền. |
| **Intent Service** | `8005` / `18005` | `services/intent_service/src/main.py`, `predictor.py`, `llm_classifier.py`, `normalizer.py`, `router.py` | Phân loại intent song ngữ (`POST /predict`) trên 16 `TARGET_INTENTS` + `out_of_scope` (`pipeline/dataset.py`). Thực thi `LLM primary -> ML fallback -> unavailable_fallback` ở chế độ `llm`/`hybrid`, cùng chế độ `ml` thuần offline. |
| **RAG Service** | `8002` / `18002` | `services/rag_service/src/main.py`, `retriever.py`, `indexer.py`, `generator.py`, `search_experiments.py` | Truy xuất chính sách (`POST /retrieve`) và sinh bản nháp có căn cứ (`POST /generate`), cùng đồng bộ chỉ mục KB (`POST /api/v1/rag/sync-kb` / `/ingest`). Phương pháp truy xuất mặc định là `bm25` (hỗ trợ thêm `tfidf`, `dense`, `hybrid`, `reranked`). |
| **Document Service** | `8004` / `18004` | `services/document_service/src/main.py`, `policy_manager.py`, `policy_filter.py`, `routers/document_router.py` | CRUD vòng đời chính sách, bóc tách văn bản thô & file (`.docx`, `.pdf`, `.txt`, v.v.) qua bộ lọc LLM/heuristic, tự động tính `is_active` theo ngày Việt Nam (`get_vn_today`), lưu vết audit chính sách, rollback phiên bản và kích hoạt đồng bộ RAG KB. |
| **Telemetry Service** | `8003` / `18003` | `services/telemetry_service/src/main.py`, `database.py`, `repository.py`, `cache.py`, `metrics.py` | Lưu trữ SQLite & tra cứu LRU-cached cho đơn hàng (`/orders/*`), audit logs tương tác (`/audit/log`, `/audit/action`, `/audit/stats`), chỉ số Levenshtein edit distance & rubber-stamping, và hồ sơ staff/customer (`/staff`, `/customers`). |
| **Shared Contracts** | Library | `contracts/schemas.py`, `contracts/llm_failover.py`, `contracts/safety.py` | Pydantic v2 DTOs dùng chung, helper múi giờ Việt Nam chuẩn (`VN_TZ`, `get_vn_now`, `get_vn_today`, `get_system_now`), bộ kiểm tra an toàn dùng chung và client HTTP/SSE failover đa key có xác thực TLS. |

### Sơ đồ Kiến trúc Tổng thể (`Observed`)

```mermaid
flowchart LR
    UI_RE["React Vite SPA (Primary :5173)"] --> GW["API Gateway (:8000)"]
    UI_ST["Streamlit UI (Legacy :8501)"] --> GW

    GW -->|"Primary /chat, /chat_stream, /fast_ack"| CS["Conversation Service (:8006)"]
    GW -->|"Policy proxy"| DS["Document Service (:8004)"]
    GW -->|"Stats, Staff, Customers"| TS["Telemetry Service (:8003)"]
    GW -.->|"Fallback only"| IS["Intent Service (:8005)"]
    GW -.->|"Fallback only"| RS["RAG Service (:8002)"]

    CS --> IS
    CS --> RS
    CS --> TS
    DS -->|"POST /api/v1/rag/sync-kb"| RS

    CS --> DB_CONV[("copilot_conversations.sqlite3")]
    CS --> CSV_CL[("data/continual_learning_dataset.csv")]
    TS --> DB_TEL[("copilot_telemetry.sqlite3")]
    DS --> KB_JSON[("data/knowledge_base/*.json")]
    RS --> KB_JSON
    RS --> VEC_PKL[("artifacts/vector_store/policy_index.pkl")]

    IS & RS & DS & CS -.->|"TLS-verified HTTPS (CKEY.VN Primary)"| LLM["External LLM Provider"]
```

---

## 3. Ranh giới Service, Phụ thuộc & API Contracts (`Observed`)

### 3.1 Giao tiếp Liên Service & Ranh giới

- **Gateway (`8000`)** là điểm vào backend duy nhất cho client:
  - Chat & sessions: `/api/v1/copilot/query`, `/api/v1/copilot/query_stream` (SSE), `/api/v1/copilot/fast_ack`, `/api/v1/copilot/sessions`, `/api/v1/copilot/session*`, `/api/v1/copilot/message` -> proxy sang `conversation_service`.
  - Quản lý chính sách (`services/gateway/src/routers/policy_router.py`): `/api/v1/copilot/policy/*` và `/api/v1/copilot/policies*` -> proxy sang `document_service`.
  - Giao diện RBAC Staff & Customer (`services/gateway/src/routers/rbac_router.py`): `/api/v1/copilot/staff*` -> `telemetry_service`; `/api/v1/copilot/customers/{id}/overview` tổng hợp `telemetry_service` (`/customers/{id}`, `/orders/customer/{id}`) và `conversation_service` (`/api/v1/conversation/sessions`).
  - Telemetry & Evaluation: `/api/v1/copilot/action`, `/api/v1/copilot/stats` -> `telemetry_service`; `/api/v1/copilot/evaluation/*` chạy `evaluation.evaluation_runner.EvaluationRunner` và testing suite ngay trong tiến trình Gateway.
- **Conversation Service (`8006`)** sở hữu trạng thái hội thoại đa lượt, phân loại đầu vào (`InputClassifier`), viết lại câu hỏi theo ngữ cảnh (`QueryRewriter`), khớp đơn hàng (`OrderMatcher` + `OrderTools`), sinh câu đệm (`CustomerAcknowledgementEngine`), điều phối phản hồi (`ResponsePolicyDispatcher`), và sinh bản nháp Copilot streaming/non-streaming (`CopilotDraftEngine`).
  - *Liên kết chéo ranh giới (`Observed`):* `services/conversation_service/src/main.py` import trực tiếp `append_single_interaction_to_csv` từ `scripts/export_continual_learning_dataset.py` và đọc `data/mock_orders.json` qua `OrderTools` làm fallback cục bộ khi `telemetry_service` không trả về đơn hàng.
- **Intent Service (`8005`)** thực thi `LLM primary -> ML fallback -> safe human escalation`:
  - `IntentPredictor.predict()` ưu tiên `LLMIntentClassifier` (CKEY.VN OpenAI-compatible) ở chế độ `llm`/`hybrid`, giữ nguyên các quyết định hợp lệ của LLM (kể cả `out_of_scope`) mà không để ML ghi đè.
  - Khi `LLMIntentClassifier` không khả dụng (thiếu credentials, lỗi HTTP/mạng, hoặc JSON lỗi -> `semantic_rule_fallback` nội bộ), `IntentPredictor` rơi về `_predict_ml()` **chỉ khi** `has_ml_artifacts` là True (`backends` hoặc `legacy_model` đã nạp).
  - Nếu cả LLM lẫn ML artifacts đều không khả dụng (trong runtime bình thường khi chưa bật `DISABLE_EXTERNAL_LLM`), `IntentPredictor` trả `IntentPredictionResponse(intent="unknown_query", confidence=0.0, is_in_scope=False, model_name="unavailable_fallback")`.
  - Cả `gateway` (`evaluate_intent_guard`) và `conversation_service` (`execute_dialogue_preprocessing` + `ResponsePolicyDispatcher`) đều xử lý `unavailable_fallback` hoặc `intent_service` mất kết nối theo hướng fail-closed (`ESCALATE_HUMAN`, `allow_llm=False`), kể cả ở phiên đa lượt đã có `active_intent` trước đó hoặc bật `DISABLE_CONFIDENCE_GUARD=true`.
  - Cờ `DISABLE_EXTERNAL_LLM=true` đảm bảo cô lập test offline (`_predict_ml` ở `hybrid` nếu đã nạp, hoặc `semantic_rule_fallback` cho bộ test hành vi/cô lập offline).
- **RAG Service (`8002`)** quản lý lập chỉ mục/truy xuất chính sách và sinh bản nháp dựa trên chính sách (`POST /generate`). Ở luồng **chính**, `conversation_service` gọi `rag_service /retrieve` để lấy citations rồi tự sinh bản nháp qua `CopilotDraftEngine`; còn luồng **fallback** của `gateway` gọi cả `rag_service /retrieve` và `rag_service /generate`.
- **Document Service (`8004`)** quản lý kho JSON chính sách chuẩn và nhật ký audit chính sách; sau các thao tác thay đổi (`create`, `update`, `delete`, `rollback`, `sync-active-status`), service này gọi `rag_service` qua `POST /api/v1/rag/sync-kb`.
- **Telemetry Service (`8003`)** quản lý `copilot_telemetry.sqlite3`, bộ nhớ đệm `OrderLRUCache` (mặc định `256`), và các endpoint telemetry production (`/audit/stats`, `GET /audit/drift` đọc `recent_records`, `POST /audit/shadow/evaluate`).

### 3.2 Các Shared Contracts chính (`contracts/schemas.py`)

| Contract Model | Producer -> Consumer | Trường chính / Ghi chú (`Observed`) |
| --- | --- | --- |
| `QueryRequest` | UI -> Gateway -> Conversation Service | `query`, `session_id` (mặc định UUID), `customer_id`. |
| `IntentPredictionResponse` | Intent Service -> Conversation / Gateway | `intent`, `confidence` (`[0, 1]`), `is_in_scope`, `language`, `model_name` (ghi nhận đúng backend/model thực tế, VD `vantoanbk57/deepseek-v4.1-flash`, `legacy_baseline`, `semantic_rule_fallback`, `unavailable_fallback`), `latency_ms`, `all_probabilities`. |
| `RetrievedDocument` | RAG / Document Service -> Consumers | `doc_id`, `category`, `title`, `content`, `version`, `is_active`, `policy_type` (`permanent` \| `temporary` \| `superseded`), `effective_date`, `expiration_date`, `tags`, `score`. |
| Response `POST /retrieve` | `rag_service` -> `conversation_service` / `gateway` | Trả về mảng JSON `List[RetrievedDocument]`. `MicroserviceClients.retrieve_policies` chấp nhận cả mảng JSON lẫn định dạng cũ `{"documents": [...]}`. |
| `RAGGenerateRequest` / `Response` | Gateway -> `rag_service /generate` | Request: `query`, `citations`. Response: `draft_text`, `citations`, `latency_ms`, `generation_mode`, `fallback_reason`. |
| `GatewayResponse` | Conversation / Gateway -> UI | `interaction_id`, `intent`, `guardrail`, `citations`, `draft_text`, `order_data`, `tool_calls`, `generation_mode`, `suggested_reply`, `agent_guidance`, `input_type`, `active_facts`, `is_live_chat`, `customer_acknowledgement`, `session_turns`, `context_summary`, `retrieval_status`, `circuit_breaker_tripped`, `components_used`, `rewritten_query`. |
| `AuditLogCreate` / `HumanActionUpdate` | Gateway / Conversation / UI -> Telemetry | `HumanActionUpdate.action` thuộc `Literal["APPROVE", "EDIT", "REJECT", "ESCALATE"]`. |

---

## 4. Các Luồng Runtime Cốt lõi (`Observed`)

### 4.1 Luồng Hỏi-Đáp Copilot Chính & Fallback (`POST /api/v1/copilot/query`)

```mermaid
sequenceDiagram
    autonumber
    participant UI as UI Client
    participant GW as API Gateway (:8000)
    participant CS as Conversation Service (:8006)
    participant IS as Intent Service (:8005)
    participant RS as RAG Service (:8002)
    participant TS as Telemetry Service (:8003)

    UI->>GW: POST /api/v1/copilot/query
    alt Conversation Service reachable (Primary)
        GW->>CS: POST /api/v1/conversation/chat
        CS->>TS: GET /orders/{key} (or local OrderTools fallback)
        par Concurrent Preprocessing (asyncio.gather)
            CS->>CS: InputClassifier.classify_utterance()
            CS->>IS: POST /predict (LLM primary -> ML fallback -> unavailable_fallback)
            CS->>CS: QueryRewriter.rewrite_query()
        end
        CS->>RS: POST /retrieve (unless chitchat or live_chat)
        CS->>CS: ResponsePolicyDispatcher + CopilotDraftEngine + SafetyEnvelope
        CS-->>CS: Background: SQLite MemoryWorker + Continual Learning CSV
        CS-->>TS: Background: POST /audit/log (+07:00)
        CS-->>GW: GatewayResponse
    else Conversation Service unreachable (Gateway Fallback)
        GW->>IS: POST /predict
        GW->>TS: GET /orders/{key}
        GW->>GW: evaluate_intent_guard + evaluate_financial_guard
        GW->>RS: POST /retrieve (JSON array)
        GW->>GW: evaluate_policy_guard
        GW->>RS: POST /generate
        GW->>GW: evaluate_response_faithfulness
        GW-->>TS: Background: POST /audit/log (+07:00)
    end
    GW-->>UI: GatewayResponse
```

*Luồng Streaming (`Observed`):* `POST /api/v1/copilot/query_stream` chuyển tiếp các SSE events (`event: meta`, `event: token`, `event: done`) từ `conversation_service /api/v1/conversation/chat_stream`, và tự tổng hợp 3 SSE events (`meta`, 1 `token`, `done`) từ `process_copilot_query` nếu luồng streaming lỗi.

### 4.2 Vòng đời Chính sách & Đồng bộ Knowledge Base

```mermaid
flowchart LR
    Admin["Staff / Admin UI"] -->|"Raw text or file"| GW["Gateway policy_router"]
    GW --> DS["Document Service (:8004)"]
    DS -->|"LLM / Heuristic parse"| PF["policy_filter.py"]
    DS -->|"Compute is_active (VN_TZ) & write"| PJ[("policies.json")]
    DS -->|"Prepend ISO +07:00 audit snapshot"| AL[("policy_audit_logs.json")]
    DS -->|"POST /api/v1/rag/sync-kb"| RS["RAG Service (:8002)"]
    RS -->|"Reload JSON & fit TF-IDF/BM25"| PKL[("policy_index.pkl")]
```

---

## 5. Lưu trữ, Cơ sở dữ liệu & Xử lý Thời gian (`Observed`)

### 5.1 Danh mục Lưu trữ

| Kho lưu / Artifact | Engine / Định dạng | Service sở hữu | Đường dẫn Docker / Mặc định Local | Ghi chú (`Observed`) |
| --- | --- | --- | --- | --- |
| **Telemetry & Orders DB** | SQLite (WAL mode) | `telemetry_service` | `/app/db_storage/copilot_telemetry.sqlite3` / `./copilot_telemetry.sqlite3` | Bảng: `telemetry_logs`, `orders`, `staff`, `customers`. Tự động migrate từ `data/mock_orders.json` nếu `orders` rỗng và tự seed staff/customers khi khởi động. |
| **Conversations DB** | SQLite (WAL mode) | `conversation_service` | `/app/db_storage/copilot_conversations.sqlite3` / `./copilot_conversations.sqlite3` | Bảng: `conversation_sessions`, `conversation_turns`. Lưu ý: `data/copilot_conversations.sqlite3` cũng tồn tại trong repo. |
| **Policy Knowledge Base** | JSON array | `document_service` (rw), `rag_service` (ro) | `data/knowledge_base/policies.json` | Ghi nhận 52 bản ghi chính sách (49 `is_active=True`, gồm `POL-BRAND-001`). |
| **Policy Audit Logs** | JSON array | `document_service` | `data/knowledge_base/policy_audit_logs.json` | Lưu snapshot `CREATE`, `UPDATE`, `SUPERSEDE`, `AUTO_EXPIRE`, `AUTO_ACTIVATE`, `ROLLBACK`, `DELETE` (mới nhất lên đầu). |
| **Mock Orders Seed** | JSON array | `telemetry_service`, `conversation_service` | `data/mock_orders.json` | Ghi nhận 100 bản ghi đơn hàng. Dùng cho cả SQLite seeding lẫn tra cứu cục bộ `OrderTools`/`OrderMatcher`. |
| **Vector Index** | `joblib` pickle | `rag_service` | `artifacts/vector_store/policy_index.pkl` | Lưu `TfidfVectorizer`, `documents` và `doc_matrix`; được dựng lại khi `rag_service` khởi động (`lifespan`) và khi gọi `/sync-kb`. |
| **Continual Learning CSV** | CSV | `conversation_service` -> `scripts/export_continual_learning_dataset.py` | `data/continual_learning_dataset.csv` | Được ghi thêm ở nền sau mỗi request `/chat` và `/chat_stream`. |
| **Intent Model Artifacts** | Thư mục / `.npz` / `.pkl` | `intent_service` | `artifacts/models/intent/` (`router`, `vi`, `en`), `artifacts/models/intent_model.pkl`, `artifacts/models/legacy_linearsvc_en/`, `ML-model/` | Nạp router + TF-IDF Logistic Regression (`en`/`vi`); `_load_legacy_model()` có thể fallback sang `ML-model/` hoặc `artifacts/models/intent_model.pkl` nếu thiếu artifact chính. |

### 5.2 Quy ước Múi giờ & Timestamp (`Observed`)

- **Đồng hồ chuẩn (`contracts/schemas.py`):** `VN_TZ` phân giải `ZoneInfo("Asia/Ho_Chi_Minh")` (kèm fallback `timezone(timedelta(hours=7))` nếu thiếu OS tzdata). `get_vn_now()`, `get_vn_today()` và `get_system_now()` trả về giờ Việt Nam thực (`UTC+07:00`) **không có độ lệch `+12 hours`**.
- **Định dạng ghi mới:**
  - `conversation_service` (`PersistentStateStore`, `ConversationState`, `ConversationSessionState`), `telemetry_service` (`TelemetryRepository.insert_audit_log`, `cancel_order`) và `document_service` (`policy_audit_logs.json`) ghi chuỗi ISO 8601 kèm múi giờ (`YYYY-MM-DDTHH:MM:SS+07:00`).
  - `PersistentStateStore.get_full_session_details()` trích xuất `"HH:MM"` (`created_at[11:16]`), tương thích cả dòng cũ `"YYYY-MM-DD HH:MM:SS"` lẫn dòng mới `"YYYY-MM-DDTHH:MM:SS+07:00"`.
  - Kiểm tra ngày hiệu lực chính sách (`gateway/src/guardrails.py` và `document_service/src/policy_manager.py`) mặc định dùng `reference_date = get_vn_today()`.
  - `scripts/export_continual_learning_dataset.py` ghi `created_at` theo `Asia/Ho_Chi_Minh` (`%Y-%m-%d %H:%M:%S`) để giữ nguyên cấu trúc cột CSV hiện hữu.
- **Xử lý Lịch sử Hỗn hợp (`Observed`, dữ liệu cũ giữ nguyên):**
  - Dữ liệu lịch sử trong `copilot_conversations.sqlite3`, `copilot_telemetry.sqlite3`, `policy_audit_logs.json` và `continual_learning_dataset.csv` **không** bị sửa đổi hay migrate.
  - `TelemetryRepository.get_stats()` và `get_continual_learning_pool()` sắp xếp các dòng bằng Python theo thời điểm UTC đã parse (diễn giải dòng `telemetry_logs.timestamp` naive cũ từ SQLite `CURRENT_TIMESTAMP` là UTC và dòng ISO `+07:00` mới theo đúng offset) để ranh giới nửa đêm và lịch sử hỗn hợp sắp xếp chính xác.
  - `PersistentStateStore.list_sessions()` và `list_sessions_by_customer()` sắp xếp sessions bằng Python theo timestamp `VN_TZ` đã parse trên cả dòng naive cũ và dòng ISO `+07:00`/`Z`.
  - `frontend/src/lib/time.ts` định dạng toàn bộ timestamp có múi giờ theo `Asia/Ho_Chi_Minh`; `TelemetryDashboardView.tsx` truyền `{ assumeUtcForNaive: true }` để chuyển đúng các dòng `telemetry_logs` UTC naive cũ sang `UTC+07:00`, trong khi chuỗi wall-clock naive ở `policy_audit_logs` không bị cộng nhầm múi giờ.

---

## 6. Nhà cung cấp LLM Ngoài & Bảo mật TLS (`Confirmed` & `Observed`)

### Nhà cung cấp Chính đã Xác nhận (`Confirmed`)
- **Provider:** CKEY.VN (`LLM_PROVIDER=openai_compatible`) qua `https://api.xah.io/v1`
- **Model:** `vantoanbk57/deepseek-v4.1-flash`
- **Intent Backend:** `INTENT_BACKEND=llm` (`LLM primary -> ML fallback -> safe human escalation`)

### Kiểm tra Cấu hình & TLS (`Observed`, đã ẩn secrets)

1. **Mặc định Cấu hình Thống nhất (`Observed`):**
   - `.env`, `.env.example`, `docker-compose.yml`, `intent_service`, `conversation_service`, `rag_service` và `document_service` đều thống nhất `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=https://api.xah.io/v1`, `OPENAI_MODEL=vantoanbk57/deepseek-v4.1-flash` và `INTENT_BACKEND=llm`.
   - `.env` cung cấp `OPENAI_API_KEY`, `OPENAI_API_KEY_BACKUP`, `OPENAI_API_KEYS` và `GEMINI_API_KEY` (giá trị cụ thể được giữ kín).
   - Khi `LLM_PROVIDER=openai_compatible`, `LLMIntentClassifier`, `LLMGenerator` và `CopilotDraftEngine` **không** âm thầm fallback sang Gemini nếu CKEY.VN không khả dụng.
   - `frontend/src/features/chat/ChatView.tsx` và `conversation_service/src/main.py` không còn hardcode `"openai-gpt-oss-20b"`.
   - *Ghi chú nhỏ còn lại (`Observed`):* `docker-compose.yml` vẫn đặt các fallback `GEMINI_MODEL` khác nhau theo từng service (`gemini-2.5-flash` so với `1.5-flash` so với `flash-lite-latest`, chỉ chạy khi `LLM_PROVIDER=gemini|auto`), và các service chạy độc lập ngoài `run_dev.py`/Compose phụ thuộc vào việc nạp biến môi trường từ tiến trình gọi (ngoại trừ `document_service` và `rag_service/src/generator.py` tự đọc `.env`).
2. **Failover & Cô lập Offline (`contracts/llm_failover.py`) (`Observed`):**
   - Keys chỉ được đọc từ biến môi trường (`OPENAI_API_KEYS`, `OPENAI_API_KEY`, `OPENAI_API_KEY_BACKUP`); không có `DEFAULT_KEYS` hardcode.
   - `DISABLE_EXTERNAL_LLM=1|true|yes` ngắt ngắn `get_available_api_keys()` trả về `[]`.
   - Thử lại qua các key khi gặp HTTP `401`, `402`, `429`, `500`, `502`, `503` hoặc lỗi kết nối.
3. **Bật Xác thực TLS Mặc định (`Observed`):**
   - Không còn `verify=False` trong `services/`, `contracts/`, `scripts/` hoặc `evaluation/`.
   - `get_tls_verify_for_requests()` và `get_tls_verify_for_httpx()` trả về `True` mặc định, và hỗ trợ tùy chọn custom CA bundle qua `LLM_CA_BUNDLE`, `REQUESTS_CA_BUNDLE` hoặc `SSL_CERT_FILE` (fail-closed bằng `FileNotFoundError` nếu file không tồn tại).
   - *Kiểm tra Online chưa thực hiện (`Pending`):* Live TLS handshake tới `https://api.xah.io/v1` **chưa** được chạy kiểm tra độc lập trong môi trường CI offline và cần xác minh ở môi trường online được cấp quyền.

---

## 7. Quy tắc Nghiệp vụ & Bất biến Kiến trúc đã Kiểm chứng (`Observed`)

1. **Ranh giới Tài chính Fail-Closed:**
   - `FINANCIAL_INTENTS = {"request_refund", "payment_issue"}` (`gateway/src/config.py`, `conversation_service/src/config.py`) luôn chặn sinh câu trả lời bằng LLM và trả `action_type="DIRECT_REFUND_FORM"` (`allow_llm=False`).
   - Runtime safety envelope (`gateway/src/guardrails.py` & `conversation_service/src/policies/safety_guard.py`) chặn các bản nháp hứa hoàn tiền/bồi thường bằng tiền trừ khi `order_data.status` nằm trong `{"REFUND_PENDING", "CANCELLED", "RETURN_APPROVED"}`.
   - Thao tác `APPROVE`/`EDIT` của nhân viên chỉ ghi nhận audit metrics; không tự động gửi tin nhắn hay thực thi giao dịch tài chính.
2. **Chốt chặn Phạm vi Intent, Fallback & Confidence:**
   - Câu hỏi ngoài phạm vi (`out_of_scope`), yêu cầu gặp người thật (`human_agent`), `unknown_query` / `unavailable_fallback`, confidence lỗi/`NaN`, hoặc confidence `< INTENT_CONFIDENCE_THRESHOLD` (mặc định `0.60`, trừ khi `DISABLE_CONFIDENCE_GUARD=true`) đều chuyển nhân viên (`ESCALATE_HUMAN`).
   - `unknown_query` / `is_in_scope=False` không bao giờ bị bỏ qua kể cả khi bật `DISABLE_CONFIDENCE_GUARD=true` hay đã có `active_intent` trước đó trong phiên.
3. **Chốt chặn Thời hạn & Chính sách bị Thay thế (`guardrails.py` & `policy_manager.py`):**
   - `policy_type="superseded"` **luôn** bị chặn/vô hiệu bất kể `is_active` hay ngày hiệu lực.
   - `is_active=False` chặn mọi loại chính sách.
   - `policy_type="temporary"` yêu cầu `effective_date` và `expiration_date` hợp lệ và chặn nếu nằm ngoài `[effective_date, expiration_date]` tính theo `get_vn_today()`.
   - `policy_type="permanent"` bỏ qua việc thiếu `expiration_date`.
4. **Phòng thủ Prompt Injection:**
   - Cơ chế phát hiện bằng regex trong `evaluate_prompt_injection()` chặn các nỗ lực jailbreak / moi system prompt ở cả tiền kiểm (`ResponsePolicyDispatcher` Case `-1`) và hậu kiểm (`evaluate_runtime_safety_envelope`) với `is_hard_fail=True`.
5. **Độ Trung thực Phản hồi & Safety Envelope 2 Nhánh (`contracts/safety.py`):**
   - `evaluate_runtime_safety_envelope()` tách bạch **Nhánh 1 — Chặn cứng (Hard Blocks)** (prompt injection, tự ý hứa hoàn tiền/voucher/can thiệp kho, bản nháp rỗng -> `allow_llm=False`, `is_hard_fail=True`, thay thế bản nháp) khỏi **Nhánh 2 — Cảnh báo Đối chiếu (Grounding Advisories)** (`evaluate_response_faithfulness()` ở `FAITHFULNESS_THRESHOLD=0.70` + đối chiếu số liệu `order_data` -> đã triển khai theo `TASK-20261204`, giữ lại bản nháp cho nhân viên kiểm tra đồng thời hiển thị rõ `violations` và 100% `ground_truth_hints`).
6. **Toàn vẹn Audit Duyệt của Con người (`telemetry_service/src/repository.py`):**
   - `APPROVE` và `EDIT` yêu cầu `final_text` khác rỗng; `update_human_action()` tính khoảng cách Levenshtein chuẩn hóa và gắn cờ nghi vấn duyệt ẩu (`detect_rubber_stamping`).

---

## 8. Trạng thái Triển khai so với Tài liệu & Contract (`Observed` & Đã đối soát)

| Mảng | Chuẩn Tài liệu / Contracts | Trạng thái Triển khai Hiện tại (`Observed`) |
| --- | --- | --- |
| **Kiến trúc UI** | `README.md` trình bày React/Vite (`frontend/`, `:5173`) là UI chính bên cạnh Streamlit legacy (`:8501`). | `frontend/` (`:5173`) là SPA React/Vite chính thức (`ADR-001`); Streamlit giữ làm legacy trong `services/ui_service/` và `docker-compose.yml` (`OD-001`). |
| **Port Conversation Service** | Docstring `services/conversation_service/src/main.py` ghi Port `8006`. | `conversation_service/src/config.py`, `docker-compose.yml` và `run_dev.py` đều chạy ở Port **`8006`** (đã khớp). |
| **Module 1 Intent Artifacts** | `README.md` & `services/intent_service/README_MODULE1.md` kỳ vọng artifacts trong `artifacts/models/intent/`. | Đã có router + baseline TF-IDF Logistic Regression (`vi`/`en`); `_load_legacy_model()` hỗ trợ fallback về `ML-model/` khi cần; `/health` trả `model_loaded`, `ml_artifacts_loaded` và `intent_backend` (`OD-002`). |
| **Timestamp DB cũ** | Quy ước thời gian dùng giờ Việt Nam (`UTC+07:00`). | Các dòng mới ghi `+07:00` tường minh, còn dòng SQLite/JSON/CSV cũ giữ nguyên không migrate (`telemetry_logs` cũ là UTC naive; `conversation_sessions` & `policy_audit_logs.json` cũ là wall-clock naive) và được dung hòa khi đọc/sắp xếp/hiển thị (`OD-008`). |
| **GatewayResponse & TS Parity** | `contracts/schemas.py` định nghĩa `GatewayResponse`, `GuardrailResult` và `IntentPredictionResponse`; `retrieval_status` gồm `SUFFICIENT, INSUFFICIENT_EVIDENCE, EMPTY_RETRIEVAL`. | **Đã đối soát (`OD-007`):** `conversation_service/src/main.py` bỏ kwargs dư `session_id`/`latency_ms` khỏi `GatewayResponse(...)` và trả `SUFFICIENT` / `INSUFFICIENT_EVIDENCE` / `EMPTY_RETRIEVAL`; `frontend/src/types/index.ts` đã có đủ `retrieval_status`, `circuit_breaker_tripped`, `is_hard_fail`, `violations` và `all_probabilities`. |
| **Signature Handover Live Chat** | `gateway/src/clients.py` (`handover_session`) và `conversation_service` `/api/v1/conversation/handover`. | **Đã đối soát (`OD-007`):** `toggle_live_chat_handover` nhận cả query params và JSON body, `handover_session` khớp cả hai (`test_handover_session_client_and_conversation_route_compatibility`). |
| **Circuit Breaker** | `services/gateway/src/circuit_breaker.py` định nghĩa `CircuitBreaker` và `GatewayResponse` có `circuit_breaker_tripped`. | **Đã đối soát (`OD-007`):** `conversation_circuit_breaker` đã đấu nối vào Gateway `/api/v1/copilot/query`, `/query_stream` và `/health`, đặt `circuit_breaker_tripped=True` khi fail-fast (`test_gateway_circuit_breaker_trips_and_fast_fails`). |
| **Retrieval Contract & Số lượng Policy** | `README.md` nêu tổng `52` / `49` policy đang hiệu lực trong `policies.json` (bên cạnh baseline `47` active của `data/retrieval_eval.json`). | `data/knowledge_base/policies.json` hiện có `52` tổng / `49` active policies (đã thêm `POL-BRAND-001`); `rag_service/src/retriever.py` lọc TF-IDF ở `> 0.05` (không áp ngưỡng `0.50` cho BM25) và fallback sang `intent_doc_map` hoặc `POL-CS-001` / `POL-ORD-001`. |

---

## 9. Giả định, Việc tiếp theo Đề xuất & Quyết định Mở (`Open Decisions`)

### Giả định & ADRs
- Các giả định chưa kiểm chứng đầy đủ, bằng chứng, tác động và kế hoạch xác minh được quản lý tập trung tại [docs/assumptions.md](../assumptions.md) (`ASM-001`..`ASM-007`).
- Các quyết định kiến trúc đã chốt được lưu tại `docs/decisions/` ([ADR-001](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md), [ADR-002](../decisions/ADR-002-intent-llm-primary-ml-fallback.md), [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md), [ADR-004](../decisions/ADR-004-tls-verification-default-enabled.md)).
- Requirements và đặc tả chi tiết nằm tại [docs/product/requirements.md](../product/requirements.md), [docs/specs/intent-classification.md](../specs/intent-classification.md) và [docs/specs/copilot-workflow.md](../specs/copilot-workflow.md).

### Các việc tiếp theo Đề xuất (`Proposed` — cần plan riêng trước khi thực thi)
1. **Triển khai Module 1 ML Artifact hoàn chỉnh (`OD-002`):** Huấn luyện/triển khai bộ trọng số Module 1 đầy đủ vào `artifacts/models/intent/` khớp runtime serving (tránh cảnh báo legacy pickle `1.6.1`) để ML fallback phủ tốt cả 16 intent song ngữ.
2. **Kiểm tra TLS Online (`OD-003`):** Kiểm chứng chuỗi chứng chỉ `https://api.xah.io/v1` trong môi trường online được cấp quyền với credentials thật (và cấu hình `LLM_CA_BUNDLE` nếu cần CA riêng).
3. **Hiệu chuẩn Guardrail & Faithfulness Parity (`OD-005` — Đã xử lý trong code):** Thống nhất `INTENT_CONFIDENCE_THRESHOLD = 0.60`, tách `is_intent_in_scope`, và dùng chung `evaluate_response_faithfulness` / numeric-grounding giữa Gateway fallback và Conversation Service qua `contracts/safety.py` (cắt ngưỡng tối ưu cho Module 1 ML thật vẫn gắn với `OD-002`).
4. **Migrate Timestamp Lịch sử (Tùy chọn, `OD-008`):** Nếu sau này cần truy vấn phân tích SQL lịch sử thống nhất, viết script migration riêng có thể hoàn tác cho các dòng cũ trong `copilot_telemetry.sqlite3`, `copilot_conversations.sqlite3`, `policy_audit_logs.json` và `continual_learning_dataset.csv`.

### Quyết định Mở (`Open Decision` — cần xác nhận từ chủ dự án)
1. **Mục tiêu UI trong Docker Compose:** Giữ `ui_service` (Streamlit) làm UI duy nhất trong `docker-compose.yml` hay containerize thêm/thay thế bằng React (`frontend/`)?
2. **Lộ trình Module 1 ML Artifacts:** Xác nhận thời điểm và bộ dữ liệu chuẩn để triển khai Module 1 artifacts đầy đủ vào `artifacts/models/intent/`.
3. **Chuỗi chứng chỉ CKEY.VN (`https://api.xah.io/v1`):** Xác nhận qua kiểm tra online xem CA gốc mặc định có xác thực sạch không hay cần `LLM_CA_BUNDLE`.
4. **Chính sách Timestamp Lịch sử:** Xác nhận giữ nguyên dữ liệu SQLite/JSON/CSV cũ không migrate (chỉ dung hòa khi đọc/sắp xếp/hiển thị) có đủ cho dài hạn hay không.
