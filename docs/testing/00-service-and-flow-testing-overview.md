# Đặc tả Kiểm thử theo Cây Thành phần Service & Luồng (`Service Tree & Flow Testing`)

> **Mục đích:** Mô tả ngắn gọn cấu trúc kiểm thử (`Testing / Verification`) của `E-commerce-Support-Copilot` theo đúng cấu tạo từng Service: **Cây thành phần bên trong mỗi Service** $\to$ **Luồng liên kết nội bộ trong Service** $\to$ **Luồng liên kết giữa các Service**.
>
> **Phân định với Evaluation:** **Testing** kiểm tra tính đúng/sai của chức năng, dữ liệu và hợp đồng hệ thống; **Evaluation** ([Trục Evaluation](../evaluation/README.md)) đo chất lượng mô hình AI/ML.

---

## 1. Cấu trúc 6 Service (Cây Thành phần & Luồng Nội bộ)

### 1.1 `gateway` (`:8000`)
* **Cây thành phần (`evaluation/testing_suite/tree_suites.py`):**
  * `routers & schemas`: `dto_contracts` (Pydantic DTO & TS interface), `rbac_router & /action` (lọc theo nhân viên, chặn `APPROVE`/`EDIT` rỗng `422`).
  * `guardrails`: `intent_guard` (ngưỡng `0.60`, `NaN`, `out_of_scope`), `financial & policy_guard` (`DIRECT_REFUND_FORM`, chặn policy hết hạn `+07:00`), `safety_envelope` (hậu kiểm hứa tiền/voucher).
  * `clients & circuit_breaker`: `circuit_breaker` (`CLOSED → OPEN → HALF_OPEN → CLOSED`), `clients & static_check` (parse mảng RAG + quét AST).
* **Luồng nội bộ (`gw.flow`):** `Nhận Request` $\to$ `CircuitBreaker` $\to$ `Guardrails` $\to$ `GatewayResponse`.

### 1.2 `conversation_service` (`:8006`)
* **Cây thành phần:**
  * `input_pipeline`: `input_classifier`, `fact_extractor` (tách `ORD-*`, SĐT, mã vận đơn), `order_matcher` (khớp đơn chính chủ).
  * `dialogue_state`: `sqlite_state_store` (SQLite WAL & hàng đợi FIFO), `tracker` (chuyển ý định), `order_context_resolver` (chặn xem đơn người khác & hỏi lại đa đơn), `query_rewriter` (thay *"đơn đó"*).
  * `memory`: `turn_buffer`, `context_summary`, `async_worker` (cập nhật SQLite chạy nền).
  * `policies`: `acknowledgement`, `response_dispatcher`, `copilot_draft_engine`, `turn_finalizer` (hậu kiểm & gắn nhãn).
* **Luồng nội bộ (`conv.flow`):** `input_pipeline` $\to$ `dialogue_state` $\to$ `policies` $\to$ `memory`.

### 1.3 `intent_service` (`:8005`)
* **Cây thành phần:**
  * `text_prep`: `preprocessing` (NFC & chữ thường), `normalizer` (khôi phục dấu tiếng Việt).
  * `classifiers`: `llm_classifier` (16+1 nhãn & khóa offline), `predictor` (nạp ML 17 nhãn + fail-closed `unknown_query`), `offline_fallback`.
  * `behavioral_checks`: `dataset & MFT`, `INV & DIR` (bất biến & cặp đổi ý).
* **Luồng nội bộ (`int.flow`):** `preprocessing` $\to$ `normalizer` $\to$ `predictor`.

### 1.4 `rag_service` (`:8002`)
* **Cây thành phần:**
  * `ingestion & indexer`: `ingestion` (`policies.json`), `indexer` (`policy_index.pkl` + chặn file hỏng).
  * `retriever & generator`: `retriever` (`bm25` + lọc hết hạn/superseded `+07:00`), `generator` (sinh nháp bám `[POL-...]` khi offline).
* **Luồng nội bộ (`rag.flow`):** `ingestion` $\to$ `indexer` $\to$ `retriever` $\to$ `generator`.

### 1.5 `document_service` (`:8004`)
* **Cây thành phần:**
  * `extraction`: `file_parser` (`.txt`, `.docx`), `policy_filter` (bóc tách ngày & danh mục offline).
  * `lifecycle & router`: `active_calculator` (`+07:00`), `policy_manager` (`CREATE`/`UPDATE`/`ROLLBACK`), `document_router` (`/policies`).
* **Luồng nội bộ (`doc.flow`):** `policy_filter` $\to$ `policy_manager` $\to$ `update & rollback`.

### 1.6 `telemetry_service` (`:8003`)
* **Cây thành phần:**
  * `database & cache`: `database` (`mock_orders.json` & SQLite WAL), `OrderLRUCache` (`put`/`get`/`invalidate`).
  * `repository & metrics`: `repository (Orders & Delay)` (duyệt hủy xóa cache & quét đơn trễ), `repository (Audit & PII)` (truy vết model & che PII CSV), `metrics` (NED, rubber-stamping, drift, shadow).
* **Luồng nội bộ (`tel.flow`):** `database & cache` $\to$ `repository` $\to$ `metrics`.

---

## 2. Luồng Liên kết Toàn Hệ thống (`sys:all`)

```mermaid
flowchart LR
    FE["Frontend (:5173)"] -->|"sys.fe_gateway"| GW["Gateway (:8000)"]
    GW <-->|"sys.gateway_conv"| CONV["Conversation (:8006)"]
    CONV <-->|"sys.conv_ai_rag"| AI["Intent (:8005) & RAG (:8002)"]
    DOC["Document (:8004)"] -->|"sys.doc_rag_sync (/sync-kb)"| RAG["RAG (:8002)"]
    CONV <-->|"sys.wal_e2e"| TEL["Telemetry (:8003)"]
    AI -->|"sys.llm_tls (TLS ADR-004)"| LLM["External LLM"]
```

* `sys.fe_gateway`: REST `/query` vs SSE `/query_stream`, ngắt kết nối không lưu nháp hỏng.
* `sys.gateway_conv`: `/health` 6/6 trung thực khi lỗi, `CircuitBreaker` ngắt mạch giữ khóa tài chính/IDOR.
* `sys.conv_ai_rag`: Chuỗi dự phòng `ADR-002`, hợp đồng `/retrieve` và nhánh fallback Gateway.
* `sys.doc_rag_sync`: HTTP ASGI thật từ Document gọi `/api/v1/rag/sync-kb` sang RAG sau tạo mới/hết hạn/rollback.
* `sys.wal_e2e`: 30 luồng đồng thời SQLite WAL (`0% database is locked`), FIFO draft queue & E2E 6 dịch vụ.
* `sys.llm_tls`: Khóa `0` outbound call khi offline (`DISABLE_EXTERNAL_LLM=true`) & TLS `verify=True` (`ADR-004`).
