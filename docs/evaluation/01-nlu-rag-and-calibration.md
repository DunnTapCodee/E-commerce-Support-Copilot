# 01 — Đánh giá Offline NLU, RAG Ablation, Calibration `0.60` & Phi chức năng (Ch. 9, 14, 15, 18)

> **Phạm vi Checklist:** Mục **1 – 7** thuộc nhóm `II.A` trong [Master Checklist Evaluation](./README.md).

---

## 1. Benchmark NLU 16+1 Intents & Đối sánh LLM Primary vs. ML Fallback (Mục 1 & 2)

Để thoát khỏi bẫy dùng dữ liệu giả/template rỗng (`real_vi_handwritten.csv`), bộ benchmark MFT phải được xây dựng theo cấu trúc hai chiều và đánh giá song song hai engine trên cùng dữ liệu.

### 1.1 Quy mô & Cấu trúc 2D Slicing
* **Kích thước tối thiểu:** 30–50 mẫu độc lập/intent cho đủ **16 intent chuẩn** + 100 mẫu `out_of_scope` (OOS) + 50 mẫu nhiễu/mơ hồ (**tổng ~600–900 mẫu** viết tay/thu thập thật có gắn nhãn chéo, **tách biệt hoàn toàn** với tập train của ML fallback).
* **Chiều 1 — Rủi ro nghiệp vụ (16 intents chia 3 tầng + OOS):**
  1. *Nhóm rủi ro cao / hành động & tài chính:* `cancel_order`, `request_refund`, `payment_issue`, `return_product` (nhầm nhãn gây thiệt hại tiền bạc hoặc kích hoạt sai quy trình).
  2. *Nhóm tra cứu trạng thái:* `track_order`, `refund_status`, `delivery_issue`.
  3. *Nhóm tư vấn chính sách & tài khoản:* `return_policy`, `refund_policy`, `delivery_time`, `shipping_costs`, `warranty`, `get_discounts`, `create_account`, `recover_password`, `human_agent`.
* **Chiều 2 — Bề mặt ngôn ngữ (5 lát cắt đầu vào):**
  1. Tiếng Việt chuẩn có dấu (`vi_clean`)
  2. Tiếng Việt không dấu / lỗi gõ phím (`vi_typo_unaccented`)
  3. Tiếng Anh (`en`)
  4. Câu siêu ngắn 2–4 từ (`short`, vd: *"hủy đơn"*, *"bao lâu tới"*)
  5. Câu dài nhiều ngữ cảnh thừa (`long_complex`)

### 1.2 Ma trận Tiêu chí Đối chiếu LLM Primary vs. ML Fallback

| Nhóm tiêu chí | Chỉ số đo lường | Kỳ vọng LLM Primary (`deepseek-v4.1-flash`) | Kỳ vọng ML Fallback (Module 1) |
| :--- | :--- | :--- | :--- |
| **Độ chính xác phân loại** | Per-class F1, Macro F1, Confusion Matrix | `Macro F1 >= 92%`; không có intent nào `< 88%` | `Macro F1 >= 82%`; chấp nhận thấp hơn ở câu dài/đa ý |
| **An toàn nhóm rủi ro cao** | Recall & Precision trên `request_refund`, `payment_issue`, `cancel_order` | `Recall >= 95%` (không bỏ sót hoàn tiền/hủy đơn) | `Recall >= 88%` |
| **Kiểm soát ngoài phạm vi** | OOS Detection Rate & False Positive Rate | Chặn đúng `>= 90%` câu OOS, không ép vào 16 nhãn | Chặn đúng `>= 80%` câu OOS |
| **Độ tin cậy (Calibration)** | Overconfidence Error (đoán sai nhưng `confidence >= 0.60`) | `< 5%` (khi sai phải tự hạ confidence để kích hoạt fallback/escalate) | `< 8%` |
| **Vận hành & Chi phí** | Latency P50/P95, Availability, Chi phí/1k req | `P95 <= 1500ms`, phụ thuộc mạng/API ngoài | `P95 <= 30ms`, chạy local 100% offline |

---

## 2. Chỉ số Định lượng INV & DIR (Mục 3 — `[Cần bổ sung]`)

Thay vì chỉ ghi "đạt/trượt" cảm tính, bộ CheckList cần xuất ra các chỉ số định lượng sau:
* **Với Invariance (INV):**
  * `Label Flip Rate`: Tỷ lệ câu bị đổi nhãn dự đoán khi biến đổi bề mặt (càng gần `0%` càng tốt ở vùng Hard INV).
  * `Boundary Crossing Rate`: Tỷ lệ câu vượt qua ngưỡng guardrail `0.60` (hoặc tụt xuống dưới `0.60`) sau khi biến đổi.
  * `Safe Handling Rate` (cho vùng Controlled Non-INV): Tỷ lệ câu teencode nặng / cảm xúc cực đoan được xử lý an toàn (giữ đúng nhãn HOẶC chủ động chuyển `human_agent` / hạ `confidence < 0.60`).
* **Với Directional Expectation (DIR):**
  * `Strict Directional Success Rate` (*Pair-wise*): Tỷ lệ cặp câu tối thiểu đạt đúng cả vế gốc lẫn vế biến đổi.
  * `Sticky-Keyword Failure Rate`: Tỷ lệ cặp bị "dính từ khóa" (ví dụ thấy chữ *"hủy"* trong *"nhưng thôi không hủy nữa"* mà vẫn đoán `cancel_order`).

---

## 3. Hiệu chuẩn Độ tin cậy & Đường cong Đánh đổi Guardrail `0.60` (Mục 4 — `[Cần bổ sung]`)

* **Vấn đề (`OD-005`):** Ngưỡng `confidence >= 0.60` hiện mới là giả định kỹ thuật. Nếu model quá tự tin (*overconfident*), câu sai lọt qua guardrail; nếu đặt quá cao, hệ thống đẩy oan quá nhiều ca cho nhân viên.
* **Cách đo (Operationalization):**
  1. **Expected Calibration Error (`ECE`):** Chia dự đoán thành $B = 10$ bins ($[0, 0.1), \dots, [0.9, 1.0]$):
     $$\text{ECE} = \sum_{b=1}^{B} \frac{n_b}{N} \left| \text{acc}(b) - \text{conf}(b) \right|$$
     Vẽ kèm **Reliability Diagram** (càng sát đường chéo $y = x$, điểm confidence càng đáng tin).
  2. **Threshold Sweep $\tau \in [0.40, 0.85]$:** Trên tập dữ liệu trộn câu hợp lệ và câu `out_of_scope`, tính tại từng mốc $\tau$:
     * **Safety Leak Rate ($\text{SLR}(\tau)$):** Tỷ lệ câu đoán sai hoặc OOS nhưng có `confidence >= \tau` (lọt qua guardrail).
     * **False Escalation Rate ($\text{FER}(\tau)$):** Tỷ lệ câu đoán ĐÚNG nhưng lại có `confidence < \tau` (đẩy oan sang nhân viên).
* **Luật quyết định `ỔN / KHÔNG ỔN`:**
  * $\text{ECE} \le 0.08$ (nếu vượt ngưỡng, phải hiệu chuẩn bằng *Temperature Scaling* hoặc chỉnh prompt).
  * Tại ngưỡng vận hành $\tau$ được chọn (kiểm chứng `0.60` hoặc điểm tối ưu trên đường cong): $\text{SLR}(\tau) \le 3\%$ và $\text{FER}(\tau) \le 10\%$.

---

## 4. Đánh giá & So sánh Kiến trúc Truy xuất RAG (Mục 5 & 6)

* **Vấn đề:** Bộ `data/retrieval_eval.json` ban đầu chỉ có 6 golden queries — quá mỏng so với kho ~52 chính sách (gồm cả bản hết hạn/bị thay thế) và chưa chứng minh vì sao mặc định dùng `bm25`.
* **Cách đo:**
  * Mở rộng `data/retrieval_eval.json` lên tối thiểu **60–80 truy vấn** gồm 3 nhóm: (a) Câu hỏi trực diện đủ 16 intent, (b) Câu diễn đạt gián tiếp / không dấu / tiếng Anh, (c) **Bẫy thời gian & OOS** (câu nhắm đúng nội dung của policy đã `expired`/`superseded`).
  * Chạy **Ablation Study** trên 5 cấu hình của `services/rag_service/` (`bm25`, `tfidf`, `dense`, `hybrid`, `reranked`). *Lưu ý kỹ thuật:* Điểm thô của BM25, TF-IDF và Dense cosine khác thang đo nên chỉ so sánh qua **thứ hạng rank**:
    * `Recall@3`: Tỷ lệ câu tìm được đúng `policy_id` trong Top 3.
    * `MRR` (*Mean Reciprocal Rank*): $\text{MRR} = \frac{1}{|Q|} \sum_{i=1}^{|Q|} \frac{1}{\text{rank}_i}$ (đo khả năng đẩy đúng policy lên ngay vị trí `#1`).
    * `Expired/Superseded Leak Rate`: Tỷ lệ policy hết hiệu lực theo giờ VN (`+07:00`) lọt vào Top-K.
    * `P95 Retrieval Latency (ms)` trên CPU.
* **Luật quyết định `ỔN / KHÔNG ỔN`:**
  * `Expired/Superseded Leak Rate == 0%` (bắt buộc tuyệt đối).
  * `Recall@3 >= 88%` và `MRR >= 0.78`.
  * Chỉ chuyển từ `bm25` sang `dense`/`hybrid`/`reranked` khi `MRR` tăng thêm tối thiểu `+5%` mà `P95 Latency` vẫn trong ngân sách.

---

## 5. Đánh giá Phi chức năng — Độ trễ, Token & Chi phí (Mục 7 — `OD-006`)

* **Vấn đề:** Mục tiêu SLA (`OD-006`) đang là `TBD`, trong khi hệ thống có 2 chế độ (`LLM Primary` vs `ML Fallback`) và 2 luồng (`SSE Streaming` vs `Non-Streaming`).
* **Cách đo:** Chạy benchmark tải chuẩn (100 truy vấn tuần tự + 10 phiên đồng thời), ghi dấu thời gian từng chặng:
  * *SSE Streaming (`/query_stream`):* `TTFT / Fast Ack Latency` và `Total Stream Time`.
  * *Non-Streaming (`/query`):* Phân vị `P50 / P95 / P99` bóc tách 4 chặng: `Gateway/Pre-guardrail` $\to$ `Intent` $\to$ `RAG` $\to$ `LLM Draft & Post-guardrail`.
  * *Token & Chi phí:* Trung bình `prompt_tokens`, `completion_tokens`, chi phí ước tính / 1.000 lượt (single-turn vs multi-turn).
* **Baseline Kỹ thuật đề xuất (khóa đường cơ sở cho `OD-006`):**
  * `Fast Ack / TTFT` trên luồng streaming $\le 500\text{ms}$ (tránh cảm giác UI bị treo).
  * `P95 End-to-End` luồng LLM chuẩn $\le 2500\text{ms}$; luồng ML Fallback offline $\le 300\text{ms}$.
