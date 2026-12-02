# Hồ sơ dự án — E-commerce Support Copilot

> Bản mô tả chi tiết phục vụ onboarding, phân tích thay đổi và bàn giao dự án. Nội dung được tổng hợp từ repository tại ngày 2026-11-25 (Asia/Bangkok). Đây là tài liệu điều hướng; yêu cầu chuẩn vẫn nằm trong requirements, specs và ADR. Trạng thái code/task có thể thay đổi, cần đối chiếu Git và nguồn hiện hành trước khi hành động.

## 1. Tóm tắt điều hành

E-commerce Support Copilot là ứng dụng hỗ trợ chăm sóc khách hàng cho thương mại điện tử. Người mua có thể đặt câu hỏi về đơn hàng, giao hàng, đổi trả, thanh toán và chính sách. Hệ thống xác định ý định, lấy dữ liệu đơn hàng có phân quyền, truy xuất chính sách phù hợp, tạo bản nháp trả lời và đưa vào quy trình nhân viên duyệt.

Đây là **copilot có con người kiểm soát**, không phải hệ thống tự vận hành CSKH hoàn toàn. Các chức năng quan trọng gồm:

- Giao diện khách hàng và giao diện nhân viên.
- Hội thoại nhiều lượt, trả lời thường hoặc streaming.
- Phân loại intent song ngữ bằng LLM chính, ML fallback khi khả dụng và chuyển người khi không đủ tin cậy.
- Truy xuất chính sách có lọc hiệu lực, citations và guardrails.
- Tra cứu đơn hàng và kiểm soát quyền sở hữu dữ liệu.
- Nhân viên sửa/duyệt/từ chối bản nháp, ghi telemetry và audit.
- Quản lý vòng đời chính sách, kiểm định chất lượng và vận hành offline.

**Giới hạn sản phẩm:** Các đơn hàng/chính sách trong repository là dữ liệu demo. Approve/Edit ghi audit; hệ thống không tự gửi câu trả lời khách và không tự thực hiện giao dịch tài chính theo README hiện hành.

Nguồn nền tảng: [Product Requirements](product/requirements.md), [Copilot Workflow](specs/copilot-workflow.md), [Architecture Overview](architecture/overview.md), [README](../README.md).

## 2. Người dùng và vai trò

### Khách hàng

- Chọn Customer Portal tại `/customer`.
- Gửi câu hỏi, nhận xác nhận tiếp nhận và câu trả lời/bản nháp theo luồng ứng dụng.
- Có thể hỏi về đơn của chính mình; kết quả tra cứu phải giới hạn theo khách hàng của phiên.
- Khi yêu cầu thuộc tài chính, ngoài phạm vi, không đủ tin cậy hoặc thiếu policy, cần biểu mẫu/nhân viên thay vì câu trả lời tự quyết của LLM.

### Nhân viên CSKH

- Dùng Staff Workspace tại `/staff`.
- Theo dõi các phiên khách hàng, xem gợi ý Copilot, citations, order context và cảnh báo.
- Chỉnh sửa, duyệt hoặc từ chối nội dung; hành động cần được audit.
- Quản lý khách hàng/đơn được phân công, chính sách, thông báo audit, telemetry và evaluation dashboard theo các chức năng UI được đặc tả.
- Nếu có quy trình duyệt action đơn hàng, cần xem diff, xác minh quyền/trạng thái và lưu lý do/audit.

### Quản trị/chủ sở hữu hệ thống

- Quản lý cấu hình dịch vụ, provider/model, artifact ML, chính sách, CI và các quyết định còn mở.
- Phê duyệt riêng các thay đổi có rủi ro cao hoặc quyết định sản phẩm còn TBD.

> Vai trò UI/RBAC thể hiện trong kiến trúc; đây không phải khẳng định rằng repository đã có authentication production đầy đủ. Cần rà yêu cầu và implementation trước khi đưa ra kết luận bảo mật triển khai.

## 3. Phạm vi chức năng

### Nằm trong phạm vi sản phẩm

1. **Hỏi đáp CSKH:** nhận câu hỏi tiếng Việt/Anh, xử lý chitchat, câu hỏi mới và thông tin bổ sung trong hội thoại.
2. **Intent:** phân loại nhóm nghiệp vụ, nhận diện ngoài phạm vi và biểu thị backend/model đã dùng.
3. **Order context:** tra cứu theo định danh được hỗ trợ; lọc theo chủ sở hữu; làm rõ khi có nhiều đơn phù hợp.
4. **Policy RAG:** tìm tài liệu đang hiệu lực, loại policy superseded/expired và trả citations.
5. **Soạn nháp:** tạo phản hồi dựa trên thông tin đơn hàng và policy, kiểm tra tính trung thực trước khi hiển thị.
6. **Human review:** staff xem, sửa, duyệt/từ chối, ghi audit và các chỉ số chỉnh sửa.
7. **Policy lifecycle:** tạo, cập nhật, nhập file, đồng bộ index, audit và rollback.
8. **Telemetry/evaluation:** lưu sự kiện, theo dõi review/drift/shadow và đánh giá offline.
9. **Fallback:** degraded path khi service lỗi; ưu tiên an toàn, không tạo dữ liệu/KPI giả.

### Không nên mặc định xem là đã triển khai

- Tự gửi câu trả lời khách sau khi sinh draft.
- Tự động hoàn tiền, phát voucher có giá trị thật hoặc sửa đơn không qua kiểm soát được phê duyệt.
- SLA production về latency/uptime/quality/cost — các mục này đang TBD.
- Chất lượng model thật chỉ dựa trên test mock hoặc heuristic offline.
- Hạ tầng production multi-node, xác thực danh tính hoặc phân quyền đầy đủ chỉ dựa trên UI role.
- Các đề xuất trong execution plan chưa được xác minh trạng thái code.

## 4. Yêu cầu sản phẩm theo nhóm

### Business requirements

| Mã | Nội dung |
|---|---|
| BR-001 | AI gợi ý nội dung và hướng dẫn; nhân viên CS kiểm tra, không vận hành tự chủ không kiểm soát. |
| BR-002 | Khi không phân loại/ground được tin cậy, khi policy thiếu/hết hạn hoặc backend lỗi, chuyển nhân viên an toàn. |
| BR-003 | Refund/payment không do LLM tự quyết; cancellation phải tuân thủ điều kiện trạng thái đơn. |
| BR-004 | Trả lời theo chính sách đang hiệu lực, chưa bị thay thế, xét theo ngày Việt Nam. |
| BR-005 | Ghi audit đầy đủ; timestamp mới dùng giờ Việt Nam thực, không có dịch giả +12 giờ. |
| BR-006 | Tách trải nghiệm Customer Portal và Staff Workspace. |

Mức độ xác nhận không giống nhau giữa các yêu cầu: xem cột trạng thái trong requirements.md để biết mục nào Confirmed, Observed hay Proposed.

### Giao diện

- React/Vite là giao diện chính; Streamlit vẫn được giữ làm legacy.
- React có route role selection `/`, Customer Portal `/customer`, Staff Workspace `/staff`.
- Hỗ trợ fast acknowledgement và SSE streaming; cần graceful fallback về query không streaming.
- Model/component label lấy từ telemetry backend, không hardcode tên model cũ.
- UI cần cho staff thấy draft, trạng thái duyệt, citations và guardrail/agent guidance phù hợp.

### Intent

- Provider chính được chốt trong ADR-002: OpenAI-compatible CKEY.VN endpoint, model cấu hình `vantoanbk57/deepseek-v4.1-flash`, backend `llm`.
- LLM output hợp lệ (kể cả `out_of_scope`) được giữ nguyên, không bị ML thay thế.
- ML fallback chỉ dùng khi LLM không sẵn sàng và artifact hợp lệ đã tải.
- Không tự chuyển sang một LLM provider khác.
- Nếu không có phương án phân loại đáng tin cậy thì trả trạng thái unavailable/unknown và chuyển người.
- Phải biểu thị model/backend thực tế trong response và health endpoint.
- Hỗ trợ Việt/Anh; đặc tả nêu Việt không dấu và lỗi gõ qua normalizer.

### Taxonomy canonical

Trong `services/intent_service/src/pipeline/dataset.py`, danh sách 16 intent là:

| Nhóm | Intent |
|---|---|
| Đơn hàng/giao nhận | `track_order`, `cancel_order`, `delivery_time`, `delivery_issue`, `shipping_costs` |
| Đổi trả/hoàn tiền | `return_policy`, `return_product`, `refund_policy`, `request_refund`, `refund_status` |
| Thanh toán/hỗ trợ | `payment_issue`, `human_agent` |
| Sản phẩm/tài khoản/khuyến mãi | `warranty`, `get_discounts`, `create_account`, `recover_password` |

Ngoài 16 intent có nhãn `out_of_scope`; hệ thống cũng có trạng thái kỹ thuật `unknown_query`/unavailable. Không tự thêm nhãn nghiệp vụ ngoài taxonomy mà không cập nhật contract, dataset, UI và evaluation.

### Hội thoại, truy xuất và draft

- Conversation Service giữ session/turn, active intent/order/facts, contextual rewriting và nhiều lượt chat.
- Gateway có standalone degraded flow khi Conversation Service không truy cập được.
- RAG mặc định BM25; tùy chọn TF-IDF, dense, hybrid, reranked.
- Draft có citations dạng `[doc_id]`; fallback cần dựa vào citations/dữ liệu thực tế, không tự chế thời hạn hoặc mã policy.
- Retrieval status/guardrail/component attribution/interaction id giúp UI và audit giải thích kết quả.

### Đơn hàng

- Nguồn seed demo là `data/mock_orders.json`; Telemetry Service lưu order records trong SQLite và dùng LRU cache.
- Tra cứu có thể dựa trên order ID, phone, tracking code, customer ID theo contract hiện hành.
- Mọi đường tra cứu phía customer phải enforce ownership theo customer đang hoạt động.
- Không dùng thông tin của khách A để trả lời khách B; tránh lộ tên, điện thoại, địa chỉ và lịch sử giao.
- Hủy/sửa đơn phụ thuộc trạng thái và cần workflow/audit thích hợp. Nhân viên có thể có quyền tra cứu rộng hơn nhưng phải qua role check.
- Kiểm tra SSoT trước khi sửa: kiến trúc trước đây ghi nhận Conversation còn fallback đọc JSON cục bộ, trong khi Telemetry SQLite có thể đã thay đổi. Kế hoạch Task 3 hướng tới loại bỏ split-brain.

### Policy lifecycle

- Document Service là chủ sở hữu JSON policy store và policy audit log.
- Hỗ trợ CRUD, parse tài liệu (format được requirements liệt kê), active status theo ngày Việt Nam, rollback và đồng bộ RAG.
- RAG chỉ nên dùng policy đang có hiệu lực, không dùng policy inactive/superseded.
- Tài liệu temporary cần ngày hiệu lực/hết hạn hợp lệ; quy tắc temporal guard nằm trong contracts/safety và service guardrails.

### Telemetry và đánh giá

- Audit lưu interactions và thao tác staff; APPROVE/EDIT cần final text không rỗng.
- Metrics có edit distance/rubber-stamping; endpoints có drift/shadow evaluation.
- Unit test offline kiểm tra control flow/contract/an toàn, không chứng minh model quality ngoài đời.
- Intent/RAG/generation cần evaluation riêng, dữ liệu có nhãn và chạy được lặp lại; không báo KPI giả khi lỗi.
- Release thresholds trong scripts là evaluation gates, chưa mặc định là SLA production.

## 5. Luồng xử lý end-to-end

### Luồng chính

1. UI gửi query, session và customer identity tới Gateway.
2. Gateway xác thực/chuẩn hóa contract và chuyển tới Conversation.
3. Conversation phân loại dạng đầu vào/ngữ cảnh, chuẩn bị intent và rewrite query khi cần.
4. Áp dụng chốt an toàn trước khi gọi LLM: prompt injection, truy cập order trái phép, manipulation/warehouse guard, chitchat, human agent, financial intent, out-of-scope, intent unavailable/low confidence và policy temporal.
5. Nếu được phép tiếp tục, xác định order context giới hạn theo customer, gọi Intent/RAG/Telemetry qua clients.
6. RAG trả policy candidates/citations; draft engine tạo phản hồi có grounding.
7. Faithfulness/numeric/runtime safety envelope đánh giá kết quả. Nếu bị chặn, chuyển người hoặc dùng fallback an toàn.
8. Trả kết quả và metadata (guardrail, retrieval, components, interaction ID) cho UI; lưu session/turn và audit/telemetry theo cấu hình.
9. Staff chỉnh sửa/duyệt/từ chối; ghi action và final text vào audit.

Chi tiết thứ tự và nhánh xử lý được mô tả tại [Copilot Workflow Spec](specs/copilot-workflow.md). Khi sửa flow, không dựa riêng trên sơ đồ này; kiểm tra implementation hiện tại trong Conversation và Gateway.

### Gateway fallback

Khi Conversation Service không khả dụng, Gateway có degraded single-turn path gọi các service cần thiết. Luồng này có thể ít context hơn luồng chính; phải giữ safety checks, parse retrieval contract rõ ràng, và không để lỗi dependency trả về KPI/draft giả. Fallback không nên âm thầm biến thành một pipeline khác provider.

### Streaming

UI nhận fast acknowledgement trước, sau đó SSE stream token/event. Cần đảm bảo logic finalization/an toàn/telemetry nhất quán giữa streaming và non-streaming. Sự khác biệt về metadata hoặc nhánh kiểm tra giữa hai endpoint là rủi ro cần hồi quy.

## 6. Guardrails và bất biến an toàn

Các mã SC trong requirements là mục lục canonical; nội dung bên dưới là tóm lược:

- **Tài chính:** `request_refund` và `payment_issue` đi theo form/staff review, không để LLM tự quyết.
- **Lời hứa tiền:** chặn phát ngôn bồi thường/hoàn tiền khi order status không cho phép.
- **Intent:** chặn `out_of_scope`, `human_agent`, `unknown_query`, unavailable, confidence lỗi/NaN, `is_in_scope=false`, hoặc confidence dưới ngưỡng 0.60 theo baseline hiện tại.
- **Policy:** chặn superseded/inactive; temporary policy phải nằm trong khoảng ngày hợp lệ theo giờ Việt Nam.
- **Faithfulness:** kiểm tra claims/số liệu so với citations và order data; không bịa order facts.
- **Prompt injection:** phát hiện yêu cầu jailbreak/tiết lộ system prompt trước và sau generation.
- **Audit:** action APPROVE/EDIT với final text rỗng bị từ chối; theo dõi mức độ chỉnh sửa và rubber-stamping.
- **Order ownership:** không truy vấn/trả dữ liệu đơn ngoài quyền customer; lỗi xác định customer không được xem là lý do bỏ qua guardrail.
- **Outage:** Intent/RAG/Conversation/LLM lỗi thì an toàn, báo degraded hoặc chuyển người; không fabricated success.

Ngưỡng 0.60 confidence và 0.70 faithfulness được ghi trong assumptions là giả định cần xác nhận mức phù hợp rủi ro. Không tự nâng/hạ ngưỡng theo test case đơn lẻ.

## 7. Thành phần, entrypoints và API map

| Thành phần | Entrypoint/module chính | Interface tiêu biểu |
|---|---|---|
| Gateway | `services/gateway/src/main.py`, `clients.py`, `guardrails.py`, `routers/` | `/api/v1/copilot/query`, `query_stream`, `fast_ack`, session/message/action/stats/evaluation, policy và RBAC proxies |
| Conversation | `services/conversation_service/src/main.py`, `input_pipeline/`, `dialogue_state/`, `policies/`, `memory/` | `/api/v1/conversation/chat`, `chat_stream`, fast ack/session/handover |
| Intent | `services/intent_service/src/main.py`, `predictor.py`, `llm_classifier.py`, `normalizer.py` | `POST /predict`, `GET /health` |
| RAG | `services/rag_service/src/main.py`, `retriever.py`, `indexer.py`, `generator.py` | `POST /retrieve`, `/generate`, sync-kb/ingest |
| Document | `services/document_service/src/main.py`, `policy_manager.py`, routers | Policy CRUD, upload/parse, audit, rollback, sync-active-status |
| Telemetry | `services/telemetry_service/src/main.py`, `repository.py`, `database.py`, `metrics.py` | orders, audit log/action/stats, drift/shadow, staff/customers |
| Frontend | `frontend/src/`, `frontend/vite.config.ts` | React SPA; proxy `/api` tới Gateway |
| Contracts | `contracts/schemas.py`, `contracts/safety.py`, `contracts/llm_failover.py` | Pydantic DTO, safety, timezone và LLM clients |

Cổng local thường dùng: UI React 5173, Streamlit 8501, Gateway 8000, RAG 18002, Telemetry 18003, Document 18004, Intent 18005, Conversation 18006. Compose/network mapping có thể khác; kiểm tra `docker-compose.yml`, cấu hình service và README trước khi gọi.

Các DTO trọng yếu gồm `QueryRequest`, `IntentPredictionResponse`, `RetrievedDocument`, `RAGGenerateRequest/Response`, `GatewayResponse`, `AuditLogCreate`, `HumanActionUpdate`, profile và các order/action proposal contracts. Khi thay đổi DTO, tìm toàn bộ producer/consumer backend, frontend types và tests.

## 8. Lưu trữ và dữ liệu

| Dữ liệu | Định dạng/chủ sở hữu | Ghi chú |
|---|---|---|
| Policy KB | `data/knowledge_base/policies.json`; Document ghi, RAG đọc | Architecture ghi nhận snapshot 52 policy / 49 active; số lượng biến động theo dữ liệu hiện hành. |
| Policy audit | `policy_audit_logs.json`; Document Service | Lịch sử create/update/supersede/expire/activate/rollback/delete. |
| Orders seed | `data/mock_orders.json` | Dữ liệu demo; architecture ghi nhận snapshot 100 đơn. |
| Orders/telemetry | SQLite của Telemetry | Orders, staff/customers, telemetry logs; WAL/cache. |
| Hội thoại | SQLite của Conversation | Sessions và turns; có thể chứa customer query. |
| Intent artifacts | `artifacts/models/intent/` và legacy model paths | Architecture/spec ghi nhận Module 1 artifact chưa triển khai ở snapshot; kiểm tra filesystem hiện tại. |
| Vector index | `artifacts/vector_store/policy_index.pkl` | Index có thể rebuild từ KB; local artifact không nhất thiết là source of truth. |
| Continual learning | `data/continual_learning_dataset.csv` | Có write path từ Conversation; privacy/export governance cần xem. |
| Retrieval evaluation | `data/retrieval_eval.json`, reports | Bộ query có nhãn; benchmark report là kết quả tại thời điểm chạy, không phải SLA. |

Timestamps mới dùng timezone-aware ISO 8601 `+07:00`. Dữ liệu lịch sử không tự batch migrate. Tài liệu ghi nhận các nguồn legacy naive khác nhau: telemetry có thể là UTC, conversation/policy audit là wall-clock cũ; xử lý ở read/display cần giữ đúng ý nghĩa. Xem ADR-003.

## 9. Cấu hình và phụ thuộc ngoài

- `.env.example` là mẫu cấu hình; không đưa giá trị secret vào tài liệu. API key chỉ ở môi trường/secret store phù hợp.
- Provider intent được quyết định bởi ADR-002: OpenAI-compatible CKEY.VN. Tên model/base URL nêu trong ADR và requirements là cấu hình hiện hành ở tài liệu, nhưng giá trị runtime cần kiểm tra trong môi trường mà không in secret.
- TLS verify bật; CA bundle có thể cấu hình bằng `LLM_CA_BUNDLE`, `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE`.
- `DISABLE_EXTERNAL_LLM=true` dùng để cô lập test offline và theo NFR phải đảm bảo không phát sinh HTTP gọi LLM.
- Intent backend có các mode theo code/spec như llm/hybrid/ml; chế độ triển khai phải khớp ADR, health state và artifact.
- RAG `RETRIEVAL_METHOD`: bm25/tfidf/dense/hybrid/reranked. Dense/reranker cần optional dependencies, tải model và cache volume; first run có thể cần network.
- Docker Compose dựng backend/legacy Streamlit; React được README hướng dẫn chạy riêng bằng Vite. Không giả định React đã được container hóa.
- Telemetry/Conversation SQLite và model cache có volume/path cấu hình riêng; xem compose/config trước khi thay đổi hoặc xóa.

## 10. Đánh giá chất lượng và verification

### Tầng kiểm tra

1. **Unit/contract/offline integration:** kiểm tra control flow, schema, fail-closed và isolation bằng mocks/fixtures.
2. **Frontend:** typecheck và unit test helpers/components theo scripts hiện có.
3. **E2E/service integration:** cần service/data được cô lập; kiểm tra trước side effect.
4. **Model evaluation:** intent benchmark, behavior MFT/INV/DIR, RAG recall/MRR, draft oracle/faithfulness.
5. **Online/provider evaluation:** cần môi trường và phê duyệt phù hợp; không suy ra từ mock.
6. **Release gates:** tổng hợp kết quả thật và blocker; module lỗi/thiếu data phải hiển thị lỗi/NO-GO thay vì pass giả.

### Dữ liệu và giới hạn được ghi trong verification baseline

- `data/eval/real_vi_handwritten.csv` từng là header-only template.
- Module 1 intent artifact từng chưa có trong thư mục mục tiêu; legacy sklearn pickle có khác biệt version.
- Live CKEY.VN eval chưa được chứng minh bởi offline unit tests.
- Dense/reranked RAG phụ thuộc package/model download; BM25 phù hợp hơn với corpus nhỏ và p95 CPU benchmark trong README thấp hơn mục tiêu thử nghiệm 15ms.
- Test suite có nhóm safe offline và nhóm artifact-dependent/live/unsafe. Đọc [Verification Engineering Baseline](development/verification.md) trước khi chạy.
- Không chạy release runner một cách vô thức: tài liệu hiện ghi runner có thể ghi đè report tracked. Kiểm tra chính script/path hiện tại trước.

Các ngưỡng trong evaluator là engineering gates; mục tiêu sản phẩm latency, availability, model quality và chi phí vẫn TBD (OD-006).

## 11. Bảo mật, riêng tư và rủi ro

- Không lưu API keys, credential, PII thật hoặc log hội thoại thô trong docs/commit.
- Lịch sử Git có cảnh báo credential cũ theo Repo Guide; không lặp lại giá trị. Chủ sở hữu cần xử lý rotate/revoke nếu credential từng lộ, nhưng không tự ý sửa secret/deploy.
- Continual-learning CSV được ghi nhận là có nguy cơ bị commit nếu chứa truy vấn thật. Có redaction email/phone/ID và cờ tắt export; governance/untrack decision liên quan OD-008.
- Local DB có thể chứa query text; giữ local, cô lập test bằng temporary DB.
- Không tắt TLS verification.
- Trước thay đổi schema/API/policy/financial guardrails/auth/persistence/external side effects, thực hiện impact analysis và xác minh consumer.
- Dữ liệu demo cũng có thể chứa thông tin định danh mô phỏng; không coi đó là dữ liệu thật, nhưng không dùng để đánh giá PII hygiene của production.

## 12. Deployment và chạy local

README mô tả Docker Compose cho backend và Streamlit legacy, với các tài liệu/Swagger endpoints sau khi khởi động. React/Vite chạy riêng từ `frontend/` với npm script. Quick start hiện trong [README](../README.md); lệnh cụ thể có thể thay đổi theo môi trường.

Nguyên tắc khi chạy:

- Dùng `.env.example` làm nguồn tên cấu hình; file `.env` riêng, không commit.
- Intent service có thể báo degraded khi thiếu artifact.
- Docker RAG model modes có thể yêu cầu cài optional dependencies và cấu hình build flag/cache.
- Không start service/test có side effect trước khi đọc runbook/verification guide.
- Không chạy database migration hoặc thay đổi demo data production-like mà không xác định DB/path đích.

## 13. Quyết định và câu hỏi còn mở

### ADR đã được chấp thuận

| ADR | Quyết định |
|---|---|
| ADR-001 | React/Vite UI chính; giữ Streamlit legacy. |
| ADR-002 | LLM primary → ML fallback nếu artifact hợp lệ → safe human escalation; không tự đổi provider. |
| ADR-003 | Giờ Việt Nam thật, không +12h; lịch sử không batch migrate. |
| ADR-004 | TLS certificate verification bật mặc định; hỗ trợ CA bundle tùy chọn. |

### Open Decisions theo requirements baseline

| Mã | Vấn đề | Tình trạng trong nguồn |
|---|---|---|
| OD-001 | Lộ trình thay Streamlit trong Compose/deprecation | Cần owner quyết định. |
| OD-002 | Dataset/model và thời điểm deploy artifact Module 1 | Cần owner quyết định/đối chiếu trạng thái mới. |
| OD-003 | Xác minh online TLS chain của endpoint; có cần CA bundle riêng không | Chưa có bằng chứng live trong ADR. |
| OD-004 | Taxonomy intent | Đã giải quyết: 16 intent canonical. |
| OD-005 | Ngưỡng/guardrail intent | Đã ghi resolved trong code/docs; business tolerance vẫn là assumption. |
| OD-006 | SLA latency, availability, model quality, cost/token | TBD; không xem evaluator threshold là SLA. |
| OD-007 | Circuit breaker/contracts compatibility | Ghi resolved trong code; kiểm tra hiện trạng trước thay đổi. |
| OD-008 | Lịch sử timestamp và quản trị continual learning CSV/PII | Cần quyết định dài hạn. |

Nguồn chuẩn và trạng thái chi tiết: [requirements §7](product/requirements.md), [assumptions register](assumptions.md), [architecture §9](architecture/overview.md).

## 14. Bối cảnh kế hoạch đang có

Các file trong `docs/tasks/` lưu mục tiêu, scope, bằng chứng và trạng thái riêng; chúng không tự động là backlog còn mở.

| Nhánh công việc | File tham khảo | Ghi chú snapshot |
|---|---|---|
| Guardrail + intent ADR alignment (Task 1) | `TASK-20261124-guardrail-integrity-and-intent-adr002-alignment-plan.md` | Ghi completed/implemented/locally verified/approved trong plan đã đọc. |
| NLU consolidation (Task 2) | `TASK-20261124-nlu-pipeline-consolidation-and-anti-hardcoding-plan.md` | Ghi completed/implemented/locally verified/approved. |
| Tách NLU offline fallback (Task 2b) | `TASK-20261125-decouple-nlu-offline-fallbacks-plan.md` | Ghi completed/implemented/locally verified/approved. |
| Chat, memory, order SSoT (Task 3) | `TASK-20261124-unify-chat-execution-memory-and-order-ssot-plan.md` | Ghi completed/implemented/locally verified/approved. |
| Order/Document/Telemetry fallback (Task bổ sung) | `TASK-20261125-decouple-order-doc-telemetry-hardcoding-plan.md` | Ghi completed/implemented/locally verified/approved. |
| Frontend ChatView modularization (Task 4) | `TASK-20261124-frontend-chat-modularization-and-state-cleanup-plan.md` | Phải đối chiếu trạng thái file. |
| Evaluation/release gates (Task 5) | `TASK-20261124-overhaul-evaluation-suite-and-release-gates-plan.md` | Bản đã đọc ghi NOT_STARTED/PENDING_APPROVAL. |
| UI/E2E/CI hardening (Task 6) | `TASK-20261124-automated-testing-e2e-and-ci-hardening-plan.md` | Phải đối chiếu trạng thái file. |
| Các kế hoạch khác | `docs/tasks/TASK-*.md` | IDOR, anti-manipulation, replay/rollback, multi-order, draft race, audit isolation, evaluation dashboard... |

Task 1–6 chỉ là trình tự được ghi trong plan; không mặc định mọi plan còn đúng thứ tự hoặc chưa thay đổi. Một số task đã hoàn tất theo file, nhưng phải xác nhận code/tests/Git thực tế khi tiếp tục.

## 15. Cách onboarding một contributor/agent

1. Đọc root `AGENTS.md` và phần liên quan của [Repo Guide](agent/REPO_GUIDE.md).
2. Kiểm tra `git status --short`, branch, HEAD và diff; giữ nguyên edits hiện có.
3. Xác định task cụ thể, nguồn yêu cầu và mức độ Confirmed/Observed/Assumption/Proposed/Open Decision.
4. Đọc đúng spec/ADR và tìm implementation/callers/consumers liên quan.
5. Với thay đổi contract, persistence, policy, financial safety, auth hoặc side effects, đọc [Risk & Approval](agent/RISK_AND_APPROVAL.md), [Task Protocol](agent/TASK_PROTOCOL.md) và dùng impact assessment.
6. Chọn verification theo [verification guide](development/verification.md); inspect script trước khi chạy.
7. Không lưu secrets, real PII hoặc raw logs vào task plan/handoff.
8. Báo cáo rõ thay đổi, bằng chứng kiểm tra thực sự, điểm chưa xác minh và trạng thái deployment (nếu có).

## 16. Bản đồ tài liệu chuẩn

| Chủ đề | Tài liệu |
|---|---|
| Yêu cầu sản phẩm, acceptance, OD | `docs/product/requirements.md` |
| Sơ đồ service, contract, storage | `docs/architecture/overview.md` |
| Luồng copilot | `docs/specs/copilot-workflow.md` |
| Intent taxonomy/fallback | `docs/specs/intent-classification.md` |
| Quyết định chốt | `docs/decisions/ADR-*.md` |
| Giả định cần kiểm chứng | `docs/assumptions.md` |
| Test safety/verification | `docs/development/verification.md` |
| Navigation/hotspots | `docs/agent/REPO_GUIDE.md` |
| Risk/approval | `docs/agent/RISK_AND_APPROVAL.md` |
| Quy trình task | `docs/agent/TASK_PROTOCOL.md` |
| Context/handoff/resume | `docs/agent/CONTEXT_AND_MEMORY.md` |
| Module 1 NLU | `services/intent_service/README_MODULE1.md` |
| Task plans/handoffs | `docs/tasks/` |

## 17. Quy tắc cập nhật hồ sơ này

- Nguồn maintained (requirements/spec/ADR/verification) là chuẩn; sửa nguồn đó trước khi đồng bộ hồ sơ.
- Ghi rõ trạng thái: **Confirmed**, **Observed**, **Assumption**, **Proposed**, **Open Decision**.
- Dữ liệu biến động như số policy/order, test result, git branch, artifact và service health phải có thời điểm quan sát hoặc liên kết tới kết quả mới.
- Không chép secrets, raw customer queries/PII, credentials hay terminal logs.
- Không biến kế hoạch chưa duyệt thành yêu cầu đã chốt; không biến mục tiêu benchmark thành SLA.

