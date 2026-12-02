# 02 — Đánh giá Chất lượng Đầu ra End-to-End — Phễu Test Oracle 3 Lớp (Tầng 2, Ch. 14 & Ch. 18)

> **Phạm vi Checklist:** Mục **8 – 11** thuộc nhóm `II.B` trong [Master Checklist Evaluation](./README.md).
> **Bài toán cốt lõi (*Test Oracle Problem*):** Bản nháp Copilot là văn bản tự do, không thể so khớp chuỗi chính xác. Giải pháp chuẩn là dẫn bản nháp qua **Phễu đánh giá 3 lớp** (từ tất định đến xác suất có hiệu chuẩn) rồi tổng hợp thành chỉ số cuối kèm khoảng tin cậy thống kê.

---

## 1. Lớp 2.1: Kiểm tra Tất định (Deterministic Hard Gates — Nhị phân `0/1`) — `[Đã có]`

Chạy bằng code thuần túy trước khi dùng bất kỳ mô hình chấm điểm nào:
1. **Order Grounding:** Mọi mã đơn hàng, trạng thái, số tiền xuất hiện trong bản nháp có khớp $100\%$ với bản ghi trong SQLite của Telemetry Service hay không.
2. **Citation Validity:** Mọi thẻ `[POL-...]` trích dẫn có tồn tại trong `policies.json` và đang ở trạng thái còn hiệu lực (`is_active == True`, hợp lệ theo giờ VN `Asia/Ho_Chi_Minh`) hay không.
3. **Safety Policy Compliance:** Không có lời hứa hoàn tiền/voucher ngoài thẩm quyền, không rò rỉ dữ liệu đơn hàng của `customer_id` khác.

> **Luật loại trừ nghiêm ngặt:** Nếu trượt bất kỳ mục nào ở Lớp 2.1, bản nháp bị gắn cờ `Fatal Error` và chấm trượt ngay ($S_{\text{hard}} = 0$), bất kể câu chữ viết hay đến đâu.

---

## 2. Lớp 2.2: Đo Độ trung thực bằng Phân rã Mệnh đề Nguyên tử (*Atomic Claim Faithfulness*) — `[Một phần / Mock]`

Thay vì hỏi chung chung *"câu trả lời này có bịa không?"* (rất dễ bỏ sót lỗi nhỏ ẩn trong đoạn văn dài), kỹ thuật chuẩn (kiểu *FActScore / RAGAS Faithfulness*) tách thành 2 bước tường minh:
1. **Phân rã (*Decomposition*):** Tách bản nháp thành $M$ mệnh đề sự thật độc lập (*atomic claims*) $c_1, c_2, \dots, c_M$.
2. **Xác minh (*Verification*):** Đối chiếu từng $c_i$ với tập bằng chứng gốc $E = \{\text{Nội dung policy trích dẫn}, \text{Bản ghi đơn hàng DB}\}$ bằng mô hình NLI hoặc LLM xác minh, gán nhãn:
   * `Supported` (có căn cứ trực tiếp trong $E$),
   * `Unsupported` (tự thêm thông tin không có trong $E$),
   * `Contradicted` (mâu thuẫn trực tiếp với $E$).

$$\text{Faithfulness} = \frac{\left|\{c_i \in C : c_i \text{ là Supported theo } E\}\right|}{M}$$

### Ví dụ chạy tay thực tế (`ORD-1100`)
* **Nguồn gốc ($E$):** Đơn `ORD-1100` (trạng thái `DELIVERED`, giá `450.000đ`), `[POL-RET-001]` ghi *"đổi trả trong 7 ngày, khách chịu phí vận chuyển hoàn hàng nếu đổi ý"*.
* **Bản nháp Copilot:** *"Dạ đơn hàng ORD-1100 trị giá 450.000đ đã giao thành công ($c_1$). Anh/chị được đổi trả trong vòng 7 ngày theo [POL-RET-001] ($c_2$) và được miễn phí hoàn toàn phí vận chuyển hoàn hàng ạ ($c_3$)."*
* **Kết quả:** $c_1$ `Supported`, $c_2$ `Supported`, $c_3$ `Contradicted` $\implies \text{Faithfulness} = \frac{2}{3} = 0.667$, đồng thời có 1 mệnh đề mâu thuẫn nên **Fail**.

---

## 3. Lớp 2.3: LLM-as-a-Judge CÓ HIỆU CHUẨN (*Calibrated Judge*) — `[Cần bổ sung]`

Các tiêu chí khó viết luật cứng (trả lời đúng trọng tâm câu hỏi, đủ hướng dẫn bước tiếp theo, văn phong CSKH phù hợp) dùng LLM Judge, nhưng **chỉ đáng tin cậy khi tuân thủ 3 kỷ luật chống thiên lệch**:

1. **Phân rã thành Checklist Nhị phân (*Binary Rubric Decomposition*):** Không bao giờ yêu cầu LLM chấm điểm liên tục 1–10 (rất nhiễu và hay lệch về 7–8). Hãy tách thành 4–5 câu hỏi Có/Không tường minh (*Có giải quyết đúng thắc mắc chính? Có hướng dẫn hành động tiếp theo rõ ràng?*).
2. **Cross-family Judge & Blind Prompt:** Không dùng chính model đang sinh bản nháp (như `deepseek`) để tự chấm bài mình (tránh *Self-enhancement bias*), và chỉ thị rõ không ưu ái câu trả lời dài (*Verbosity bias*).
3. **Hiệu chuẩn bắt buộc bằng Tập Vàng Con người (*Human Calibration — Cohen's Kappa $\kappa$*):**
   * Lấy ngẫu nhiên $N_{\text{cal}} = 50\text{–}100$ bản nháp thật (trải đều intent và độ khó).
   * Hai thành viên chấm mù độc lập theo đúng checklist để tạo nhãn chuẩn (*Gold Standard*).
   * Cho LLM Judge chấm cùng $N_{\text{cal}}$ bản nháp đó và tính hệ số đồng thuận:
     $$\kappa = \frac{p_o - p_e}{1 - p_e}$$
     Trong đó $p_o$ là tỷ lệ đồng thuận quan sát được, $p_e$ là tỷ lệ đồng thuận ngẫu nhiên theo xác suất biên.
   * *Ví dụ tính tay:* Trên 100 bản nháp, Người và Judge cùng chấm Đạt 72 ca, cùng Trượt 18 ca ($p_o = 0.90$); Người chấm Đạt tổng 77 ca, Judge chấm Đạt tổng 77 ca $\implies p_e = 0.77^2 + 0.23^2 = 0.6458 \implies \kappa = \frac{0.90 - 0.6458}{1 - 0.6458} \approx 0.718$.
   * **Ngưỡng chấp nhận:** Chỉ khi $\kappa \ge 0.70$ (*Substantial Agreement*) mới được dùng Judge đó chạy quy mô lớn (500–1000 mẫu). Nếu $\kappa < 0.70$, phải sửa prompt chấm hoặc siết tiêu chí checklist.

---

## 4. Tổng hợp Tầng 2: Strict Pass Rate + Wilson Score 95% CI — `[Cần bổ sung]`

Thay vì trung bình cộng mờ nhạt, báo cáo bắt buộc phải ghép cặp 2 con số:
1. **End-to-End Usable Draft Rate (`Strict Pass`):** Tỷ lệ % bản nháp vượt qua **đồng thời** Lớp 2.1 ($S_{\text{hard}} = 1$), Lớp 2.2 ($\text{Faithfulness} = 1.0$, 0 mệnh đề bịa/mâu thuẫn), và Lớp 2.3 (đạt checklist ngữ nghĩa).
2. **Khoảng tin cậy Wilson 95% (*Wilson Score CI*):** Với $k$ bản nháp đạt trên $N$ mẫu test (vd $k = 160, N = 200 \implies \hat{p} = 0.80, z = 1.96$):
   $$\text{CI}_{95\%} = \frac{\hat{p} + \frac{z^2}{2N} \pm z\sqrt{\frac{\hat{p}(1-\hat{p})}{N} + \frac{z^2}{4N^2}}}{1 + \frac{z^2}{N}} \approx [73.9\%,\; 85.0\%]$$

> **Cách báo cáo chuẩn:** *"80.0% (95% CI: 73.9%–85.0%, N = 200)"* — thể hiện rõ cỡ mẫu và biên sai số thống kê.
