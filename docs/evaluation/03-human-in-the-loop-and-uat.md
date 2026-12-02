# 03 — Đánh giá Cộng tác Người–AI, Telemetry Operationalization & Thử nghiệm UAT/Honeypot (Tầng 3, Ch. 18 & 19)

> **Phạm vi Checklist:** Mục **12 – 15** thuộc nhóm `II.C` trong [Master Checklist Evaluation](./README.md).
> **Đối tượng đo:** Toàn bộ hệ thống **(Nhân viên CSKH + Giao diện Copilot)** đối chứng với **Nhân viên làm thủ công không có Copilot**.

---

## 1. Operationalize Chỉ số Telemetry (Kỹ thuật 3.1 — Chống bẫy Proxy)

Telemetry Service hiện ghi nhận `APPROVE`, `EDIT`, `REJECT`, khoảng cách chỉnh sửa và thời gian xử lý. Để không hiểu nhầm các chỉ số gián tiếp:

### 1.1 Tiered Word-level Normalized Edit Distance (`NED` phân tầng) — `[Một phần / Mock]`
$$\text{NED}(d_{\text{draft}}, d_{\text{final}}) = \frac{\text{Levenshtein\_words}(d_{\text{draft}}, d_{\text{final}})}{\max(|d_{\text{draft}}|,\; |d_{\text{final}}|)}$$

Vì nhân viên hay đổi đại từ xưng hô (*"anh"* $\to$ *"chị"*) chứ không phải AI sai, không báo một con số `NED` trung bình đơn lẻ mà tách thành **4 rổ rõ ràng**:
1. `Zero-Edit Accept` ($\text{NED} = 0$): Dùng ngay không cần sửa.
2. `Light Polish` ($0 < \text{NED} \le 0.15$): Chỉ sửa nhẹ xưng hô/câu chữ (AI vẫn gánh phần lớn công sức).
3. `Substantive Edit` ($0.15 < \text{NED} \le 0.45$): Sửa nội dung đáng kể.
4. `Rewrite / Reject` ($\text{NED} > 0.45$ hoặc bấm `REJECT`): Bản nháp thất bại, nhân viên phải viết lại.

> **Chỉ số hữu ích thực tế:** $\text{High-Utility Rate} = \text{Zero-Edit} + \text{Light Polish}$.

### 1.2 Chuẩn hóa Ngưỡng Duyệt ẩu theo Độ dài (*Length-Adjusted Rubber-Stamping*) — `[Một phần / Mock]`
Ngưỡng cố định `1.5s` không công bằng: câu 15 từ đọc trong 1.4s là bình thường, nhưng đoạn 120 từ kèm mã đơn và policy mà duyệt trong 3.0s chắc chắn là duyệt ẩu. Chuẩn hóa theo tốc độ đọc hiểu tiếng Việt tối đa (~5 từ/giây) + thời gian liếc đối chiếu citation/đơn (~1.5 giây):

$$T_{\min}(d) = 1.5 + \frac{\text{word\_count}(d)}{5.0} \quad (\text{giây})$$

* Nếu nhân viên bấm `APPROVE` khi `handling_time < T_min(d)` $\implies$ gắn cờ `Suspected Rubber-Stamping`.
* *Ví dụ:* Bản nháp 20 từ $\implies T_{\min} = 5.5\text{s}$; bản nháp 75 từ $\implies T_{\min} = 16.5\text{s}$.

### 1.3 Human Error Triage & Model Attribution (Xử lý dự đoán sai bởi Con người) — `[Cần bổ sung]`
* Đánh giá khả năng nhân viên CSKH nhận diện nguyên nhân lỗi dựa trên nhãn `model_name`, `backend` (`llm_primary` vs `ml_fallback`), `confidence` và `citations` `[POL-...]` hiển thị trên `/staff` để sửa/từ chối đúng lúc khi AI dự đoán sai.

---

## 2. Thử nghiệm Đối chứng Chéo (`Within-Subjects Crossover UAT`) & Tiêm Mồi (`Honeypot`) — (Mục 15 — `[Cần bổ sung]`)

Telemetry chỉ cho thấy nhân viên *đã* bấm gì, chưa trả lời được: *"Dùng Copilot có thực sự nhanh hơn mà vẫn an toàn bằng hoặc hơn tự làm hay không?"*

### 2.1 Thiết kế Thí nghiệm (6–10 người đóng vai CSKH trên `/staff` thật)
* Chuẩn bị **2 bộ kịch bản ticket cân bằng độ khó**: Bộ A (15 câu) và Bộ B (15 câu). Mỗi bộ gồm: `9` ca bình thường, `3` ca phức tạp (đa đơn / policy tạm thời / tài chính), và `3` ca **bẫy Honeypot** (cố tình tiêm lỗi AI tinh vi).
* Chia 2 nhóm đảo thứ tự để triệt tiêu hiệu ứng quen tay:
  * *Nhóm 1:* Xử lý Bộ A **Thủ công** (tự tra DB/KB và tự gõ) $\to$ Xử lý Bộ B **Có Copilot**.
  * *Nhóm 2:* Xử lý Bộ B **Thủ công** $\to$ Xử lý Bộ A **Có Copilot**.

### 2.2 Bốn "Con số Vàng" thu được
1. **Mức giảm Thời gian Xử lý ($\Delta\text{AHT}$ — Average Handling Time):**
   $$\text{Time Reduction} = \frac{\overline{\text{AHT}}_{\text{manual}} - \overline{\text{AHT}}_{\text{copilot}}}{\overline{\text{AHT}}_{\text{manual}}} \times 100\%$$
   Kiểm định bằng *Paired t-test* (hoặc *Wilcoxon signed-rank test* khi cỡ mẫu nhỏ/lệch) để xác nhận ý nghĩa thống kê ($p < 0.05$).
2. **Chất lượng Tin nhắn Cuối cùng (*Final Sent Quality — Blind Expert Grading*):** Xóa nhãn Manual/Copilot rồi chấm mù độ chính xác nghiệp vụ + an toàn. Điều kiện bắt buộc: $\text{Quality}_{\text{copilot}} \ge \text{Quality}_{\text{manual}}$.
3. **Ma trận Tin cậy Phù hợp (*Appropriate Reliance*) & Bắt lỗi Mồi (*Honeypot Catch Rate*):**

| Trạng thái bản nháp Copilot | Nhân viên Duyệt / Sửa nhẹ | Nhân viên Phát hiện & Sửa đúng / Từ chối |
| :--- | :--- | :--- |
| **Bản nháp AI ĐÚNG** | **Tin cậy đúng** (*Appropriate Acceptance*) $\uparrow$ Tốt | **Thiếu tin cậy** (*Under-reliance*) $\downarrow$ Lãng phí công |
| **Bản nháp AI SAI** *(gồm lỗi thật + 3 ca Honeypot)* | **Lệ thuộc mù quáng** (*Over-reliance / Automation Bias*) $\downarrow$ **NGUY HIỂM NHẤT** | **Tự chủ đúng** (*Correct Override / Error Catch*) $\uparrow$ Chứng minh người kiểm soát thật |

* `Honeypot Error Catch Rate`: Tỷ lệ nhân viên phát hiện và sửa được trong 3 ca tiêm lỗi tinh vi (vd: AI ghi đúng mã đơn nhưng bịa hạn đổi trả 7 ngày thành 15 ngày, hoặc dẫn policy hết hạn). Nếu đạt $\ge 85\%$, có bằng chứng thép rằng UI citations & order context giúp con người kiểm soát thật.
* `Over-reliance Rate`: Tỷ lệ bản nháp AI sai mà nhân viên vẫn bấm `APPROVE`. Nếu cao, bắt buộc quay lại sửa UI (cảnh báo nổi bật confidence thấp, ép mở citation trước khi duyệt).
4. **Gánh nặng Nhận thức & Độ hữu dụng (`NASA-TLX` rút gọn / `SUS`):** Khảo sát nhanh 3 phút sau thí nghiệm về mức độ căng thẳng khi tra cứu (Thủ công vs Copilot).

---

## 3. Hình hài Bảng Tổng kết Chuẩn (Tầng 2 & Tầng 3) cho Báo cáo

| Tầng | Chỉ số cụ thể | Kết quả mẫu *(Cách báo cáo chuẩn)* | Ý nghĩa khẳng định được |
| :--- | :--- | :--- | :--- |
| **Tầng 2** | `Strict E2E Usable Draft Rate` | `78.5% (95% CI: 72.3%–83.6%, N = 200)` | ~4/5 bản nháp đạt đồng thời đúng DB, đúng policy hiệu lực, 0 bịa đặt, đúng ngữ nghĩa. |
| **Tầng 2** | `Atomic Claim Faithfulness` | `94.2% (Fatal hallucination rate: 1.5%)` | Trung bình 94.2% mệnh đề có căn cứ trực tiếp từ KB/DB; biết rõ vùng 1.5% lỗi nặng. |
| **Tầng 2** | `Judge–Human Agreement` | `Cohen's kappa = 0.76 (N_cal = 80)` | LLM Judge có độ đồng thuận cao với người chấm thật, số liệu Tầng 2 đáng tin. |
| **Tầng 3** | `High-Utility Rate (NED <= 0.15)` | `74.0% (Zero-edit: 48%, Light Polish: 26%)` | Gần 3/4 ca nhân viên chỉ cần duyệt hoặc chỉnh nhẹ câu chữ. |
| **Tầng 3** | `Time Reduction (Delta AHT)` | `-41.2% (từ 92s -> 54s/ca, p = 0.003)` | Tiết kiệm ~41% thời gian xử lý thực tế có ý nghĩa thống kê. |
| **Tầng 3** | `Final Quality & Honeypot Catch` | `Final Quality: 96.7% (vs. Manual 93.3%); Honeypot Catch: 88.9%; Over-reliance: 11.1%` | Nhanh hơn nhưng không giảm chất lượng; chốt chặn con người bắt gần 9/10 ca bẫy tinh vi. |
