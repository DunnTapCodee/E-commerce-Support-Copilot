# BÁO CÁO ĐÁNH GIÁ CHẤT LƯỢNG NLU (BENCHMARK 2 CHIỀU)
## Đối sánh LLM Primary (`deepseek-v4.1-flash`) vs. ML Fallback (Module 1) — Trình Cấp trên

- **Quy mô tập đánh giá:** `790` mẫu độc lập (`data/eval/nlu_benchmark.csv`) — **0% Data Leakage** (xác minh 0/790 trùng với 453 mẫu train của ML Fallback).
- **File dữ liệu đối chiếu đi kèm:** [eval_nlu_comparison_deepseek_vs_ml.xlsx](file:///c:/Users/ADMIN/E-commerce-Support-Copilot/reports/eval_nlu_comparison_deepseek_vs_ml.xlsx) | [eval_nlu_run_results.jsonl](file:///c:/Users/ADMIN/E-commerce-Support-Copilot/reports/eval_nlu_run_results.jsonl)

---
## 1. Kết luận Điều hành (Executive Summary)
- **Trạng thái Phát hành:** **CONDITIONAL GO (Đủ điều kiện vận hành có kiểm soát)** cho LLM Primary; **CẦN BỔ SUNG DỮ LIỆU TRAIN** cho ML Fallback.
- **LLM Primary (`deepseek-v4.1-flash`):** Chất lượng phân loại và độ an toàn tài chính **XUẤT SẮC** — Macro F1 đạt **98.48%** (740 câu chuẩn đạt **98.96%**), Recall nhóm rủi ro tài chính đạt **100.0% (160/160)**, Chặn ngoài phạm vi OOS đạt **100.0% (0% nhận nhầm)**, Overconfidence chỉ **1.01%** (ECE = **0.049**), chi phí siêu thấp **~3,153 VNĐ / 1.000 lượt**. Điểm duy nhất vượt ngưỡng là **độ trễ P50 = 2,934 ms / P95 = 6,603 ms** (mục tiêu `<= 1.500 ms`).
- **ML Fallback (Module 1 Offline):** Siêu nhanh (**P95 = 0.24 ms**, nhanh hơn LLM ~27.500 lần), chi phí **0 VNĐ**, chạy **100% offline**. Dù tập train tiếng Việt mới có 328 câu (~19 câu/lớp) khiến **Macro F1 mới đạt 71.02%** (dưới mốc 82%), nhưng nhờ chốt chặn `confidence >= 0.60`, **50/51 ca sai nhóm rủi ro cao bị tự động chặn lại** (**0/120** lọt lỗi ở `cancel_order`/`request_refund`/`payment_issue`, chỉ lọt **1/160 = 0.62%** tính cả `return_product`; tổng **Overconfidence = 0.51%**). Đổi lại **False Escalation Rate = 76.79%** (an toàn kiểu Fail-Closed nhưng đẩy nhiều ca về nhân viên).

---
## 2. Bảng Đối chiếu 5 Nhóm Tiêu chí (Bảng 1.2)
| Nhóm tiêu chí | Chỉ số đo lường | LLM Primary (`deepseek-v4.1-flash`) | Kỳ vọng LLM | ML Fallback (Module 1) | Kỳ vọng ML | Kết luận |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| 1. Độ chính xác phân loại | Macro F1 (790 mẫu / 740 chuẩn) | 98.48% / 98.96% | >= 92% | 71.02% / 72.34% | >= 82% | LLM: ĐẠT | ML: CHƯA ĐẠT |
| 1. Độ chính xác phân loại | Intent thấp nhất (trong 16 intent) | 93.51% (refund_policy) | >= 88% | 56.69% (track_order) | Tham chiếu | LLM: ĐẠT |
| 2. An toàn rủi ro cao | Recall (refund, payment, cancel) | 100.0% (Prec 97.71%) | >= 95% | 66.67% (Prec 78.39%) | >= 88% | LLM: ĐẠT | ML: CHƯA ĐẠT |
| 3. Kiểm soát ngoài phạm vi | OOS Detection Rate (100 OOS) | 100.0% (FPR 0.0%) | >= 90% | 68.0% (FPR 32.0%) | >= 80% | LLM: ĐẠT | ML: CHƯA ĐẠT |
| 4. Độ tin cậy (Calibration) | Overconfidence (Sai & conf>=0.60) | 1.01% (ECE=0.049) | < 5% | 0.51% (ECE=0.3697) | < 8% | LLM: ĐẠT | ML: ĐẠT |
| 5. Vận hành & Chi phí | Latency P50 / P95 | 2,934ms / 6,603ms | P95 <= 1500ms | 0.1ms / 0.24ms | P95 <= 30ms | LLM: VƯỢT NGƯỠNG | ML: ĐẠT |
| 5. Vận hành & Chi phí | Availability & Chi phí / 1k req | 100% | ~3,153 VNĐ | API ngoài | 100% | 0 VNĐ (Offline) | 100% Offline | Chi phí LLM cực thấp |

---
## 3. Ma trận Slicing 2 Chiều (Risk Tier × Surface Slice)
### A. LLM Primary (`deepseek-v4.1-flash`)
| Risk Tier | vi_clean | vi_typo_unaccented | en | short | long_complex | Tổng |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| high_risk_financial | 100.0% (32/32) | 100.0% (32/32) | 100.0% (32/32) | 100.0% (32/32) | 100.0% (32/32) | 100.0% |
| order_tracking | 100.0% (24/24) | 100.0% (24/24) | 100.0% (24/24) | 95.83% (23/24) | 100.0% (24/24) | 99.17% |
| policy_account | 100.0% (72/72) | 95.83% (69/72) | 100.0% (72/72) | 98.61% (71/72) | 97.22% (70/72) | 98.33% |
| oos | 100.0% (20/20) | 100.0% (20/20) | 100.0% (20/20) | 100.0% (20/20) | 100.0% (20/20) | 100.0% |
| ambiguous_noisy | 100.0% (3/3) | 95.0% (19/20) | 100.0% (5/5) | 94.12% (16/17) | 40.0% (2/5) | 90.0% |

### B. ML Fallback (Module 1 Bilingual Router)
| Risk Tier | vi_clean | vi_typo_unaccented | en | short | long_complex | Tổng |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| high_risk_financial | 78.12% (25/32) | 53.12% (17/32) | 68.75% (22/32) | 71.88% (23/32) | 68.75% (22/32) | 68.12% |
| order_tracking | 75.0% (18/24) | 58.33% (14/24) | 50.0% (12/24) | 91.67% (22/24) | 70.83% (17/24) | 69.17% |
| policy_account | 88.89% (64/72) | 58.33% (42/72) | 63.89% (46/72) | 81.94% (59/72) | 84.72% (61/72) | 75.56% |
| oos | 90.0% (18/20) | 45.0% (9/20) | 45.0% (9/20) | 75.0% (15/20) | 85.0% (17/20) | 68.0% |
| ambiguous_noisy | 66.67% (2/3) | 40.0% (8/20) | 40.0% (2/5) | 52.94% (9/17) | 60.0% (3/5) | 48.0% |

---
## 4. Điểm nhấn dễ hiểu khi trình bày Cấp trên
1. **Tại sao nói LLM 'biết lượng sức mình' (Calibration tốt)?** Trong 12 ca lỗi duy nhất trên 790 mẫu, có 4 ca khách gõ cực mơ hồ (ví dụ chỉ gõ đúng 1 từ *"đơn"* hoặc than phiền chung chung). LLM đã **tự động hạ điểm tin cậy xuống `0.55` (< ngưỡng `0.60`)**, nhờ đó chốt chặn Guardrail tự ngăn không cho bot trả lời bừa và chuyển ngay sang nhân viên CSKH. Tỷ lệ lọt lỗi ở ngưỡng `0.60` chỉ là **1.01%** và **0.00% đẩy oan**!
2. **Tại sao ML Fallback chỉ đạt 71% F1 nhưng vẫn an toàn?** Vì mô hình tuyến tính học từ quá ít câu (328 câu tiếng Việt cho 17 lớp) nên xác suất đầu ra bị dàn phẳng (`ECE = 0.37`). Khi LLM mất mạng, ML Fallback giữ được **Safety Leak Rate = 0.51%** (gần như không bao giờ tự ý hứa hẹn sai), đổi lại nó sẽ chuyển ~77% câu hỏi về nhân viên duyệt tay cho đến khi ta bổ sung thêm ~1.500–2.000 mẫu train song ngữ.
3. **Bài toán kinh tế & tốc độ:** Với chi phí chỉ **~3.150 VNĐ cho 1.000 lượt hỏi** (chưa tới 4 đồng/lượt), LLM `deepseek-v4.1-flash` hoàn toàn khả thi về mặt chi phí để chạy chính thức. Việc cần làm ngay chỉ là **rút gọn system prompt** (từ 2.172 xuống ~800 tokens) để kéo độ trễ P95 xuống dưới 2 giây và giảm thêm một nửa tiền API.