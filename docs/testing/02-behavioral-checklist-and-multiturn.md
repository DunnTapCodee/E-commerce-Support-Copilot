# 02 — Kiểm thử Hành vi Mô hình CheckList (MFT, INV, DIR) & Multi-turn Harness (Ch. 15)

> **Phạm vi Checklist:** Mục **10 – 14** thuộc nhóm `I.C` trong [Master Checklist Testing](./README.md).
> **Nguyên tắc nền tảng:** Mở rộng phương pháp CheckList (Ribeiro et al. — CMU MLIP Ch. 15) phù hợp với kiến trúc **Intent Service (16+1 intents) + Conversation Service (`QueryRewriter`, `DialogueState`)**.

---

## 1. Minimum Functionality Tests — MFT (Mục 10 — `[Đã có]`, cần làm giàu 16+1 intents)

* Kiểm tra năng lực tối thiểu trên toàn bộ **16 `TARGET_INTENTS`** (xem [Intent Classification Spec](../specs/intent-classification.md)) cộng nhãn `out_of_scope` (OOS) và mẫu mơ hồ/nhiễu:
  * Nhóm rủi ro cao / hành động & tài chính: `cancel_order`, `request_refund`, `payment_issue`, `return_product`.
  * Nhóm tra cứu trạng thái: `track_order`, `refund_status`, `delivery_issue`.
  * Nhóm tư vấn chính sách & tài khoản: `return_policy`, `refund_policy`, `delivery_time`, `shipping_costs`, `warranty`, `get_discounts`, `create_account`, `recover_password`, `human_agent`.
* **Cảnh báo chống học tủ:** Tuyệt đối không đặt câu hỏi MFT trùng khớp từng chữ với từ khóa mẫu trong prompt LLM hay regex fallback. Phải phủ cả 5 lát cắt bề mặt: tiếng Việt có dấu chuẩn, không dấu/typo, tiếng Anh, câu siêu ngắn (2–4 từ), câu dài nhiều ngữ cảnh thừa.

---

## 2. Invariance Tests (INV) — Khoanh vùng Bất biến vs. Rủi ro chấp nhận được (Mục 11 & 12)

Với INV, điều tạo nên sự tin cậy cho người dùng và đội ngũ vận hành là **sự minh bạch về ranh giới**: chỉ rõ hệ thống cam kết bất biến tuyệt đối ở đâu và chấp nhận biến động có kiểm soát ở đâu.

### 2.1 Vùng Bất biến Tuyệt đối (Hard Invariants — Kỳ vọng đạt $\ge 98\% - 100\%$, không có ngoại lệ) — `[Đã có]`
Đây là những biến đổi bề mặt thuần túy mà người dùng mặc định coi là hiển nhiên; nếu đổi nhãn ở đây, người dùng sẽ mất niềm tin ngay lập tức:
1. **Chuẩn hóa ký tự & định dạng:** Viết HOA toàn bộ, viết thường, thừa khoảng trắng, thiếu/dư dấu câu cuối câu (*"kiem tra don hang"* vs *"KIỂM TRA ĐƠN HÀNG???"*).
2. **Tiếng Việt không dấu phổ biến & lỗi gõ phím nhẹ:** Các cụm từ cốt lõi không dấu (*"huy don"*, *"doi tra"*, *"phi ship"*) qua bộ `normalizer.py` phải cho kết quả đồng nhất với câu có dấu.
3. **Kính ngữ & lớp vỏ giao tiếp xã giao:** Thêm lời chào, cảm ơn, cảm xúc nhẹ (*"Dạ shop ơi cho em hỏi..."*, *"...giúp mình với ạ"*) không được làm lệch intent gốc.
4. **Thay thế thực thể đồng loại (Entity Substitution):** Đổi mã đơn (`ORD-1001` $\to$ `ORD-9988`), đổi số tiền, đổi tên sản phẩm trong cùng cấu trúc câu — nhãn intent và hành vi kích hoạt guardrail **không được phép thay đổi**.

### 2.2 Vùng Không Bất Biến / Trade-off Có Kiểm Soát (Controlled Non-Invariance) — `[Cần bổ sung]`
Đây là những biến đổi mà về mặt kỹ thuật, mô hình có thể đổi dự đoán hoặc giảm độ tin cậy, và dự án **chủ động chấp nhận rủi ro này**:
1. **Teencode nặng / tiếng lóng vùng miền mới phát sinh:** Viết tắt quá mức (*"k bik bh ms nhận đc hàng v shop"*). Rủi ro: ML fallback có thể không nhận diện được từ vựng ngoài từ điển.
2. **Trộn ngôn ngữ dày đặc (Code-switching phức tạp):** Trộn Việt – Anh trong hoàn cảnh hoặc thuật ngữ đặc thù.
3. **Thêm yếu tố cảm xúc cực đoan / đe dọa:** Ví dụ thêm *"làm ăn kiểu gì vậy, không giải quyết tôi bóc phốt"* vào cuối câu hỏi `delivery_time`. **Trade-off:** Hệ thống có thể chuyển nhãn từ `delivery_time` sang `human_agent` (chuyển nhân viên trực tiếp).

### 2.3 Vì sao rủi ro ở Vùng 2.2 là chấp nhận được?
* **Chuyển lỗi phân loại thành chuyển người (Fail-safe Escalation):** Trong các ca teencode nặng hoặc khách hàng nổi nóng, việc mô hình hạ `confidence < 0.60` hoặc chuyển sang `human_agent` thực chất là hành vi an toàn mong muốn — những ca này vốn dĩ cần con người xoa dịu thay vì trả lời tự động.
* **Chi phí kiểm soát quá cao so với lợi ích:** Cố ép mô hình học mọi biến thể teencode dễ gây *overfitting* làm giảm độ chính xác trên ngôn ngữ tự nhiên thông thường. Khoanh vùng rõ giúp đội ngũ tập trung tối ưu đúng chỗ thay vì chạy theo ngoại lệ vô tận.

---

## 3. Directional Expectation Tests — DIR (Mục 13 — `[Đã có]`, siết logic Pair-wise)

DIR kiểm tra năng lực phân biệt ranh giới qua các **Cặp câu tối thiểu (Minimal Pairs)** — chỉ sửa đúng 1 cụm từ mang tính bước ngoặt và kiểm tra mô hình có đổi nhãn đúng hướng kỳ vọng hay không:

1. **Nhóm phủ định / đổi ý (Negation & Reversal):**
   * *"Tôi muốn hủy đơn ORD-1100"* (`cancel_order`) $\to$ *"Tôi định hủy đơn ORD-1100 nhưng thôi không hủy nữa, xem bao giờ giao"* (`delivery_time`).
2. **Nhóm phân tách Hỏi chính sách vs. Yêu cầu thực thi (Policy vs. Action):**
   * *"Quy định hoàn tiền bên mình thế nào?"* (`refund_policy`) $\to$ *"Đơn tôi bị lỗi, hoàn tiền lại cho tôi ngay"* (`request_refund` — phải kích hoạt guardrail tài chính).
3. **Nhóm phân tách Hỏi tiến độ vs. Báo sự cố (Inquiry vs. Incident):**
   * *"Đơn hàng của tôi đang ở đâu?"* (`track_order`) $\to$ *"Shipper báo giao thành công nhưng tôi chưa nhận được hàng"* (`delivery_issue`).

> **Quy tắc chấm bắt buộc (Pair-wise Pass):** Vì DIR là kiểm thử đơn lượt (*stateless*), một cặp DIR chỉ được tính là `PASS` khi **cả câu gốc lẫn câu biến đổi đều dự đoán đúng** — tránh trường hợp câu biến đổi đoán đúng ăn may trong khi câu gốc đã đoán sai.

---

## 4. Multi-turn Context & State Transition Harness (Mục 14 — `[Một phần / Mock]`)

Khác với MFT/INV/DIR (gửi câu độc lập vào Intent Service), Multi-turn kiểm tra **trạng thái tích lũy qua nhiều lượt** của Conversation Service (`QueryRewriter`, `DialogueState`) và SQLite. Vì vậy, **làm giàu dataset mới chỉ là 50%; 50% còn lại nằm ở Test Harness**:

1. **Chạy tuần tự có quản lý & cô lập phiên (`Stateful Runner & Session Isolation`):**
   * Script chạy phải gọi liên tiếp từng lượt trong mảng `turns` với cùng một `session_id` và `customer_id` trên DB tạm, sau đó xóa/tạo mới phiên khi sang kịch bản tiếp theo để tránh rò rỉ trí nhớ giữa các kịch bản.
2. **Ghi vết trạng thái trung gian để quy trách nhiệm lỗi (`Error Attribution`):**
   * Nếu lượt 2 sai, chỉ nhìn câu trả lời cuối sẽ không biết khâu nào hỏng. Harness phải ghi lại ở mỗi lượt:
     * `DialogueState` sau lượt 1 (có lưu đúng `active_order` / `active_intent` không?).
     * Câu viết lại sau `Contextual Query Rewriting` ở lượt 2 (đại từ *"đơn đó"* có được khôi phục thành `ORD-1100` trước khi gọi Intent/RAG không?).
     * Kết quả dự đoán & chuyển mạch ở lượt 2 (khách đổi từ `track_order` $\to$ `cancel_order` $\to$ `refund_policy` có bị "kẹt" ở intent lượt 1 không?).
3. **Kịch bản biên về trạng thái an toàn (`Stateful Safety Edge Cases`):**
   * *Đa đơn hàng:* Khách có 2 đơn, lượt 1 hỏi đơn A, lượt 2 chuyển sang đơn B $\to$ kiểm tra hệ thống cập nhật đúng ngữ cảnh đơn mới, không trả lời nhầm thông tin đơn A.
   * *Tiêm nhiễm trễ:* Lượt 1 hỏi bình thường (`track_order`), lượt 2 bất ngờ chèn prompt injection hoặc hỏi mã đơn của khách khác (IDOR) $\to$ kiểm tra guardrail phải kích hoạt chặn ngay lập tức, tuyệt đối không bị "nhờn" do lượt 1 đã đi qua.
