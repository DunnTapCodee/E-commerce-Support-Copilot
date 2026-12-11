# Phân tích Kết quả Đánh giá Mới Giữa Các Mô hình Phân loại Ý định (NLU)

> Tài liệu tổng hợp và phân tích định lượng dựa trên kết quả chạy thực tế bộ kiểm chuẩn **100 mẫu do con người kiểm duyệt** (`benchmark/nlu_benchmark_template.csv` — `human_100`).

---

## 1. Bối cảnh và Nguyên tắc Đánh giá Công bằng

Trong đợt nâng cấp vừa qua, nhóm đã bổ sung các mô hình Transformer fine-tune từ Kaggle được lượng tử hóa sang **ONNX INT8** (`xlmr_vi_direct`, `roberta`, `distilroberta`, `bert`) để thay thế dần cho mô hình tuyến tính cổ điển (`TF-IDF + LogisticRegression NumPy`) trong vai trò **ML Fallback / Local NLU Engine** của `intent_service`.

Tuy nhiên, có một khác biệt quan trọng về tập nhãn giữa hai thế hệ mô hình:
- **LLM Primary (`deepseek-v4-flash`)** và **TF-IDF Baseline** được thiết kế trên đủ **17 nhãn chuẩn** của hệ thống (`16` nhãn nghiệp vụ + `out_of_scope`).
- **4 mô hình Transformer mới** được nhóm DS huấn luyện trên **15 nhãn**: giữ `13` nhãn nghiệp vụ cốt lõi + `out_of_scope` + `other_ecommerce`, nhưng **không có 3 nhãn** `warranty` (5 mẫu), `create_account` (4 mẫu) và `recover_password` (5 mẫu).

Nếu giữ nguyên toàn bộ 100 mẫu để tính điểm cho mô hình mới, 14 mẫu thuộc 3 nhãn chưa từng xuất hiện trong tập train sẽ mặc định bị tính 0% F1, làm trần Macro-F1 bị kéo xuống giả tạo dù mô hình không sai về năng lực học. Vì vậy, báo cáo này áp dụng **hai góc nhìn song song**:
1. **Đánh giá công bằng trên tập giao 14 nhãn chung (86/100 mẫu)** để đo đúng năng lực thực chất giữa các mô hình.
2. **Ghi nhận đầy đủ điểm trên toàn bộ 17 nhãn (100/100 mẫu)** để phản ánh trung thực độ phủ nghiệp vụ hiện tại của hệ thống.

---

## 2. Bảng So sánh Tổng quan Các Mô hình (86 mẫu / 14 nhãn chung)

| Mô hình | Độ phủ nhãn | Accuracy (86 mẫu) | Macro-F1 (86 mẫu) | High-Risk Core Recall | Pure OOS Detection | INV Label Flip (↓) | DIR Strict Success (↑) | Overconfidence ≥ 0.60 (↓) | ECE Calibration (↓) | CPU P95 Latency | Full 17 nhãn (Acc / Macro-F1) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **LLM Primary (`deepseek-v4-flash`)** | 17/17 | 98.84% | **99.32%** | 100.00% | 94.44% | 0.00% | 100.00% | 0.00% | 0.0630 | 10,191.95 ms | 99.0% / 99.4% |
| **ONNX Router: XLM-R + RoBERTa** | 14/17 | **82.56%** | **87.04%** | **93.33%** | **61.11%** | **9.09%** | **68.75%** | **12.79%** | 0.0588 | 45.28 ms | 71.0% / 68.9% |
| **ONNX Router: XLM-R + BERT** | 14/17 | **82.56%** | **87.04%** | **93.33%** | **61.11%** | **9.09%** | **68.75%** | **12.79%** | **0.0567** | 57.15 ms | 71.0% / 68.9% |
| **ONNX Router: XLM-R + DistilRoBERTa** | 14/17 | 81.40% | 86.72% | **93.33%** | 55.56% | **9.09%** | **68.75%** | 13.95% | 0.0693 | 49.38 ms | 70.0% / 68.6% |
| **ONNX Đơn lẻ: XLM-R Only** | 14/17 | 81.40% | 86.29% | **93.33%** | 55.56% | **9.09%** | **68.75%** | 13.95% | 0.0687 | **41.41 ms** | 70.0% / 68.2% |
| **TF-IDF + LogReg (Baseline cũ)** | 17/17 | 67.44% | 66.80% | 60.00% | 55.56% | 45.45% | 43.75% | 4.65% | 0.2126 | **0.40 ms** | 68.0% / 67.7% |

---

## 3. Phân tích Chi tiết Theo Từng Trục So sánh

### 3.1. Bước nhảy vọt từ TF-IDF Baseline lên ONNX Transformer (`XLM-R + RoBERTa`)
Khi đặt trên cùng mặt bằng **86 mẫu / 14 nhãn chung**, kiến trúc ONNX Transformer mới tạo ra bước cải thiện vượt bậc so với TF-IDF cũ:
- **Chất lượng phân loại tổng thể**: Accuracy tăng từ **67.44% → 82.56%** (`+15.12%`), Macro-F1 tăng từ **66.80% → 87.04%** (`+20.24%`). Trong 86 mẫu, mô hình mới thắng tuyệt đối ở **18 câu** mà TF-IDF sai (TF-IDF chỉ thắng lại ở **5 câu**).
- **An toàn với nhóm tác vụ rủi ro tài chính (`High-Risk Core Recall`)**: Nhảy từ **60.00% → 93.33%** (`+33.33%`). TF-IDF thường nhầm lẫn giữa các intent gần từ khóa (ví dụ nhầm `request_refund` thành `refund_status` hoặc `return_product` trong các câu `NLU-006`, `NLU-026`, `NLU-037`), trong khi `xlmr_vi_direct` phân biệt rất chắc chắn với độ tự tin `0.95`.
- **Chống nhiễu ngôn ngữ (`INV` & lát cắt bề mặt)**:
  - Tỉ lệ lật nhãn khi câu bị bỏ dấu hoặc viết sai chính tả (`INV Label Flip Rate`) giảm mạnh **5 lần**, từ **45.45% xuống 9.09%**.
  - Riêng trên lát cắt tiếng Việt không dấu/typo (`vi_typo_unaccented`), độ chính xác tăng từ **64.29% → 92.86%**.
- **Khả năng hiểu câu đảo chiều ý (`DIR`)**: Tăng từ **43.75% → 68.75%**, giúp giảm tình trạng "dính từ khóa cũ" ở các câu dài nhiều vế.
- **Độ tin cậy xác suất (`ECE Calibration`)**: Nhờ có Temperature Scaling trong `meta.json`, sai số hiệu chuẩn ECE giảm từ **0.2126 → 0.0588** — thậm chí tốt hơn cả LLM Primary (`0.0630`).

### 3.2. So sánh nội bộ 4 cấu hình ONNX mới (Vì sao chọn `XLM-R + RoBERTa`?)
Cả 4 cấu hình đều dùng `xlmr_vi_direct` cho nhánh tiếng Việt nên đạt điểm tương đương ở phần lớn các nhãn tiếng Việt (`shipping_costs`, `return_policy`, `refund_policy`, `get_discounts` đều đạt **100% F1**). Điểm khác biệt nằm ở nhánh `en` (khi `LanguageRouter` định tuyến câu tiếng Anh hoặc câu không dấu ngắn):
- **`XLM-R + RoBERTa` vs `XLM-R + BERT`**: Cùng đạt **87.04% Macro-F1** và **82.56% Accuracy**, nhưng **`RoBERTa` nhanh hơn ở P95** (`45.28 ms` so với `57.15 ms`).
- **`XLM-R + RoBERTa` vs `XLM-R + DistilRoBERTa` & `XLM-R Only`**: `XLM-R + RoBERTa` nhỉnh hơn ở độ chính xác (`82.56%` vs `81.40%`), khả năng bắt `Pure OOS` (`61.11%` vs `55.56%`) và `vi_typo_unaccented` (`92.86%` vs `85.71%`). Đặc biệt ở câu không dấu ngắn bị đẩy qua nhánh `en` như `NLU-041` (*"phi gui xe may qua dem o ben xe Mien Dong tinh sao vay ban"*), `RoBERTa` nhận đúng `out_of_scope`, còn `DistilRoBERTa` và `XLM-R Only` bị trượt.
- **Kết luận lựa chọn**: **`XLM-R (VI) + RoBERTa (EN)`** là cấu hình cân bằng tốt nhất giữa độ chính xác, khả năng lọc OOS và tốc độ CPU (~45 ms P95).

### 3.3. Đối chiếu `XLM-R + RoBERTa` với `LLM Primary (deepseek-v4-flash)`
- **Về độ chính xác ngữ nghĩa sâu**: LLM vẫn dẫn đầu (**99.32%** vs **87.04%** Macro-F1). Khoảng cách **12.28%** tập trung vào 2 nhóm ca khó:
  1. **Câu đảo chiều phức tạp (`DIR`)**: Ví dụ `NLU-004` (*"Tôi định hủy đơn ORD-1002 nhưng thôi không hủy nữa, xem bao giờ giao hộ tôi"*), LLM hiểu đúng `delivery_time` (0.97), trong khi `XLM-R` vẫn bị dính từ khóa `"hủy đơn"` và dự đoán `cancel_order` (0.95).
  2. **Phân biệt `out_of_scope` với `other_ecommerce`**: Một số câu ngoài sàn như `NLU-033` (*tắt thông báo Zalo*), `NLU-036` (*nấu ăn*) hay `NLU-042` (*hủy lịch làm căn cước*) bị `XLM-R` đẩy vào `other_ecommerce` hoặc `cancel_order` với độ tự tin cao, khiến **Overconfidence Error ($\ge 0.60$)** của `XLM-R + RoBERTa` ở mức **12.79%** (so với **0.00%** của LLM).
- **Về độ trễ và chi phí vận hành**: `XLM-R + RoBERTa` nhanh hơn **> 220 lần** ở P95 (**45.28 ms** so với **10,191.95 ms** của LLM) và **chi phí API = 0đ**, hoạt động hoàn toàn offline trên CPU.

---

## 4. Hạn chế Hiện tại và Hướng Hoàn thiện Tiếp theo

1. **Khoảng trống 3 nhãn (`warranty`, `create_account`, `recover_password`)**:
   - Nếu chấm trên toàn bộ 17 nhãn (100 mẫu), điểm `Macro-F1` của `XLM-R + RoBERTa` tụt từ **87.04% xuống 68.86%** vì toàn bộ 14 mẫu thuộc 3 nhãn này đều đạt 0% F1 (`warranty` bị đẩy sang `return_policy`; `create_account` và `recover_password` bị đẩy sang `other_ecommerce`).
   - **Khuyến nghị**: Trong lần retrain tiếp theo của team DS, cần bổ sung dữ liệu cho 3 nhãn này hoặc thống nhất rõ trong đặc tả hệ thống việc gộp nhóm `other_ecommerce` và ánh xạ tương ứng ở `ResponsePolicyDispatcher`.
2. **Giảm `Overconfidence Error` (12.79%) ở lớp `other_ecommerce` và `cancel_order`**:
   - Nên siết lại ngưỡng confidence hoặc áp dụng rule/calibration riêng cho nhãn `other_ecommerce` (xem xét chuyển về `out_of_scope` khi không khớp ngữ cảnh sàn TMĐT) để không làm lọt các câu ngoài phạm vi qua ngưỡng `0.60`.
3. **Kiến trúc vận hành thực tế đã triển khai**:
   - Duy trì **`LLM Primary`** cho độ chính xác tối đa (`99.32%`), dùng **`ONNX Router (XLM-R + RoBERTa)`** làm tầng ML tốc độ cao / dự phòng chính khi LLM gián đoạn hoặc chạy chế độ offline (`INTENT_BACKEND=ml`), và giữ **`TF-IDF + LogReg (numpy_linear)`** làm tầng fallback cuối cùng khi ONNX gặp sự cố kỹ thuật.

---

## 5. Kịch bản Trình bày Ngắn gọn (Dành cho Báo cáo / Thuyết trình)

> *"Sau khi nhóm Data Science train xong 4 model Transformer và đóng gói sang ONNX INT8, chúng em tiến hành tích hợp cặp tối ưu nhất là `XLM-R (VI) + RoBERTa (EN)` vào `intent_service`, kèm tầng dự phòng `TF-IDF` nếu ONNX lỗi.*
>
> *Để đánh giá công bằng trên bộ benchmark 100 mẫu của hệ thống, giao diện Evaluation hỗ trợ chọn từng cặp mô hình và tự động lọc ra 86 mẫu thuộc 14 nhãn chung mà cả mô hình mới lẫn hệ thống đều được train (loại 14 mẫu thuộc 3 nhãn `warranty`, `create_account`, `recover_password` chưa có trong tập train mới).*
>
> *Kết quả cho thấy mô hình ONNX mới vượt xa baseline TF-IDF cũ: Macro-F1 tăng từ **66.80% lên 87.04% (+20.24%)**, khả năng nhận diện nhóm rủi ro tài chính tăng từ **60% lên 93.33%**, tỉ lệ lật nhãn khi gặp typo/mất dấu giảm 5 lần từ **45.45% xuống 9.09%**, với độ trễ CPU P95 chỉ **~45 ms** và chi phí 0 đồng. Trong khi đó, LLM Primary vẫn giữ vai trò tuyến đầu nhờ đạt **99.32% Macro-F1** ở các câu phức tạp và đảo ý. Bộ đôi LLM + ONNX Router + TF-IDF giúp hệ thống vừa chính xác ở tuyến đầu, vừa có phương án dự phòng offline tin cậy."*
