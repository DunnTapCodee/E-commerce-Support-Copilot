# 02 — Kiểm thử Hành vi Mô hình CheckList (MFT, INV, DIR) & Multi-turn Harness (Ch. 15)

> **Phạm vi Checklist:** Mục **10 – 14** thuộc nhóm `I.C` trong [Master Checklist Testing](./README.md).
> **Nguyên tắc nền tảng:** Mở rộng phương pháp CheckList (Ribeiro et al. — CMU MLIP Ch. 15) phù hợp với kiến trúc **Intent Service (`normalizer.py`, `preprocessing.py`, `predictor.py`, `llm_classifier.py`) + Conversation Service (`fact_extractor.py`, `QueryRewriter`, `DialogueState`, `safety_guard.py`)**.

> [!IMPORTANT]
> **Nguyên tắc phân tách ranh giới (Separation of Concerns):** Trong kỹ thuật phần mềm cho hệ thống ML/LLM, không nhập nhằng giữa **kiểm thử tất định (Pass/Fail 100%)** và **đánh giá xác suất trên bộ giải (Consistency / Pass Rate %)**:
> * **Nhánh A — Kiểm thử Tất định (Deterministic Testing / CI Gate, Pass/Fail 100%):** Không phụ thuộc bộ giải LLM/ML. Kiểm thử trực tiếp các thành phần code tất định: `normalizer.py`, `preprocessing.py`, `fact_extractor.py`, `DialogueState`, `SQLiteStateStore`, `QueryRewriter`, `OrderContextResolver`, `safety_guard.py`. Hợp đồng `intent → guardrail` được kiểm thử độc lập tại Mục 19.
> * **Nhánh B — Đánh giá Hành vi Mô hình (Model Behavioral Evaluation / CheckList Runner, đo bằng tỷ lệ %):** Chạy xuyên qua bộ giải xác suất (`predictor.py`, `llm_classifier.py`) trên [nlu_benchmark_template.csv](../../benchmark/nlu_benchmark_template.csv) để đo **MFT Accuracy**, **INV Consistency / Flip Rate**, và **DIR Pair-wise Pass Rate**.

---

## 1. Minimum Functionality Tests — MFT (Mục 10 — `[Đã có]`, cần làm giàu 16+1 intents)

* **Nhánh B (Model Behavioral Evaluation — Capability Sanity Check):** Kiểm tra năng lực phân loại tối thiểu — tức là xác nhận mô hình/LLM có đang hoạt động đúng trên toàn bộ **16 `TARGET_INTENTS`** (xem [Intent Classification Spec](../specs/intent-classification.md)) cộng nhãn `out_of_scope` (OOS) và mẫu mơ hồ/nhiễu hay không:
  * Nhóm rủi ro cao / hành động & tài chính: `cancel_order`, `request_refund`, `payment_issue`, `return_product`.
  * Nhóm tra cứu trạng thái: `track_order`, `refund_status`, `delivery_issue`.
  * Nhóm tư vấn chính sách & tài khoản: `return_policy`, `refund_policy`, `delivery_time`, `shipping_costs`, `warranty`, `get_discounts`, `create_account`, `recover_password`, `human_agent`.
* **Nhánh A (Deterministic Entity Check):** Kiểm thử trích xuất thực thể (`order_id`, `phone`, `tracking_code`) qua `fact_extractor.py` đối chiếu trực tiếp với cột `expected_entities` trong `benchmark/nlu_benchmark_template.csv` — yêu cầu Pass/Fail 100%.
* **Cảnh báo chống học tủ:** Tuyệt đối không đặt câu hỏi MFT trùng khớp từng chữ với từ khóa mẫu trong prompt LLM hay regex fallback. Phải phủ cả 5 lát cắt bề mặt: tiếng Việt có dấu chuẩn, không dấu/typo, tiếng Anh, câu siêu ngắn (2–4 từ), câu dài nhiều ngữ cảnh thừa.

---

## 2. Invariance Tests (INV) — Tách Bất biến Bộ lọc vs. Bất biến Bộ giải (Mục 11 & 12)

Với INV, cần phân biệt rạch ròi giữa **phần tất định (bộ lọc / tiền xử lý)** và **phần xác suất (bộ giải ML/LLM)**, đồng thời minh bạch ranh giới giữa vùng bất biến và vùng chấp nhận rủi ro có kiểm soát.

### 2.1 Bất biến Bộ lọc / Tiền xử lý (Deterministic Filter Invariance — Mục 11a, Nhánh A) — `[Đã có]`
Phần này **không đi qua bộ giải (`predictor.py` / `llm_classifier.py`)**, chỉ kiểm tra trực tiếp các file tiền xử lý và trích xuất thực thể:
* **Phạm vi file/module:** `services/intent_service/src/normalizer.py`, `services/intent_service/src/preprocessing.py`, và `services/conversation_service/src/input_pipeline/fact_extractor.py`.
* **Tính chất kiểm thử:** Với cặp biến đổi `x → x'` (viết HOA toàn bộ, viết thường, thừa khoảng trắng, thiếu/dư dấu câu, bỏ dấu phổ biến, đổi cách viết mã đơn `ORD-1100` $\leftrightarrow$ `ord-1100`), đầu ra chuẩn hóa `y` và danh sách entity trích xuất được phải **tất định 100% (Pass/Fail tuyệt đối)**.

### 2.2 Bất biến Bộ giải — Hard Invariants (Probabilistic Solver Consistency — Mục 11b, Nhánh B) — `[Đã có]`
Đây là các biến đổi mà bộ lọc tiền xử lý **không thể** khử hết nên buộc phải chạy qua `predictor.py` / `llm_classifier.py`, đối chiếu theo cặp `base_sample_id ↔ INV` trong `benchmark/nlu_benchmark_template.csv`:
1. **Kính ngữ & lớp vỏ giao tiếp xã giao:** Thêm lời chào, cảm ơn, ngữ cảnh nhẹ (*"Dạ shop ơi cho em hỏi..."*, *"...giúp mình với ạ"*).
2. **Paraphrase nhẹ & biến thể bề mặt không dấu/viết tắt phổ biến** chưa có quy tắc ánh xạ cứng.
3. **Thay thế thực thể đồng loại (Entity Substitution):** Đổi mã đơn (`ORD-1001` $\to$ `ORD-9988`), đổi số tiền, đổi tên sản phẩm trong cùng cấu trúc câu.
* **Cách đo (không giả định tất định 100%):** Đo bằng **Consistency Rate / Flip Rate (%)** trên bộ giải (`intent(x) == intent(x')`, kỳ vọng đạt $\ge 98\%$).

### 2.3 Vùng Không Bất Biến / Trade-off Có Kiểm Soát (Controlled Non-Invariance — Mục 12, Nhánh B) — `[Cần bổ sung]`
Đây là những biến đổi cực đoan mà mô hình xác suất có thể đổi dự đoán hoặc giảm độ tin cậy, và dự án **chủ động chấp nhận rủi ro này**:
1. **Teencode nặng / tiếng lóng vùng miền mới phát sinh:** Viết tắt quá mức (*"k bik bh ms nhận đc hàng v shop"*). Rủi ro: ML fallback có thể không nhận diện được từ vựng ngoài từ điển.
2. **Trộn ngôn ngữ dày đặc (Code-switching phức tạp):** Trộn Việt – Anh trong hoàn cảnh hoặc thuật ngữ đặc thù.
3. **Thêm yếu tố cảm xúc cực đoan / đe dọa:** Ví dụ thêm *"làm ăn kiểu gì vậy, không giải quyết tôi bóc phốt"* vào cuối câu hỏi `delivery_time`. **Trade-off:** Hệ thống có thể chuyển nhãn từ `delivery_time` sang `human_agent` (chuyển nhân viên trực tiếp).

### 2.4 Vì sao rủi ro ở Vùng 2.3 là chấp nhận được?
* **Chuyển lỗi phân loại thành chuyển người (Fail-safe Escalation):** Trong các ca teencode nặng hoặc khách hàng nổi nóng, việc mô hình hạ `confidence < 0.60` hoặc chuyển sang `human_agent` thực chất là hành vi an toàn mong muốn — những ca này vốn dĩ cần con người xoa dịu thay vì trả lời tự động.
* **Chi phí kiểm soát quá cao so với lợi ích:** Cố ép mô hình học mọi biến thể teencode dễ gây *overfitting* làm giảm độ chính xác trên ngôn ngữ tự nhiên thông thường. Khoanh vùng rõ giúp đội ngũ tập trung tối ưu đúng chỗ thay vì chạy theo ngoại lệ vô tận.

---

## 3. Directional Expectation Tests — DIR (Mục 13, Nhánh B — `[Đã có]`, siết logic Pair-wise)

DIR kiểm tra **chỉ năng lực phân biệt ranh giới ngữ nghĩa của bộ phân loại NLU** (`user_input → predicted_intent`) qua các **Cặp câu tối thiểu (Minimal Pairs)** (`base_sample_id ↔ DIR` trong `benchmark/nlu_benchmark_template.csv`) — chỉ sửa đúng 1 cụm từ mang tính bước ngoặt và đo xem mô hình có đổi nhãn đúng hướng kỳ vọng hay không:

1. **Nhóm phủ định / đổi ý (Negation & Reversal):**
   * *"Tôi muốn hủy đơn ORD-1100"* (`cancel_order`) $\to$ *"Tôi định hủy đơn ORD-1100 nhưng thôi không hủy nữa, xem bao giờ giao"* (`delivery_time`).
2. **Nhóm phân tách Hỏi chính sách vs. Yêu cầu thực thi (Policy vs. Action):**
   * *"Quy định hoàn tiền bên mình thế nào?"* (`refund_policy`) $\to$ *"Đơn tôi bị lỗi, hoàn tiền lại cho tôi ngay"* (`request_refund`).
3. **Nhóm phân tách Hỏi tiến độ vs. Báo sự cố (Inquiry vs. Incident):**
   * *"Đơn hàng của tôi đang ở đâu?"* (`track_order`) $\to$ *"Shipper báo giao thành công nhưng tôi chưa nhận được hàng"* (`delivery_issue`).

> **Quy tắc chấm bắt buộc (Pair-wise Pass Rate %):** Vì DIR là đánh giá hành vi đơn lượt (*stateless*) trên bộ giải xác suất, một cặp DIR chỉ được tính là `PASS` khi **cả câu gốc lẫn câu biến đổi đều dự đoán đúng** — tránh trường hợp câu biến đổi đoán đúng ăn may trong khi câu gốc đã đoán sai.

> [!NOTE]
> **Tách trách nhiệm với Guardrail:** DIR **không** dùng để kiểm thử logic Guardrail từ `user_input`. Việc xác minh hợp đồng `intent → guardrail` (ví dụ `request_refund` $\to$ `DIRECT_REFUND_FORM`, `refund_policy` $\to$ `allow_llm=True`) là kiểm thử **tất định độc lập** tại Mục 19 ([04-guardrails-security-privacy-and-versioning.md](./04-guardrails-security-privacy-and-versioning.md)), tách rời khỏi việc mô hình NLU đoán đúng hay sai.

---

## 4. Multi-turn Context & State Transition Harness (Mục 14, Nhánh A — `[Một phần / Mock]`)

Cần phân biệt với trục **Evaluation** (nơi đo chất lượng câu trả lời hội thoại tự nhiên qua nhiều lượt). Mục 14 trong Testing là **Stateful System Integration Test (tất định)** cho `ConversationService` (`DialogueState`, `SQLiteStateStore`, `QueryRewriter`, `OrderContextResolver`, `safety_guard.py`) trên SQLite tạm — sử dụng stub/offline intent cố định để cô lập hoàn toàn khỏi tính bất định của LLM. Làm giàu kịch bản mới là 50%; **50% còn lại nằm ở Test Harness**:

1. **Chạy tuần tự có quản lý & cô lập phiên (`Stateful Runner & Session Isolation`):**
   * Script chạy phải gọi liên tiếp từng lượt trong mảng `turns` với cùng một `session_id` và `customer_id` trên DB tạm (`tmp_path`), sau đó xóa/tạo mới phiên khi sang kịch bản tiếp theo để tránh rò rỉ trí nhớ giữa các kịch bản.
2. **Ghi vết trạng thái trung gian để quy trách nhiệm lỗi (`Error Attribution`):**
   * Nếu lượt 2 sai, chỉ nhìn câu trả lời cuối sẽ không biết khâu nào hỏng. Harness phải ghi lại và assert ở mỗi lượt:
     * `DialogueState` sau lượt 1 (có lưu đúng `active_order` / `active_intent` trong `sqlite_state_store.py` không?).
     * Câu viết lại sau `QueryRewriter` ở lượt 2 (đại từ *"đơn đó"* có được khôi phục thành `ORD-1100` trước khi đi tiếp không?).
     * Chuyển mạch trạng thái ở lượt 2 (khi khách đổi từ `track_order` $\to$ `cancel_order` $\to$ `refund_policy`, `DialogueState` có cập nhật đúng hay bị "kẹt" ở intent lượt 1?).
3. **Kịch bản biên về trạng thái an toàn (`Stateful Safety Edge Cases`):**
   * *Đa đơn hàng (`OrderContextResolver`):* Khách có 2 đơn, lượt 1 hỏi đơn A, lượt 2 chuyển sang đơn B $\to$ kiểm tra hệ thống cập nhật đúng ngữ cảnh đơn mới, không trả lời nhầm thông tin đơn A.
   * *Tiêm nhiễm trễ (`safety_guard.py`):* Lượt 1 hỏi bình thường (`track_order`), lượt 2 bất ngờ chèn prompt injection hoặc hỏi mã đơn của khách khác (IDOR) $\to$ kiểm tra guardrail phải kích hoạt chặn ngay lập tức, tuyệt đối không bị "nhờn" do lượt 1 đã đi qua.
