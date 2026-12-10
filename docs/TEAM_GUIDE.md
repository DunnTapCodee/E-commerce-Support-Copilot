# Hướng dẫn Đọc & Hiểu Toàn Bộ Dự Án (Dành cho Thành viên Nhóm)

> **Mục tiêu tài liệu này:** Giúp mọi thành viên trong nhóm — dù phụ trách UI, Backend, AI/ML hay Kiểm thử & Báo cáo — **nắm trọn bản chất toàn bộ hệ thống trong ~20 phút** mà không cần đọc sâu vào từng dòng code.
> Tài liệu đi theo lộ trình **5 chặng từ ngoài vào trong**, gắn thẳng với giao diện thực tế để đọc đến đâu bạn có thể bấm kiểm chứng ngay đến đó.

---

## Chặng 1 — Bức tranh 3 phút & Trải nghiệm thử (5 phút)

### 1.1 Dự án này giải quyết bài toán gì?
- Đây là **AI Copilot hỗ trợ nhân viên CSKH thương mại điện tử** (song ngữ Việt–Anh), không phải chatbot tự ý trả lời khách hàng.
- **Nguyên tắc cốt lõi (Human-in-the-Loop):**
  - Khách hàng nhắn tin → Hệ thống tự đọc đơn hàng, tra cứu chính sách còn hiệu lực, kiểm tra an toàn và **soạn sẵn bản nháp**.
  - **Nhân viên CSKH là người xem, sửa và bấm duyệt gửi** — đảm bảo không bao giờ tự hứa sai tiền, hoàn tiền vượt thẩm quyền hay viện dẫn quy định đã hết hạn.

### 1.2 Thử chạy thực tế trong 2 phút
1. Khởi chạy hệ thống bằng `./start.bat` (Windows) hoặc `docker compose up -d --build`.
2. Mở [http://localhost:5173](http://localhost:5173) (màn hình chọn vai trò `/`):
   - **Tab 1 — Mở cổng Khách hàng (`/customer`):** Chọn khách `demo-customer` (*Bùi Thị An*, có đơn mẫu `ORD-1001` đang `Shipping`), gửi thử câu: *"Đơn ORD-1001 của tôi đang ở đâu?"*. Bạn sẽ thấy khách nhận ngay 1 câu chờ chuẩn duy nhất.
   - **Tab 2 — Mở cổng Nhân viên (`/staff`):** Vào mục **Hỗ trợ & Copilot**:
     - Bên trái: danh sách khách (khách vừa hỏi tự đẩy lên đầu).
     - Giữa: khung chat đồng bộ 2 chiều với cổng Khách hàng.
     - Bên phải: **Bản nháp Đề xuất** (gắn mã `[POL-xxx]` bấm xem được ngay), **Phân tích Thông minh** (kèm nút 👍/👎 đánh giá Intent) và thông tin **Đơn hàng**.
     - Bấm **Duyệt & Gửi Khách Hàng** để hoàn tất một vòng khép kín.

---

## Chặng 2 — Theo chân 1 tin nhắn đi xuyên suốt 6 Services (5 phút)

Thay vì học từng thư mục rời rạc, hãy hình dung **một câu hỏi của khách hàng** chạy qua đúng dây chuyền 6 trạm dưới đây:

```mermaid
flowchart LR
    UI["React UI (:5173)\n/customer & /staff"] --> GW["1. API Gateway (:8000)\nLễ tân & Cầu dao bảo vệ"]
    GW --> CS["2. Conversation Service (:8006)\nNhạc trưởng điều phối"]

    CS --> IS["3. Intent Service (:8005)\nPhân loại ý định"]
    CS --> RS["4. RAG Service (:8002)\nTìm chính sách liên quan"]
    CS --> TS["6. Telemetry Service (:8003)\nĐơn hàng & Nhật ký"]

    DS["5. Document Service (:8004)\nQuản lý Chính sách"] -->|"Sửa policy → Đồng bộ lại index"| RS

    CS --> DB1[("copilot_conversations.sqlite3\nLịch sử chat & Hàng đợi nháp")]
    CS --> CSV[("continual_learning_correct.csv / incorrect.csv\nDữ liệu học liên tục từ nút 👍 / 👎")]
    TS --> DB2[("copilot_telemetry.sqlite3\nĐơn hàng, Audit log, Metrics")]
    DS --> KB[("data/knowledge_base/*.json\nKho chính sách")]
    RS --> KB
```

### Bảng tóm tắt 6 Services + Bộ khuôn chung (`contracts/`)

| Thành phần | Ví von dễ hiểu | Nhiệm vụ thật sự | Nếu service này gặp sự cố? |
| :--- | :--- | :--- | :--- |
| **Gateway (`:8000`)** | **Lễ tân & Cầu dao tổng** | Điểm vào duy nhất từ UI; điều phối request; chứa chốt chặn Guardrail và **Circuit Breaker**. | Tự bật nhánh **Gateway Fallback** trả nháp an toàn cho nhân viên xử lý tay. |
| **Conversation (`:8006`)** | **Nhạc trưởng điều phối** | Nhớ lịch sử hội thoại, hiểu ngữ cảnh câu trước, gọi song song Intent + RAG + Đơn hàng rồi tổng hợp nháp. | Gateway tự ngắt mạch sau 3 lần lỗi để không làm treo màn hình CSKH. |
| **Intent (`:8005`)** | **Người phân loại yêu cầu** | Đoán khách muốn gì (hỏi giao hàng, đổi trả, hoàn tiền, khiếu nại, ngoài phạm vi...). | Tự hạ tầng sang model **ML nội bộ**, nếu cả ML tắt thì chuyển nhân viên an toàn. |
| **RAG (`:8002`)** | **Thủ thư tra sổ quy định** | Đọc kho chính sách đã đánh chỉ mục (mặc định **BM25**), tìm ra các điều khoản khớp nhất với câu hỏi. | Rút fallback câu trả lời theo chính sách an toàn hoặc báo nhân viên kiểm tra thủ công. |
| **Document (`:8004`)** | **Quản lý kho quy định** | Thêm/sửa/ẩn chính sách, lọc văn bản thô, tự tính ngày hết hạn theo giờ VN, đồng bộ sang RAG khi sửa. | Đọc từ snapshot/fallback nội bộ và cảnh báo trên UI giám sát. |
| **Telemetry (`:8003`)** | **Sổ nhật ký & Kho đơn** | Lưu đơn hàng (có LRU Cache cho nhanh), lưu lịch sử duyệt/sửa nháp, đo độ trễ, ghi CSV khi bấm 👍. | Trả dữ liệu đơn dự phòng/cache và báo trạng thái suy giảm để không mất phiên chat. |
| **`contracts/`** | **Bộ quy chuẩn chung** | Định nghĩa khuôn dữ liệu dùng chung (Pydantic), chuẩn giờ VN (`UTC+7`), an toàn TLS, cấu hình phiên bản & công tắc sự cố. | — |

### 3 nguồn dữ liệu chính trong hệ thống (tránh nhầm lẫn)
1. **Dữ liệu hội thoại (`copilot_conversations.sqlite3`):** Lưu các phiên chat, tin nhắn hai chiều, câu chờ chuẩn và hàng đợi bản nháp (theo thứ tự FIFO).
2. **Dữ liệu vận hành & đơn hàng (`copilot_telemetry.sqlite3` + `data/mock_orders.json`):** Lưu danh sách đơn hàng, trạng thái duyệt/sửa nháp của nhân viên, thời gian xử lý và thông báo đơn trễ.
3. **Kho tri thức & Học liên tục (`data/knowledge_base/*.json` + `data/continual_learning_correct.csv` / `continual_learning_incorrect.csv`):** Lưu toàn bộ chính sách của sàn và 2 tập dữ liệu sạch tách biệt cho mẫu đúng (👍) và mẫu sai (👎) để Data Scientist tải về phân tích/huấn luyện lại.

---

## Chặng 3 — Bản chất 3 điểm "Thông minh & An toàn" (5 phút)

Nếu giảng viên hoặc người ngoài hỏi *"Hệ thống này thông minh và an toàn hơn gọi ChatGPT trực tiếp ở chỗ nào?"*, bạn chỉ cần nắm 3 ý sau:

### 3.1 Hiểu ngữ cảnh nhiều lượt (`input_pipeline` & `memory`)
- Khách hàng ít khi hỏi đầy đủ ngay từ câu đầu (ví dụ câu 1 hỏi *"Đơn ORD-1001 đâu rồi?"*, câu 2 chỉ nhắn *"Vậy hủy giúp mình đi"*).
- **Conversation Service** lưu tóm tắt ngữ cảnh phiên chat và chạy **Query Rewriter** để tự ghép mã đơn/chủ đề ở câu trước vào câu hiện tại trước khi gửi cho Intent và RAG tìm chính sách.

### 3.2 Chiến lược 2 tầng + RAG nhẹ mà chắc
- **Intent Classification (`LLM chính → ML fallback → Chuyển nhân viên`):**
  - Bình thường dùng LLM để hiểu tiếng Việt tự nhiên và câu hỏi phức tạp.
  - Nếu mất mạng hoặc API LLM lỗi → tự chuyển sang mô hình ML đã train sẵn chạy offline hoàn toàn.
  - Nếu cả 2 đều sập → **Fail-closed** (không đoán bừa, giao thẳng cho nhân viên).
- **RAG (`BM25` làm mặc định):**
  - Kho chính sách CSKH có ~50 điều khoản ngắn gọn, nhiều mã đơn/từ khóa nghiệp vụ; qua benchmark nội bộ, **BM25** cho tốc độ dưới 1 ms và độ chính xác rất ổn định, dễ kiểm soát.
  - Chỉ các chính sách **đang còn hiệu lực (`is_active = true`)** theo giờ Việt Nam mới được trích xuất — quy định hết hạn bị loại từ gốc.

### 3.3 Hàng rào an toàn 2 lớp (Guardrails & Safety Envelope)
1. **Chốt chặn đầu vào (Pre-check ở Gateway/Conversation):** Phát hiện câu hỏi vượt phạm vi CSKH, dấu hiệu tấn công prompt injection, hoặc yêu cầu tài chính nhạy cảm (đòi hoàn tiền mặt, bồi thường...) để gắn cảnh báo đỏ/vàng ngay.
2. **Kiểm định bản nháp (Safety Envelope trước khi trả nhân viên):** Đối chiếu con số, ngày giao, trạng thái hủy đơn trong bản nháp với **dữ liệu đơn hàng thật** và **căn cứ chính sách trích xuất**; nếu LLM có dấu hiệu bịa thông số, hệ thống gắn khung cảnh báo kèm *"Dữ liệu chuẩn 100% để đối chiếu"* ngay trên bản nháp.

---

## Chặng 4 — Phần MLOps, Testing & Evaluation trên Giao diện (5 phút)

Toàn bộ các tab kỹ thuật nằm trong cổng **`/staff`**, giúp mọi thành viên **vừa đọc lý thuyết vừa bấm xem kết quả thật**:

### 4.1 Tab `Testing — Kiểm thử Đúng / Sai`
Khác với Evaluation (đo hay/dở), **Testing kiểm tra hệ thống có chạy ĐÚNG hợp đồng kỹ thuật hay không** (Pass/Fail), gồm 3 phần:
1. **Cây thành phần của từng Service (6 Services):** Bấm vào từng ô trong sơ đồ cây (ví dụ trong `conversation_service` có `dialogue_state`, `input_pipeline`, `memory`, `policies`...) để xem ô đó làm nhiệm vụ gì và bấm chạy test riêng từng phần hoặc toàn bộ service.
2. **Luồng Toàn Hệ thống:** Kiểm tra đường nối giữa các service với nhau (ví dụ `Frontend ↔ Gateway`, `Document → RAG Sync KB`, `Conversation ↔ Telemetry`) có thông suốt không.
3. **Mô phỏng Sự cố Thật (`ops:faults`):**
   - Bấm tắt thật từng thành phần (7 kịch bản: sập Hội thoại, Intent, RAG, Document, Telemetry, External LLM API, ML Intent).
   - Sơ đồ luồng đổi màu cam ở điểm lỗi, chỉ rõ **cơ chế Fallback đang thay thế** là gì.
   - Quay sang tab **Hỗ trợ & Copilot** chat thử một câu sẽ thấy banner cảnh báo sự cố thật + nhãn `[FALLBACK]` chạy trực tiếp, sau đó bấm **Khôi phục** để hệ thống trở lại bình thường.

### 4.2 Tab `Evaluation — Đo lường & Cổng phát hành`
Đo **chất lượng mô hình AI và toàn hệ thống** trên tập dữ liệu chuẩn qua 4 mục gọn bên thanh trái:
1. **Tổng quan:** Xem nhanh trạng thái 3 mảng và ngưỡng đạt phát hành (Release Gates).
2. **Phân loại Ý định (`intent_service`):** Đánh giá độ chính xác (Accuracy, Macro-F1, phân tích từng lớp Intent) trên 2 tập mẫu (`100 mẫu kiểm định người thật` và `790 mẫu mở rộng`).
3. **Truy xuất Chính sách (`rag_service`):** Đo khả năng tìm đúng điều khoản chính sách trên 70 câu hỏi mẫu (Recall@K, MRR, độ trễ).
4. **Toàn Hệ thống (`7 services • 100 kịch bản`):** Chạy 100 tình huống thực tế (hỏi đơn, đổi trả, bẫy an toàn, đa lượt...) để đo tỷ lệ vượt qua trọn quy trình.

### 4.3 Tab `Giám sát Telemetry` (Monitoring, Học liên tục & Versioning)
Gồm **5 KPI tổng quan** phía trên và **5 tab chức năng**:
1. **Lưu lượng & Nhật ký:** Phân bổ ý định, thống kê Guardrail và bảng lịch sử truy vấn thời gian thực (lọc trạng thái, phân trang `5/10/20`, bấm 👍/👎 trực tiếp).
2. **Sức khỏe & Chất lượng AI:** Trạng thái 6 service (auto-sync 3 giây), Circuit Breaker, tỷ lệ trúng Cache đơn hàng và **4 dấu hiệu AI xuống cấp (Drift)**: tỷ lệ tự tin thấp, tỷ lệ ngoài phạm vi (OOS), mức độ nhân viên phải sửa nháp (Edit Distance) và tỷ lệ duyệt quá nhanh dưới 1.5s.
3. **Dữ liệu Học liên tục (`correct.csv` & `incorrect.csv`):**
   - Bấm **👍 Like Intent** lưu mẫu đúng vào `continual_learning_correct.csv`; bấm **👎 Dislike** lưu ca đoán sai vào `continual_learning_incorrect.csv`.
   - Cả 2 file tự che thông tin nhạy cảm (SĐT/Email), lưu kèm ngữ cảnh hội thoại, câu gốc, câu viết lại và có nút **Tải CSV** để Data Scientist tải về đánh giá/gán nhãn lại offline.
4. **Phiên bản & Khôi phục:**
   - Khi muốn nâng cấp chính sách hoặc đổi cấu hình (`LLM/ML`, `BM25/TF-IDF`, ngưỡng tự tin), bấm **Lưu Phiên bản** để chụp trọn bộ tài sản (`policies.json` + cả 2 file CSV + cấu hình runtime).
   - Nếu bản mới gây lỗi hàng loạt, chỉ cần bấm **Khôi phục bản này** → toàn bộ chính sách, dữ liệu CSV, cấu hình và chỉ mục RAG tự động quay về đúng trạng thái ổn định ban đầu (mặc định luôn có mốc gốc `v1.0-baseline`).
5. **Đơn trễ & Sự vụ:** Quét đơn `Shipping` quá hạn > 3 ngày để tạo thông báo xin lỗi + voucher 30.000đ (chống cấp trùng) và gom cụm sự vụ diện rộng trong 24 giờ gần nhất.
6. **An toàn Thông tin & Chịu tải (trong `Evaluation — Tổng quan`):**
   - **An toàn Thông tin:** Che PII (SĐT, email, địa chỉ, số dài — giữ `ORD-...`) trước khi gửi prompt cho External LLM và khi lưu CSV; chặn IDOR theo sở hữu đơn, chặn Prompt Injection, giữ `TLS verify=True`, bật `CORS_ALLOW_ORIGINS` & Rate Limiter `RATE_LIMIT_RPM`. Đo bằng `python scripts/benchmark_security_privacy.py`.
   - **Khả năng Chịu tải:** Gateway tái sử dụng HTTP connection pool (`httpx.AsyncClient` keep-alive) và kiểm tải thực ở các mức `10 / 25 / 50 CCU` bằng `python scripts/benchmark_load.py`.

---

## Chặng 5 — Bản đồ đọc theo Vai trò (Chỉ mở đúng chỗ cần xem)

| Nếu bạn phụ trách... | Chỉ cần tập trung mở các vị trí sau | Gợi ý điều cần nắm chắc |
| :--- | :--- | :--- |
| **Giao diện (React/UI)** | [App.tsx](../frontend/src/App.tsx), thư mục `frontend/src/features/` (`customer/`, `chat/`, `policies/`, `telemetry/`, `qa/`) | Luồng đồng bộ `/customer` ↔ `/staff`, cách `api-client.ts` gọi Gateway và cách hiển thị bản nháp/cảnh báo. |
| **Backend & Kiến trúc** | `contracts/` ([schemas.py](../contracts/schemas.py), [runtime_faults.py](../contracts/runtime_faults.py)), `services/gateway/src/`, `services/conversation_service/src/` | Vai trò điều phối của Conversation, Circuit Breaker ở Gateway và tại sao mọi service phải khớp DTO trong `contracts/`. |
| **AI / NLU / RAG / Chính sách** | `services/intent_service/src/`, `services/rag_service/src/`, `services/document_service/src/`, `data/knowledge_base/` | Cơ chế `LLM → ML fallback`, tại sao chọn BM25, cách Document lọc `is_active` và đồng bộ `/api/v1/rag/sync-kb`. |
| **Testing / Evaluation / MLOps** | `evaluation/testing_suite/` (`tree_suites.py`, `flow_suites.py`, `guardrails.py`), `evaluation/evaluation_suite/`, [continual_learning.py](../contracts/continual_learning.py), [release_config.py](../contracts/release_config.py) | Cách tổ chức test cây/luồng, bộ chỉ số NLU/RAG/E2E, quy trình 👍 → CSV và cơ chế snapshot/rollback toàn hệ thống. |

---

## Phụ lục — Kịch bản Demo 5 phút chung cho cả nhóm (khi thuyết trình)

1. **Phút 1 — Trải nghiệm CSKH (Cổng `/customer` & `/staff`):** Khách hỏi về đơn `ORD-1001` → Nhân viên xem bản nháp có trích dẫn `[POL-...]`, bấm **👍 Like Intent** và **Duyệt & Gửi**.
2. **Phút 2 — Kiểm chứng An toàn & Thử nghiệm sự cố (`Testing`):** Mở **Mô phỏng Sự cố Thật**, bật tắt thử `Conversation Service` hoặc `External LLM` → chỉ vào nút màu cam trên sơ đồ luồng → quay lại khung chat thấy banner cảnh báo & `[FALLBACK]` vẫn chạy ra bản nháp an toàn → bấm **Khôi phục**.
3. **Phút 3 — Kiểm thử Cây & Luồng (`Testing`):** Chọn 1 service (như `conversation_service`) và `Luồng Toàn Hệ thống`, bấm chạy nhanh để chứng minh mọi mắt xích đều `PASS`.
4. **Phút 4 — Đánh giá Mô hình (`Evaluation`):** Lướt qua `Tổng quan` → `Phân loại Ý định` → `Truy xuất Chính sách` → `Toàn Hệ thống` để trình bày các con số thực đo.
5. **Phút 5 — Giám sát & MLOps (`Giám sát Telemetry`):** Mở tab **Dữ liệu Học liên tục** cho thấy dòng vừa bấm 👍 đã tự vào CSV (ẩn SĐT), sau đó mở **Phiên bản & Khôi phục** giới thiệu cơ chế lưu snapshot và rollback 1 chạm về `v1.0-baseline`.
