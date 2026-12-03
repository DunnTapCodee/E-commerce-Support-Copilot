# 01 — Mã nguồn, Dữ liệu & Đường ống Hệ thống (Ch. 14, 16, 17)

> **Phạm vi Checklist:** Nhóm `I.A & I.B` (`T-1.1` – `T-1.3`) trong [Master Checklist Testing](./README.md).
> **Nguyên tắc tinh gọn:** Gom gọn 9 gạch đầu dòng học thuật thành **3 mục kiểm tra thực chất**, viết bằng ngôn ngữ dễ hiểu và bỏ hoàn toàn các bước chạy lệnh build Frontend bên trong container Python.

---

## 1. `T-1.1` — An toàn Mã nguồn & Hợp đồng API (`Code & API Contract Safety`)

Trả lời câu hỏi: *"Code Python có sạch lỗi cú pháp, kết nối mạng có bảo mật và khuôn dữ liệu API có chặn giá trị vô lý không?"*

* **Cú pháp Python toàn hệ thống:** Quét đọc cây cú pháp chuẩn trên `services/`, `contracts/`, `evaluation/` để chắc chắn 0 lỗi gõ sai cú pháp.
* **Quy tắc bảo mật & múi giờ bắt buộc:**
  * Không tắt kiểm tra chứng chỉ bảo mật mạng (`verify=False` — [ADR-004](../decisions/ADR-004-tls-verification-default-enabled.md)).
  * Không cộng lệch giờ thủ công (`hours=12` — [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md)).
  * Không lộ khóa API hoặc token bí mật (`sk-...`, `AIza...`, `ghp_...`, `DEFAULT_KEYS`) trực tiếp trong mã nguồn.
* **Khuôn dữ liệu API (`contracts/schemas.py`):** Kiểm chứng các DTO cốt lõi (`QueryRequest`, `IntentPredictionResponse`, `GuardrailResult`, `GatewayResponse`, `OrderActionProposal`) hoạt động đúng và tự động từ chối dữ liệu sai (ví dụ `confidence = 1.25 > 1.0`); đối chiếu trường bắt buộc với Frontend nếu có thư mục `frontend/` trên máy local.
* *(Lưu ý tách biệt:)* Kiểm kiểu TypeScript (`tsc --noEmit`) và unit test giao diện (`node --test`) chạy tự động ở cổng **CI/CD Offline** (Mục 29) khi phát triển/push code, không chạy từ bên trong container Backend runtime.

---

## 2. `T-1.2` — Toàn vẹn Dữ liệu, Giờ Việt Nam (`+07:00`) & Chống Trùng Đề (`Data, Timezone & Benchmark Hygiene`)

Trả lời câu hỏi: *"Kho chính sách, đơn hàng và bộ câu hỏi kiểm thử đang có trên hệ thống có sạch, đúng giờ Việt Nam và không trùng câu mẫu trong prompt không?"*

* **Toàn vẹn dữ liệu gốc:** Kiểm tra `data/knowledge_base/policies.json` và `data/mock_orders.json` — không trùng `doc_id` / `order_id`, số tiền luôn `> 0`, đủ `customer_id`, danh sách `items` và đạt schema `RetrievedDocument`.
* **Hiệu lực theo giờ Việt Nam (`+07:00`):**
  * Xác nhận múi giờ hệ thống trả `+07:00`, **0 chính sách** đã hết hạn hoặc bị thay thế (`superseded`) vẫn đang bật `is_active = True`.
  * Kiểm tra ca biên nửa đêm (`23:59:59 -> 00:00:01` `+07:00`), sắp xếp lẫn timestamp `UTC` / `Naive` / `+07:00`, và cảnh báo ngay trên giao diện nếu đồng hồ trình duyệt bị lệch múi giờ VN.
* **Chống trùng đề kiểm thử (chỉ quét bộ dữ liệu có thật):** So sánh trực tiếp các tập đánh giá đang có (`data/retrieval_eval.json`, `benchmark/nlu_benchmark_template.csv` và các file `data/eval/*.csv` có dữ liệu) với ví dụ trong prompt `llm_classifier.py` và log `continual_learning_dataset.csv` để phát hiện trùng lặp chính xác hoặc gần trùng (`Jaccard >= 0.85`). Không tạo dòng chờ rỗng vô nghĩa.

---

## 3. `T-1.3` — Nghiệp vụ Lõi & Đường ống Mô hình / Tri thức (`Core Logic & ML/RAG Pipeline`)

Trả lời câu hỏi: *"Các hàm xử lý nghiệp vụ chính và đường ống RAG + mô hình AI thật của dự án có nạp lên và chạy thông suốt từ đầu đến cuối không?"*

* **Tiền xử lý & tách thông tin:**
  * Khôi phục tiếng Việt không dấu đúng cụm từ và giữ nguyên câu đã có dấu (`normalizer.py`).
  * Tách đúng nhiều mã đơn, số điện thoại và mã vận đơn (`fact_extractor.py`).
* **Nghiệp vụ đơn hàng & chính sách (cô lập trên thư mục tạm):**
  * Tra cứu đúng đơn của chủ sở hữu và chặn xem trộm đơn của khách hàng khác (`OrderTools`).
  * Quy trình Sửa chính sách → Ghi lịch sử Audit Log → Khôi phục bản gốc (`PolicyManager` trong `TemporaryDirectory`).
* **Đường ống tìm kiếm chính sách RAG thật (`PolicyVectorIndexer` & `PolicyRetriever`):**
  * Nạp file chỉ mục thật (`artifacts/vector_store/policy_index.pkl`), chạy thử lập chỉ mục → nạp lại → tìm câu `"chính sách đổi trả hàng"` trên thư mục tạm (chỉ trả chính sách còn hiệu lực).
  * Thử nạp file `.pkl` hỏng để chứng minh hệ thống chặn và báo lỗi tường minh (*fail-closed*).
* **Đường ống mô hình phân loại Intent thật (`IntentPredictor`):**
  * Nạp mô hình 17 nhãn thật (`artifacts/models/intent/` tiếng Việt & tiếng Anh) ở chế độ offline, chạy phân loại thử câu tiếng Việt và tiếng Anh để chắc chắn đường ống nạp–suy luận hoạt động thông suốt; đồng thời thử nạp thư mục rỗng để xác nhận `has_ml_artifacts == False` thay vì trả nhãn giả.
