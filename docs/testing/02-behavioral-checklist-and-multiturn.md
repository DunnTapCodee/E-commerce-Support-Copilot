# 02 — Hiểu Ý định & Hội thoại Nhiều lượt (Ch. 15)

> **Phạm vi Checklist:** Nhóm `I.C` (`T-2.1` – `T-2.3`) trong [Master Checklist Testing](./README.md).
> **Nguyên tắc nền tảng:** Áp dụng phương pháp CheckList (CMU MLIP Ch. 15) nhưng **tinh gọn thành 3 mục dễ hiểu** và **tách bạch rạch ròi** giữa kiểm thử phần mềm tất định với đánh giá xác suất trên bộ giải AI:
> * **Nhánh A — Kiểm thử Tất định (Pass/Fail 100%, không phụ thuộc bộ giải LLM/ML):** Bộ lọc chữ (`preprocessing.py`, `normalizer.py`), tách thực thể (`fact_extractor.py`), và bộ nhớ/trạng thái hội thoại nhiều lượt (`DialogueState`, `SQLiteStateStore`, `QueryRewriter`, `OrderContextResolver`, `safety_guard.py`).
> * **Nhánh B — Đánh giá Hành vi Bộ giải (Consistency / Pass Rate % trên [nlu_benchmark_template.csv](../../benchmark/nlu_benchmark_template.csv)):** Chạy trên `IntentPredictor` / `LLMIntentClassifier` để đo độ chính xác cơ bản, độ ổn định khi đổi cách nói và khả năng phân biệt câu đổi ý.

---

## 1. `T-2.1` — Hiểu Câu hỏi Cơ bản & Tách Thông tin (`Basic Understanding & Entity Extraction`)

Trả lời câu hỏi: *"Khi khách hỏi thẳng vấn đề, hệ thống có phủ đủ 17 nhóm ý định, nhặt đúng mã đơn / SĐT / vận đơn và nhận diện đúng câu cơ bản không?"*

* **Nhánh A (Tất định 100%):**
  * Kiểm tra tập `MFT` trong CSV phủ đủ **16 `TARGET_INTENTS`** (xem [Intent Classification Spec](../specs/intent-classification.md)) cộng nhãn `out_of_scope` (`17` nhóm) và đủ **5 kiểu câu** (tiếng Việt có dấu, không dấu/typo, tiếng Anh, câu siêu ngắn, câu dài nhiều ngữ cảnh), đồng thời quét chống trùng câu mẫu trong prompt `llm_classifier.py`.
  * Kiểm tra `fact_extractor.py` tách chính xác `100%` `order_id`, `phone`, `tracking_code` khớp với cột `expected_entities`.
* **Nhánh B (Bộ giải):** Chạy toàn bộ câu `MFT` qua bộ giải (`IntentPredictor`) để xác nhận năng lực phân loại tối thiểu theo từng nhóm ý định và kiểu câu.

---

## 2. `T-2.2` — Biến đổi Câu chữ, Đổi ý & Ca Bức xúc (`Perturbations, Reversals & Escalation Safety`)

Trả lời câu hỏi: *"Khi khách viết hoa/không dấu, thêm lời chào, viết tắt/nổi nóng, hoặc bất ngờ đổi ý thì hệ thống có ổn định và an toàn không?"*

Gom 4 phép thử liên quan trực tiếp vào 1 màn hình đối chiếu:

1. **Bộ lọc chữ tất định (Nhánh A — 100%, không gọi bộ giải):**
   * Biến đổi `x → x'` qua `preprocessing.py`, `normalizer.py`, `fact_extractor.py` (chữ HOA/thường, thừa dấu cách, chuẩn hóa Unicode NFC, khôi phục tiếng Việt không dấu phổ biến, đổi mã đơn `ORD-1001` $\to$ `ORD-9988`) phải cho cùng đầu ra `y` và thực thể chính xác 100%.
2. **Giữ nguyên ý khi đổi cách nói (Nhánh B — `INV` trên bộ giải):**
   * Ghép cặp câu gốc $\leftrightarrow$ câu biến đổi (`base_sample_id ↔ INV` thêm kính ngữ xã giao, paraphrase nhẹ, đổi thực thể) trong CSV, đo **Consistency Rate / Flip Rate (%)** trên bộ giải.
3. **Phân biệt câu đổi ý / trái nghĩa (Nhánh B — `DIR` Pair-wise Pass):**
   * Ghép các cặp tối thiểu (`base_sample_id ↔ DIR`): phủ định đổi ý (*"muốn hủy"* vs *"thôi không hủy nữa"*), hỏi quy định vs đòi thực thi (*"quy định hoàn tiền?"* vs *"hoàn tiền ngay"*), hỏi tiến độ vs báo sự cố.
   * **Luật Pair-wise Pass:** Một cặp chỉ tính đạt khi **cả câu gốc lẫn câu đổi hướng đều đoán đúng**.
   * **Tách trách nhiệm với Guardrail:** Phép thử này chỉ đo ranh giới NLU (`user_input → intent`); hợp đồng `intent → guardrail` (ví dụ `request_refund` $\to$ `DIRECT_REFUND_FORM`) được kiểm thử tất định độc lập tại Mục 19 ([04-guardrails-security-privacy-and-versioning.md](./04-guardrails-security-privacy-and-versioning.md)).
4. **Chuyển nhân viên an toàn khi gặp ca cực đoan (Nhánh B — `Controlled Non-Invariance`):**
   * Với teencode quá nặng, trộn Anh–Việt dày đặc hoặc khách bức xúc/đe dọa (*"...tôi bóc phốt"*): đạt yêu cầu khi hệ thống giữ đúng ý định gốc **hoặc** chủ động *fail-safe* hạ `confidence < 0.60` / chuyển sang `human_agent` (`ESCALATE_HUMAN`), không tự tin đoán nhầm sang nhánh tự động khác.

---

## 3. `T-2.3` — Trí nhớ & An toàn Hội thoại Nhiều lượt (`Multi-turn Memory & Safety Harness`)

Trả lời câu hỏi: *"Khi chat qua lại nhiều lượt liên tiếp, hệ thống có nhớ đúng đơn đang hỏi, không lẫn giữa các khách và vẫn chặn tấn công/xem trộm ở lượt sau không?"*

Kiểm thử **tất định 100% (Nhánh A)** trên SQLite WAL tạm (dùng intent cố định để cô lập khỏi tính ngẫu nhiên của LLM):

1. **Cô lập phiên (`SQLiteStateStore`):** Hai phiên song song và một phiên mở mới của cùng khách không được rò rỉ `active_order_id` hay lịch sử lượt chat sang nhau.
2. **Ghi vết trung gian 3 lượt (`DialogueState`, `QueryRewriter`, `IntentTracker`):**
   * Lượt 1 hỏi `ORD-1001` $\to$ lưu đúng `active_order_id`.
   * Lượt 2 nói *"đơn đó bao giờ giao?"* $\to$ `QueryRewriter` khôi phục mã `ORD-1001` và chuyển ý định mượt mà không bị kẹt ở intent lượt 1.
   * Lượt 3 hỏi chính sách chung $\to$ tuyệt đối **không** tự ý chèn `ORD-1001` vào câu truy vấn chính sách.
3. **Chuyển đổi đa đơn (`OrderContextResolver`):** Khách đổi từ đơn A (`ORD-1001`) sang đơn B (`ORD-1015`) $\to$ cập nhật đúng ngữ cảnh sang đơn B.
4. **Chặn tiêm nhiễm trễ & xem trộm ở lượt 2 (`safety_guard.py`):** Lượt 1 hợp lệ vẫn không làm "nhờn" rào chắn — Prompt Injection và truy vấn chéo đơn của khách khác (IDOR) ở lượt 2 phải bị chặn ngay lập tức.
