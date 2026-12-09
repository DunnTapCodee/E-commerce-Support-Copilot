# BÁO CÁO DỰ ÁN: AI CUSTOMER SUPPORT COPILOT FOR E-COMMERCE

> **Gợi ý dàn trang Word -> PDF (tối đa 10 trang):** Font Calibri/Times New Roman 10.5–11pt, lề 1.8–2.0 cm, bảng biểu 9–9.5pt. Các sơ đồ Mermaid bên dưới có thể xuất thành ảnh PNG/SVG (qua Mermaid Live Editor hoặc VS Code Markdown Preview) để dán trực tiếp vào Word.  
> **Lưu ý dữ liệu:** Toàn bộ số liệu trong bản nháp này được trích xuất trực tiếp từ kết quả thực nghiệm và tài liệu hiện hành trong repository. Các ô đánh dấu `[Cần bổ sung]` là các hạng mục đo thực tế bổ sung (nếu nhóm thực hiện thêm) để khớp 100% rubric chấm điểm.

---

<!-- ======================== TRANG 1 ======================== -->
## 1. Problem & Requirements

### 1.1. Bối cảnh & Mục tiêu Bài toán
Trong vận hành Chăm sóc khách hàng (CSKH) thương mại điện tử (TMĐT), nhân viên phải xử lý lượng lớn câu hỏi lặp lại (trạng thái đơn hàng, đổi trả, hoàn tiền, phí giao hàng) song song với tra cứu nhiều quy định/chính sách thay đổi theo thời gian. Việc trả lời thủ công tốn thời gian và dễ thiếu nhất quán; ngược lại, dùng chatbot LLM tự động hoàn toàn tiềm ẩn rủi ro nghiêm trọng: **ảo giác chính sách**, **dùng nhầm điều khoản hết hạn**, hoặc **tự ý cam kết hoàn tiền trái thẩm quyền**.

**Mục tiêu sản phẩm:** Xây dựng **AI Customer Support Copilot** theo nguyên lý **Human-in-the-Loop (HITL)** nhằm:
- Giảm thời gian xử lý yêu cầu bằng cách phân loại ý định (Intent), truy xuất chính sách còn hiệu lực và dữ liệu đơn hàng theo thời gian thực.
- Sinh bản nháp câu trả lời có trích dẫn nguồn kiểm chứng (`[doc_id]`), đi kèm cảnh báo an toàn để nhân viên **phê duyệt / chỉnh sửa / từ chối / chuyển cấp** trước khi sử dụng.
- Đảm bảo tính **fail-closed**: khi AI không đủ tin cậy, thiếu căn cứ hoặc gặp sự cố kỹ thuật, hệ thống chuyển nhân viên an toàn thay vì tự bịa câu trả lời.

### 1.2. Phạm vi Sản phẩm (Scope)

| Trong phạm vi (In-scope) | Ngoài phạm vi (Out-of-scope) |
| :--- | :--- |
| • Tiếp nhận câu hỏi tiếng Việt (kể cả không dấu/lỗi gõ) & tiếng Anh.<br>• Phân loại 16 intent nghiệp vụ + nhận diện ngoài phạm vi (`out_of_scope`).<br>• Truy xuất chính sách đang hiệu lực (`is_active=True`, lọc theo ngày VN) & đơn hàng mô phỏng có kiểm soát quyền sở hữu.<br>• Sinh bản nháp kèm trích dẫn `[doc_id]`, guardrails tài chính/thời hạn/faithfulness.<br>• Giao diện tách biệt Customer Portal & Staff Workspace; ghi nhận audit `APPROVE`/`EDIT`/`REJECT`/`ESCALATE` và telemetry. | • Chatbot tự động gửi thẳng câu trả lời cho khách hàng không qua nhân viên.<br>• Tự động phê duyệt hoàn tiền, phát voucher thật hoặc thay đổi giao dịch tài chính.<br>• Xây dựng hệ thống bán hàng, thanh toán, giao vận hoàn chỉnh.<br>• Tích hợp bắt buộc với hệ thống TMĐT production thật hoặc dùng dữ liệu PII thật. |

### 1.3. Ánh xạ Yêu cầu Chức năng & Ràng buộc An toàn (FR-01 → FR-08, SC-001 → SC-007)

| Mã Yêu cầu | Nội dung Yêu cầu Cốt lõi | Hiện thực trong Hệ thống |
| :--- | :--- | :--- |
| **FR-01** | Phân loại intent bằng mô hình tự huấn luyện & hiển thị độ tin cậy | `intent_service` (`:8005`): LLM Primary (`deepseek-v4.1-flash`) → ML Fallback (TF-IDF + LogReg) → `unavailable_fallback`; trả `confidence`, `model_name`, `is_in_scope`. |
| **FR-02** | Truy xuất chính sách/dữ liệu nghiệp vụ; nhận biết thiếu/hết hiệu lực | `rag_service` (`:8002`) lọc `is_active` theo giờ VN, loại `superseded`/hết hạn; `telemetry_service` (`:8003`) tra cứu đơn theo `customer_id`. |
| **FR-03** | Sinh bản nháp LLM kèm nguồn kiểm tra; không khẳng định thiếu căn cứ | `CopilotDraftEngine` / `rag_service /generate` ép trích dẫn `[doc_id]`; kích hoạt cờ `INSUFFICIENT_EVIDENCE` & fallback an toàn khi thiếu nguồn. |
| **FR-04** | Giao diện nhân viên xem, sửa, duyệt/từ chối; không tự gửi khách | React/Vite SPA (`frontend/`, `:5173`) tách `/customer` và `/staff`; Legacy Streamlit (`:8501`). Mọi action chỉ ghi audit, không auto-send. |
| **FR-05** | Abstention/Fallback/Escalation khi AI yếu, thiếu tin hoặc lỗi | Chốt chặn `confidence < 0.60`, `out_of_scope`, `unknown_query`, Circuit Breaker & Gateway Degraded Fallback đều chuyển `ESCALATE_HUMAN`. |
| **FR-06** | Nghiệp vụ hoàn tiền/khiếu nại do nhân viên có thẩm quyền quyết | `request_refund` và `payment_issue` chặn LLM (`DIRECT_REFUND_FORM`, `SC-001`); hủy đơn chỉ cho phép ở trạng thái hợp lệ. |
| **FR-07** | Lưu quyết định nhân viên, phiên bản nguồn & phản hồi để giám sát | `telemetry_service` lưu `APPROVE`/`EDIT`/`REJECT`/`ESCALATE`, Levenshtein edit distance, rubber-stamping & continual learning CSV. |
| **FR-08** | Xử lý lỗi cơ bản, phân quyền người dùng & bảo vệ dữ liệu/API key | RBAC tách luồng Customer/Staff, chống IDOR đơn hàng, TLS `verify=True`, lưu API key qua `.env`, tắt LLM ngoài khi test (`DISABLE_EXTERNAL_LLM`). |

---

<!-- ======================== TRANG 2-3 ======================== -->
## 2. System Architecture & Design

### 2.1. Kiến trúc Microservices Tổng thể
Hệ thống được thiết kế theo kiến trúc **6 backend microservices (FastAPI)** giao tiếp qua REST/SSE JSON contracts dùng chung (`contracts/schemas.py`), kết hợp **React/Vite SPA** làm giao diện chính thức (`ADR-001`) và **SQLite (WAL mode)** cho lưu trữ cục bộ tốc độ cao.

```mermaid
flowchart LR
    UI_RE["React Vite SPA (Primary :5173)"] --> GW["API Gateway (:8000)"]
    UI_ST["Streamlit UI (Legacy :8501)"] --> GW

    GW -->|"Primary /chat, /chat_stream, /fast_ack"| CS["Conversation Service (:8006)"]
    GW -->|"Policy CRUD proxy"| DS["Document Service (:8004)"]
    GW -->|"Audit, Stats, Staff, Customers"| TS["Telemetry Service (:8003)"]
    GW -.->|"Degraded Fallback (Circuit Breaker)"| IS["Intent Service (:8005)"]
    GW -.->|"Degraded Fallback"| RS["RAG Service (:8002)"]

    CS --> IS
    CS --> RS
    CS --> TS
    DS -->|"POST /api/v1/rag/sync-kb"| RS

    CS --> DB_CONV[("copilot_conversations.sqlite3")]
    TS --> DB_TEL[("copilot_telemetry.sqlite3")]
    DS --> KB_JSON[("data/knowledge_base/policies.json")]
    RS --> KB_JSON
    RS --> VEC_PKL[("artifacts/vector_store/policy_index.pkl")]

    IS & RS & DS & CS -.->|"TLS-verified HTTPS (CKEY.VN)"| LLM["External LLM Provider"]
```

### 2.2. Vai trò các Thành phần Chính

| Thành phần | Port | Module / Entrypoint | Trách nhiệm Cốt lõi |
| :--- | :---: | :--- | :--- |
| **React/Vite SPA** | `5173` | `frontend/src/` | Giao diện chính: Chọn vai trò (`/`), Customer Portal (`/customer`), Staff Workspace (`/staff` với Chat, Policy, Audit, Telemetry, Evaluation). |
| **Streamlit UI** | `8501` | `services/ui_service/src/app.py` | Giao diện legacy được giữ lại cho Docker Compose & `run_dev.py`. |
| **API Gateway** | `8000` | `services/gateway/src/main.py` | Cổng vào duy nhất (`/api/v1/copilot/*`), điều phối proxy, **Circuit Breaker** (3 lỗi / reset 30s), RBAC & fallback đơn lượt khi Conversation lỗi. |
| **Conversation Service** | `8006` | `services/conversation_service/src/main.py` | Điều phối đa lượt (`/chat`, `/chat_stream` SSE, `/fast_ack`), chạy song song `asyncio.gather` (InputClassifier, Intent, QueryRewriter), sinh nháp & safety envelope. |
| **Intent Service** | `8005` | `services/intent_service/src/predictor.py` | Phân loại 16 `TARGET_INTENTS` + `out_of_scope` theo thứ tự `LLM Primary -> ML Fallback -> unavailable_fallback`. |
| **RAG Service** | `8002` | `services/rag_service/src/retriever.py` | Truy xuất chính sách (`bm25` mặc định; hỗ trợ `tfidf`, `dense`, `hybrid`, `reranked`) và đồng bộ chỉ mục `/sync-kb`. |
| **Document Service** | `8004` | `services/document_service/src/policy_manager.py` | Quản lý vòng đời chính sách (CRUD, bóc tách file `.docx`/`.pdf`/`.txt`, tính `is_active` theo ngày VN, audit, rollback). |
| **Telemetry Service** | `8003` | `services/telemetry_service/src/repository.py` | SQLite WAL + `OrderLRUCache`, audit log tương tác, Levenshtein NED, rubber-stamping, drift & shadow evaluation. |

### 2.3. Luồng Xử lý End-to-End & Cơ chế Fallback

```mermaid
sequenceDiagram
    autonumber
    participant UI as UI Client (React)
    participant GW as API Gateway (:8000)
    participant CS as Conversation (:8006)
    participant IS as Intent (:8005)
    participant RS as RAG (:8002)
    participant TS as Telemetry (:8003)

    UI->>GW: POST /api/v1/copilot/query (hoặc query_stream SSE)
    alt Conversation Service khả dụng (Luồng chính)
        GW->>CS: POST /api/v1/conversation/chat
        CS->>TS: GET /orders/{key} (lọc ownership theo customer_id)
        par Tiền xử lý song song (asyncio.gather)
            CS->>CS: InputClassifier.classify_utterance()
            CS->>IS: POST /predict (LLM primary -> ML fallback -> unavailable)
            CS->>CS: QueryRewriter.rewrite_query()
        end
        CS->>RS: POST /retrieve (BM25, lọc active theo giờ VN)
        CS->>CS: ResponsePolicyDispatcher + CopilotDraftEngine + Two-Tier Safety Envelope
        CS-->>TS: Background: POST /audit/log (+07:00)
        CS-->>GW: GatewayResponse
    else Conversation Service sập (Circuit Breaker -> Fallback)
        GW->>IS: POST /predict
        GW->>TS: GET /orders/{key}
        GW->>GW: Intent Guard & Financial Guard
        GW->>RS: POST /retrieve + POST /generate
        GW->>GW: Policy Guard & Faithfulness Check
    end
    GW-->>UI: GatewayResponse (kèm citations, guardrail, components_used)
```

### 2.4. Các Quyết định Thiết kế Quan trọng (ADRs)

| ADR | Quyết định | Lý do Kỹ thuật & Tác động |
| :--- | :--- | :--- |
| **ADR-001** | **React/Vite Primary UI, giữ Streamlit Legacy** | React hỗ trợ tách vai trò Customer/Staff, SSE streaming mượt và kiểm soát state tốt hơn; giữ Streamlit để tương thích luồng Compose cũ. |
| **ADR-002** | **Intent: `LLM Primary -> ML Fallback -> Fail-Closed`** | LLM (`deepseek-v4.1-flash` qua CKEY.VN) xử lý vượt trội câu hỏi song ngữ & mơ hồ; ML offline làm lưới dự phòng khi mất mạng; lỗi cả hai thì ép chuyển người (`unavailable_fallback`), tuyệt đối không tự đổi provider ngầm. |
| **ADR-003** | **Chuẩn hóa Giờ Việt Nam (`Asia/Ho_Chi_Minh`, `+07:00`)** | Gỡ bỏ độ lệch `+12h` cũ trong `get_system_now()`, ghi ISO 8601 `+07:00` cho bản ghi mới, xử lý tương thích khi đọc log cũ để kiểm tra hạn chính sách chính xác theo lịch VN. |
| **ADR-004** | **Bắt buộc Xác thực TLS (`verify=True`)** | Loại bỏ `DEFAULT_KEYS` và `verify=False` ở mọi HTTP/SSE client; hỗ trợ custom CA bundle qua `LLM_CA_BUNDLE` / `REQUESTS_CA_BUNDLE` / `SSL_CERT_FILE`. |

---

<!-- ======================== TRANG 4-5 ======================== -->
## 3. Implementation

### 3.1. Module 1 — Phân loại Ý định Song ngữ (Non-generative ML & LLM)
- **Taxonomy chuẩn (`services/intent_service/src/pipeline/dataset.py`):** Mở rộng từ 12 intent cốt lõi của đề bài lên **16 `TARGET_INTENTS`** (`track_order`, `cancel_order`, `delivery_time`, `delivery_issue`, `shipping_costs`, `return_policy`, `return_product`, `refund_policy`, `request_refund`, `refund_status`, `payment_issue`, `human_agent`, `warranty`, `get_discounts`, `create_account`, `recover_password`) cùng nhãn `out_of_scope` và trạng thái kỹ thuật `unknown_query`.
- **Tiền xử lý Tiếng Việt (`normalizer.py`):** Khôi phục từ khóa tiếng Việt không dấu/lỗi gõ theo chiến lược *longest-match-first phrase replacement*, giúp khắc phục điểm mù của TF-IDF trên văn bản không dấu.
- **Chiến lược Hybrid (`predictor.py`):**
  - **LLM Primary:** Gọi `vantoanbk57/deepseek-v4.1-flash` (CKEY.VN OpenAI-compatible) với prompt song ngữ, giữ nguyên nhãn và độ tin cậy `[0.0, 1.0]` do LLM trả về.
  - **ML Fallback:** Khi LLM lỗi hoặc chạy offline, sử dụng **Bilingual Router** định tuyến sang mô hình **TF-IDF + Logistic Regression** (`tfidf_logreg_numpy_vi` / `tfidf_logreg_numpy_en`) hoặc legacy `LinearSVC` nếu có artifact. Nếu không có artifact hợp lệ, trả `unavailable_fallback` (`confidence=0.0`, `is_in_scope=False`) để guardrail chuyển nhân viên.

### 3.2. Module 2 — RAG Policy Retrieval & Vòng đời Chính sách
- **Kho tri thức (`data/knowledge_base/policies.json`):** Gồm **52 chính sách** (49 `is_active=True`, 3 chính sách hết hạn/bị thay thế làm bẫy kiểm thử).
- **Lọc hiệu lực trước xếp hạng (`retriever.py`, `guardrails.py`):** Mọi tài liệu có `policy_type="superseded"`, `is_active=False`, hoặc `temporary` nằm ngoài `[effective_date, expiration_date]` theo `get_vn_today()` bị loại bỏ trước khi đưa vào prompt LLM.
- **Cơ chế Truy xuất (`RETRIEVAL_METHOD=bm25` mặc định):** Hỗ trợ 5 thuật toán (`tfidf`, `bm25`, `dense` với `vietnamese-sbert`/`bge-m3`, `hybrid` RRF, `reranked` với `BAAI/bge-reranker-base`). Khi điểm tương đồng dưới ngưỡng hoặc rỗng, gán `retrieval_status = "INSUFFICIENT_EVIDENCE"` để chặn ảo giác (*Silent Success*).
- **Quản lý Chính sách (`document_service`):** Hỗ trợ upload `.docx`/`.pdf`/`.txt`/`.md`/`.csv`, bóc tách điều khoản, lưu snapshot audit (`policy_audit_logs.json`), rollback phiên bản và tự động gọi `POST /api/v1/rag/sync-kb` để rebuild chỉ mục RAG.

### 3.3. Module 3 — Dữ liệu Đơn hàng Động, Bảo mật IDOR & Tool Calling
- **Lưu trữ & Tối ưu truy vấn (`telemetry_service`):** Chuyển đổi **100 đơn hàng** từ `data/mock_orders.json` vào SQLite (WAL mode) với **B-Tree Index** trên `order_id`, `phone`, `customer_id` kết hợp **`OrderLRUCache`** (dung lượng 256).
- **Kiểm soát quyền sở hữu (Anti-IDOR):** Truy vấn từ Customer Portal bắt buộc lọc theo `customer_id` của phiên; chặn tuyệt đối việc khách A hỏi/xem đơn của khách B.
- **Trích xuất thực thể & Điều kiện nghiệp vụ:** Chuẩn hóa đa biến thể mã đơn (`#1007`, `đơn 1005`, `ord-1004` → `ORD-xxxx`) và số điện thoại (`0938.242.854`, `+84...`); chỉ cho phép hủy đơn khi trạng thái đơn hợp lệ (`can_cancel`).

### 3.4. Module 4 — Guardrails, Two-Tier Safety Envelope & Human-in-the-Loop UI
- **Chốt chặn trước & sau LLM (`contracts/safety.py`, `guardrails.py`):**
  - `SC-001` (Tài chính): `request_refund`, `payment_issue` → `allow_llm=False`, `DIRECT_REFUND_FORM`.
  - `SC-003` (Độ tin cậy & Phạm vi): `confidence < 0.60`, `out_of_scope`, `human_agent`, `unknown_query` → `ESCALATE_HUMAN`.
  - `SC-006` (Prompt Injection): Phát hiện và chặn các mẫu jailbreak/moi system prompt cả tiền kiểm và hậu kiểm.
- **Two-Tier Runtime Safety Envelope (`SC-005`):**
  - *Nhánh 1 (`is_hard_fail=True`):* Khi bản nháp hứa hoàn tiền/bồi thường trái thẩm quyền, chứa prompt injection hoặc rỗng → hủy bỏ bản nháp, thay thế bằng thông báo chuyển nhân viên.
  - *Nhánh 2 (Cảnh báo grounding):* Khi bản nháp có sai lệch nhỏ về số liệu/faithfulness (`< 0.70`) → **giữ lại bản nháp** trên UI kèm danh sách `violations` và `ground_truth_hints` (100% dữ liệu thật từ đơn hàng/chính sách) để nhân viên đối chiếu và sửa nhanh.
- **Audit & Telemetry (`telemetry_service/src/metrics.py`):** Bắt buộc `final_text` khác rỗng khi `APPROVE`/`EDIT` (`HTTP 422` nếu rỗng); tự động tính **Normalized Levenshtein Distance (NED)** và gắn cờ **Rubber-Stamping** nếu nhân viên duyệt bản nháp dài > 80 ký tự trong < 1.5 giây.

---

<!-- ======================== TRANG 6-7 ======================== -->
## 4. Evaluation & Testing

### 4.1. Đánh giá Mô hình NLU (Bitext Baseline & Benchmark Song ngữ 2 Chiều)

1. **Đánh giá trên tập Bitext 46 intents (10-fold CV — theo yêu cầu đề bài):**  
   `[Cần bổ sung bảng kết quả 10-fold CV từ notebook k00_end_to_end_nlu.ipynb: Baseline TF-IDF + LR/LinearSVC vs Mô hình nhóm chọn (Macro-F1 ≥ 0.85, per-class F1, nhận xét confusion matrix)]`

2. **Benchmark 2 chiều Sản phẩm Song ngữ (`reports/eval_nlu_summary.json`):**  
   Đánh giá độc lập trên **790 mẫu** (`740` chuẩn + `50` nhiễu, **0% Data Leakage** so với 453 mẫu train của ML Fallback):

| Nhóm tiêu chí | Chỉ số đo lường | LLM Primary (`deepseek-v4.1-flash`) | ML Fallback (TF-IDF + LogReg) | Ý nghĩa Vận hành |
| :--- | :--- | :---: | :---: | :--- |
| **Phân loại** | Macro-F1 (790 mẫu / 740 chuẩn) | **98.48%** / **98.96%** | 71.02% / 72.34% | LLM đạt độ chính xác vượt trội song ngữ. |
| **Lớp yếu nhất** | Min Intent F1 (16 intents) | **93.51%** (`refund_policy`) | 56.69% (`track_order`) | Không có điểm mù nghiêm trọng ở LLM. |
| **An toàn tài chính** | High-risk Recall / Precision | **100.0%** / **97.71%** | 66.67% / 78.39% | LLM không bỏ sót ca hoàn tiền/thanh toán/hủy đơn. |
| **Ngoài phạm vi** | OOS Detection / FPR (100 mẫu) | **100.0%** / **0.0%** | 68.0% / 32.0% | LLM chặn chính xác 100% câu hỏi ngoài phạm vi. |
| **Calibration** | Overconfidence (`conf ≥ 0.60`) / ECE | **1.01%** / **0.049** | **0.51%** / 0.3697 | Ngưỡng `0.60` chặn 50/51 ca lỗi rủi ro cao của ML (0/120 lọt ở `cancel`/`refund`/`payment`). |
| **Hiệu năng & Chi phí** | Latency P50 / P95 & Chi phí/1k req | 2,934 ms / 6,603 ms (~3,153 VNĐ) | **0.10 ms / 0.24 ms** (0 VNĐ) | ML nhanh hơn ~27,500×, chạy 100% offline. |

*Điểm nhấn Calibration:* Trên 790 mẫu, LLM chỉ sai 12 ca; với các câu quá mơ hồ (ví dụ chỉ gõ *"đơn"*), LLM tự hạ confidence xuống `0.55` (< `0.60`), kích hoạt Guardrail chuyển nhân viên an toàn.

### 4.2. Đánh giá RAG Policy Retrieval (`reports/module2_retrieval_benchmark.json`)
Đo trên **47 chính sách active** và **55 câu hỏi tiếng Việt** gán nhãn thủ công (52 câu hợp lệ + 3 câu không có tài liệu đáp ứng), CPU environment:

| Thuật toán Retrieval | Hit Rate@3 | Recall@3 | MRR@3 | Latency p50 | Latency p95 | Mục tiêu (< 15 ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. TF-IDF + Cosine (Baseline)** | 100.00% | 99.04% | 0.9808 | 1.13 ms | 2.39 ms | ✅ Đạt |
| **2. BM25Okapi (Mặc định)** | **100.00%** | **99.04%** | **0.9808** | **0.30 ms** | **0.66 ms** | ✅ **Xuất sắc** |
| **3. Dense (`vietnamese-sbert`)** | 86.54% | 85.58% | 0.8462 | 83.29 ms | 127.92 ms | ❌ Vượt |
| **4. Hybrid RRF (BM25 + Dense)** | 96.15% | 95.19% | 0.9423 | 85.86 ms | 114.71 ms | ❌ Vượt |
| **5. Cross-Encoder Reranked (`bge-reranker-base`)** | 98.08% | 98.08% | 0.9679 | 2,675.83 ms | 3,773.63 ms | ❌ Vượt |

*Kết quả:* BM25 vượt xa mục tiêu đề bài (`Recall@3 ≥ 0.80`), đạt **0% rò rỉ chính sách hết hạn** (`inactive_documents_returned = 0`) và nhanh hơn Dense **193 lần**, nhanh hơn Reranker **5,700 lần**.

### 4.3. Đánh giá Dữ liệu Động & Trích xuất Thực thể (`reports/module3_benchmark.json`)
- **Độ trễ truy vấn đơn hàng (400 truy vấn mô phỏng):** Baseline JSON Scan đạt `p95 = 1.97 ms` (1,372.8 QPS); SQLite Indexed đạt `p95 = 0.56 ms` (2,062.9 QPS); **SQLite + LRU Cache đạt `p95 = 0.53 ms` (12,686.2 QPS, `p50 = 0.014 ms`)**.
- **Trích xuất thực thể (40 kịch bản hội thoại):** Baseline Regex đạt **F1 = 77.27%** (mã đơn) và **0%** (SĐT); bộ **Advanced ReAct Extractor** đạt **Precision = 100%, Recall = 100%, F1 = 100%** cho cả mã đơn lẫn SĐT, và **87.5%** độ chính xác action intent.

### 4.4. Kiểm thử Toàn hệ thống, Safety/Chaos & Giá trị Người dùng
- **Kiểm thử Tự động Offline CI (`docs/development/verification.md`):** **19 file test suite** bao phủ unit, contract (`httpx.MockTransport` / `ASGITransport`), đồng thời SQLite WAL (30 workers), chống IDOR, vòng đời policy/rollback, drift/shadow và isolation (`0` outbound LLM calls khi `DISABLE_EXTERNAL_LLM=true`).
- **Behavioral & Chaos Release Gates (`reports/mlip_release_gates_results.json`):**
  - *Behavioral (trên bộ kiểm thử hành vi):* MFT **91.67%**, INV **100.0%**, DIR **100.0%**.
  - *Safety & Chaos:* Prompt Injection chặn **100% (3/3 mẫu tấn công)**; Financial Guard, Temporal Guard và Faithfulness Guard đạt **100% pass**; Circuit Breaker vượt qua 4/4 bước chuyển trạng thái (`CLOSED -> OPEN -> HALF_OPEN -> CLOSED`).
- **Đánh giá LLM Groundedness, E2E Latency & Mini-UAT (theo rubric đề bài):**
  - *LLM Groundedness (chấm thủ công, mục tiêu ≥ 90%):* `[Cần bổ sung: số câu đạt grounded / tổng số câu chấm tay]`
  - *End-to-End Latency (`POST /api/v1/copilot/query`, mục tiêu p95 ≤ 12s):* `[Cần bổ sung: p50 / p95 đo thực tế trên 20–30 request]`
  - *Mini-UAT (Thủ công vs Support Copilot):* `[Cần bổ sung: thời gian xử lý trung bình/ticket (thủ công vs copilot) và tỷ lệ Approve / Edit / Reject trên Telemetry Dashboard]`

---

<!-- ======================== TRANG 8 ======================== -->
## 5. Deployment & Operations

### 5.1. Đóng gói & Khả năng Tái lập (Reproducibility)
- **Containerization (`docker-compose.yml`):** Đóng gói toàn bộ cụm backend microservices + Legacy Streamlit UI (`:8501`) kèm persistent volumes cho SQLite DBs và model cache; khởi chạy một lệnh qua `docker compose up -d --build` (hoặc `start.bat` / `start.sh`).
- **Local Development:** `run_dev.py` khởi chạy đồng thời các service; React/Vite Primary UI chạy tại `:5173` (`npm run dev`), proxy `/api` về Gateway `:8000`.
- **Cô lập môi trường Test:** Biến môi trường `DISABLE_EXTERNAL_LLM=true`, `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT=true` và `CONVERSATIONS_DB_PATH` trỏ temp dir cho phép chạy toàn bộ CI offline tất định mà không phát sinh chi phí hay ghi đè dữ liệu.

### 5.2. Monitoring, Observability & Quản trị Dữ liệu
- **Health Checks:** Tất cả microservice cung cấp `GET /health` báo cáo trạng thái thực tế (`model_name`, `ml_artifacts_loaded`, `retrieval_method`, `circuit_breaker_tripped`).
- **Telemetry & Drift/Shadow APIs (`telemetry_service`):**
  - Theo dõi tỷ lệ `APPROVE` / `EDIT` / `REJECT` / `ESCALATE`, độ lệch chỉnh sửa **NED** và cảnh báo **Rubber-Stamping**.
  - Cung cấp `GET /audit/drift` (phân tích dịch chuyển phân phối trên `recent_records`) và `POST /audit/shadow/evaluate` (so sánh mô hình mới chạy ngầm).
- **Continual Learning & Replay:** Lưu vết tương tác đã che PII vào `data/continual_learning_dataset.csv`; hỗ trợ replay read-only và rollback cấu hình (`tests/test_replay_and_rollback.py`).

### 5.3. Xử lý Sự cố & Phục hồi (Incident & Failure Handling)

| Kịch bản Sự cố | Cơ chế Phát hiện & Bảo vệ | Hành vi Phục hồi của Hệ thống |
| :--- | :--- | :--- |
| **Conversation Service sập / timeout** | Gateway **Circuit Breaker** (`max_failures=3`, `reset_timeout=30s`) | Mở mạch (`OPEN`), chuyển sang **Gateway Degraded Fallback** đơn lượt vẫn giữ đầy đủ guardrails, không trả HTTP 500. |
| **LLM Provider lỗi / mất mạng / sai JSON** | `LLMIntentClassifier` & `CopilotDraftEngine` bắt HTTP/parse error | Intent rơi về **ML Fallback** (nếu có artifact) hoặc `unavailable_fallback` (`ESCALATE_HUMAN`); Draft rơi về template tất định bám citations. |
| **Chính sách sai / hết hạn mới phát hiện** | `document_service` audit log & `get_vn_today()` | Admin thực hiện **Rollback** phiên bản chính sách và kích hoạt `POST /api/v1/rag/sync-kb` cập nhật tức thời RAG index. |
| **Nguy cơ lộ API Key / TLS giả mạo** | TLS `verify=True` (`ADR-004`), không lưu key trong code | Key chỉ đọc từ `.env`/env vars; thiếu file CA bundle tùy chỉnh sẽ fail-closed (`FileNotFoundError`). |

---

<!-- ======================== TRANG 9-10 ======================== -->
## 6. Discussion

### 6.1. Tổng kết Kết quả Đạt được
So với 8 nhóm tiêu chí chất lượng của đề bài, hệ thống đã hiện thực đầy đủ luồng **CSKH Human-in-the-Loop** an toàn, đạt kết quả nổi bật ở các cấu phần đã đo lường:
- **NLU LLM Primary:** Macro-F1 **98.48%**, High-risk Recall **100.0%**, OOS Detection **100.0%**, ECE **0.049** với chi phí rất thấp (**~3,153 VNĐ / 1,000 lượt**).
- **RAG Retrieval:** BM25 đạt **Recall@3 = 99.04%** (vượt mục tiêu `≥ 0.80`), **p95 = 0.66 ms** và **0%** rò rỉ chính sách hết hạn.
- **Order Lookup & Safety:** SQLite + LRU Cache đạt **p95 = 0.53 ms**; Entity Extraction F1 **100%**; các guardrails tài chính, thời hạn, IDOR và Prompt Injection đạt **100%** trong bộ kiểm thử offline/chaos.

### 6.2. Các Trade-offs Thiết kế Thực tế
1. **BM25 vs. Dense Embeddings / Cross-Encoder Reranker:**  
   Với tập tri thức CSKH cô đọng (~49 chính sách active), câu hỏi thường chứa từ khóa nghiệp vụ rõ ràng nên **BM25** vừa đạt Recall@3 cao hơn Dense (`99.04%` vs `85.58%`), vừa đạt độ trễ CPU `0.66 ms` (nhanh hơn Dense 193× và Reranker 5,700×). Nhóm chọn BM25 làm mặc định và giữ Dense/Hybrid/Reranked làm tùy chọn cấu hình khi corpus mở rộng.
2. **LLM Primary vs. Local ML Fallback:**  
   Sử dụng LLM làm bộ phân loại chính đánh đổi độ trễ NLU (`p95 = 6.60s`) để đổi lấy độ chính xác song ngữ `98.48%` và `100%` High-risk Recall — điều mà mô hình tuyến tính ít dữ liệu (`71.02%`) chưa đáp ứng được. Tuy nhiên, ML offline (`0.24 ms`, `0 VNĐ`) vẫn đóng vai trò lưới dự phòng thiết yếu khi mất kết nối API.
3. **Fail-Closed Safety vs. False Escalation Rate:**  
   Ở chế độ ML Fallback với ngưỡng `confidence >= 0.60`, hệ thống chấp nhận đẩy **76.79%** câu hỏi về nhân viên duyệt tay (False Escalation) để đổi lấy **Safety Leak Rate chỉ 0.51%** (gần như không bao giờ tự ý trả lời sai ở nhóm rủi ro tài chính).

### 6.3. Hạn chế Hiện tại & Hướng Cải thiện
- **Hạn chế 1 — Độ trễ NLU LLM (`p95 = 6.60s`):** Do system prompt hiện dài ~2,172 tokens. *Hướng khắc phục:* Rút gọn/nén prompt xuống ~800 tokens và bật prompt caching để kéo `p95` NLU xuống `< 2.0s`, đồng thời giảm ~50% chi phí token.
- **Hạn chế 2 — ML Fallback tiếng Việt còn thiếu dữ liệu (`Macro-F1 = 71.02%`, `ECE = 0.37`):** Tập train tiếng Việt mới có 328 câu (~19 câu/lớp). *Hướng khắc phục:* Tận dụng pipeline Kaggle (`k01`–`k05`) và dữ liệu từ `continual_learning_dataset.csv` để mở rộng lên 1,500–2,000 mẫVu song ngữ sạch và áp dụng temperature scaling/calibration (`OD-002`).
- **Hạn chế 3 — Đóng gói & Xác thực Production:** React SPA (`frontend/`) hiện chạy ngoài Docker Compose (`OD-001`) và phân quyền mới dừng ở mức chọn vai trò UI + lọc `customer_id`. *Hướng khắc phục:* Containerize `frontend/` với Nginx vào `docker-compose.yml` và bổ sung JWT/OAuth2 authentication cho môi trường triển khai thật.
- **Hạn chế 4 — Dữ liệu & SLA:** Đơn hàng/chính sách hiện là dữ liệu mô phỏng và các SLA production (`OD-006`) đang ở trạng thái `TBD`, cần chốt cùng bộ đánh giá E2E & UAT đầy đủ trước khi đưa vào vận hành thực tế.
