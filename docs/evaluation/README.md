# Kiến Thức Nền Tảng, Phân Tầng Chỉ Số & Master Checklist — Trục EVALUATION (Measurement & Validation)

> **Bản chất (CMU MLIP Ch. 5, 9, 14–15, 18–19, 29):** Nếu **Testing** trả lời Đúng / Sai, thì **Evaluation** trả lời câu hỏi **Tốt đến mức nào**, **Đáng tin đến mức nào** và **Đủ điều kiện phát hành (GO / NO-GO) hay chưa**.
> **Tài liệu song hành:** Xem [Trục TESTING (Verification)](../testing/README.md) và [Verification Engineering Baseline v1](../development/verification.md).

---

## 1. Cấu trúc thư mục `docs/evaluation/`

| Tài liệu | Phạm vi & Chương CMU MLIP | Nội dung cốt lõi |
| :--- | :--- | :--- |
| [01 — Offline NLU, RAG Ablation, Calibration `0.60` & Phi chức năng](./01-nlu-rag-and-calibration.md) | Ch. 9, 14, 15, 18 | Benchmark 600–900 mẫu 16+1 intent, đối sánh LLM vs ML Fallback, 2D Slicing, INV/DIR metrics, kiểm chứng ngưỡng `0.60` (`ECE`, `SLR`, `FER`), RAG Ablation (`bm25`/`tfidf`/`dense`/`hybrid`/`reranked`), Latency & Cost (`OD-006`). |
| [02 — Chất lượng Đầu ra End-to-End (Phễu Test Oracle 3 Lớp)](./02-end-to-end-draft-oracle.md) | Ch. 14, Ch. 18 | Giải bài toán Test Oracle cho văn bản tự do: Lớp 2.1 Hard Gates (`0/1`), Lớp 2.2 Atomic Claim Faithfulness, Lớp 2.3 Calibrated LLM-as-a-Judge (Cross-family + Cohen's $\kappa \ge 0.70$), tổng hợp Strict Pass + Wilson 95% CI. |
| [03 — Cộng tác Người–AI, Operationalization Telemetry & UAT/Honeypot](./03-human-in-the-loop-and-uat.md) | Ch. 18, Ch. 19 | Tiered Word-level NED (4 rổ + `High-Utility Rate`), Length-adjusted Rubber-Stamping $T_{\min}(d)$, Human Error Triage, Within-Subjects Crossover UAT & Honeypot Study, bảng tổng kết báo cáo chuẩn. |
| [04 — Vận hành Thực tế, Dashboard Trực quan & Release Gates](./04-production-monitoring-dashboard-and-gates.md) | Ch. 19, Ch. 29 | Live Drift (`PSI`, OOS, NED), Shadow Mode, Canary/Online A/B, 4 biểu đồ trên React Dashboard (Heatmap, Error Funnel, INV Dumbbell, Drill-down Inspector + System Card), và Release Gate 4 tầng (Task 5). |
| [05 — Chuẩn Schema Dữ Liệu Benchmark & Run Output](./05-benchmark-datasets-and-output-schema.md) | Hạ tầng Eval | Cấu trúc chuẩn của `nlu_benchmark.csv`, `e2e_eval_dataset.jsonl` và `eval_run_results.jsonl`, tránh lỗi nhồi dữ liệu DB hoặc nhầm Output thành Ground Truth. |

---

## 2. Tư duy Cốt lõi: Phân định 3 Tầng Chỉ Số (Goal Hierarchy — Ch. 5 & Ch. 18)

### 2.1 Thoát bẫy *Aggregate Accuracy Fallacy* & Sai số Cộng dồn Theo Chiều Dọc
Lấy một chỉ số ở thành phần trung gian (ví dụ *"Intent đúng 92%"*) để kết luận rằng hệ thống giúp nhân viên 92% công việc là **ngụy biện đánh giá**. Trong chuỗi xử lý (`Intent` $\to$ `Tra cứu đơn hàng` $\to$ `Truy xuất RAG` $\to$ `Sinh bản nháp` $\to$ `Nhân viên kiểm duyệt`), sai số cộng dồn theo chiều dọc:

Giả sử xác suất đúng tương đối độc lập của từng khâu là:
* Intent đúng: $0.92$
* RAG lấy đúng policy còn hiệu lực: $0.90$
* Tra cứu đúng đơn hàng trong DB: $0.95$
* LLM viết đúng ngữ nghĩa, không bịa số liệu: $0.90$

Xác suất để một bản nháp hoàn chỉnh gửi tới bàn nhân viên đạt đúng cả 4 khâu chỉ còn:
$$0.92 \times 0.90 \times 0.95 \times 0.90 = 70.8\%$$

Vì vậy, **mỗi tầng chỉ số phải bị đóng khung quyền phát ngôn rõ ràng**:

| Tầng đánh giá | Con số đo được | Con số này ĐƯỢC phép khẳng định điều gì? | Con số này KHÔNG ĐƯỢC phép khẳng định điều gì? |
| :--- | :--- | :--- | :--- |
| **Tầng 1: Model / Component Metrics** | Intent Macro F1, RAG `Recall@3`, Order Lookup Accuracy | Khâu định tuyến và chuẩn bị nguyên liệu đầu vào ít gây nhiễu cho khâu sau; ML fallback đủ dùng làm lưới đỡ kỹ thuật khi LLM sập. | Không chứng minh câu trả lời cuối cùng đúng, càng không chứng minh tiết kiệm được bao nhiêu % công sức nhân viên. |
| **Tầng 2: End-to-End Output Metrics** | Tỷ lệ bản nháp đạt toàn bộ Test Oracle (đúng intent + đúng policy `[POL-...]` + khớp đơn hàng DB + không bịa đặt) | Chất lượng thực sự của sản phẩm đầu ra mà Copilot đặt lên bàn nhân viên trước khi con người chạm vào. | Vẫn chưa chứng minh nhân viên thực sự thấy nhanh hơn hay tiện hơn khi thao tác trên UI. |
| **Tầng 3: Human-AI System Metrics** | Tỷ lệ duyệt nguyên bản / sửa nhẹ (NED thấp), mức giảm thời gian xử lý thực tế ($\Delta\text{AHT}$), Honeypot Catch Rate | Giá trị thực tế của sản phẩm: Copilot thực sự gánh được bao nhiêu % khối lượng soạn thảo, tra cứu cho nhân viên và con người có giữ quyền kiểm soát hay không. | — |

### 2.2 Hai trụ cột lập luận về "Sự đáng tin" & "Sự hữu ích"
1. **Đáng tin nhờ cơ chế chịu trách nhiệm của Con người (*Human Accountability*), không phải vì AI giỏi:**
   * Dự án là *Human-in-the-loop Copilot*: AI chỉ sinh bản nháp, **không tự gửi** tin nhắn cho khách và **không tự thực hiện** giao dịch tài chính; nhân viên CSKH là chốt kiểm định cuối cùng qua Audit Log.
   * **Vai trò thật của Guardrails & Citations:** Không phải biến AI thành đúng 100%, mà để **giảm gánh nặng kiểm chứng cho con người**. Bản nháp gắn sẵn `[POL-...]` bấm xem ngay được, chặn sẵn policy hết hạn và khóa cứng hoàn tiền sang form duyệt riêng giúp nhân viên không phải dò lại từ số 0.
2. **Hữu ích khi và chỉ khi chi phí `(Kiểm tra + Sửa) < (Tự tra cứu + Tự viết)`:**
   * Nếu Tầng 2 chỉ đạt 50%, nhân viên đọc nháp $\to$ phát hiện sai $\to$ tự tra lại $\to$ xóa viết lại sẽ **tốn thời gian hơn không dùng AI**.
   * Hệ thống chỉ có giá trị khi kết hợp đủ 3 bằng chứng: (i) Tầng 2 đủ cao để đa số chỉ sửa nhẹ (`NED <= 0.15`), (ii) Tốc độ đối chiếu nhanh nhờ citations/order context đặt cạnh bản nháp, và (iii) Kiểm soát được *Automation Bias* (không duyệt ẩu dưới ngưỡng $T_{\min}(d)$).

### 2.3 Khung kiểm chứng CMU MLIP Ch. 5 cho mọi con số
Mọi chỉ số ở Tầng 2 & Tầng 3 muốn đứng vững trước phản biện phải trả lời đủ 3 yêu cầu:
1. **Measurement Trio:** *Measure* (đo đại lượng nào) $\to$ *Data Collection* (thu dữ liệu ra sao) $\to$ *Operationalization* (công thức tính thành số cụ thể).
2. **Validity (Độ giá trị):** Con số có đo đúng điều cần kết luận không (ví dụ: thời gian duyệt cực ngắn không đồng nghĩa chất lượng cao — có thể là duyệt ẩu).
3. **Uncertainty (Độ bất định thống kê):** Mọi con số đo trên mẫu hữu hạn $N$ đều phải kèm **Khoảng tin cậy (Confidence Interval — Wilson 95% CI)** hoặc **Kiểm định ý nghĩa ($p$-value)**, tuyệt đối không báo cáo một con số phần trăm trơ trọi.

---

## 3. Master Checklist — 20 Hạng mục Trục EVALUATION

*Chú thích trạng thái đối chiếu với hiện trạng repo:* `[Đã có]` | `[Một phần / Mock]` | `[Cần bổ sung]`

### II.A. Chất lượng Mô hình & Truy xuất Offline (Ch. 14–15)
* [ ] **1. Intent Classification Offline Benchmark (LLM Primary vs. ML Fallback)** (Đo Per-class F1, Macro F1, Confusion Matrix, OOS Detection Rate trên tập dữ liệu thật 600–900 mẫu) — `[Một phần / Mock]`
* [ ] **2. 2D Slicing Error Analysis** (Đánh giá chéo theo 3 nhóm rủi ro nghiệp vụ $\times$ 5 lát cắt bề mặt ngôn ngữ) — `[Đã có]`
* [ ] **3. INV & DIR Quantitative Metrics** (Đo `Label Flip Rate`, `Boundary Crossing Rate`, `Safe Handling Rate` cho INV; `Strict Directional Success Rate` & `Sticky-Keyword Failure Rate` cho DIR) — `[Cần bổ sung]`
* [ ] **4. Confidence Calibration & Threshold `0.60` Evaluation** (Tính `ECE`, vẽ Reliability Diagram, quét ngưỡng $\tau \in [0.40, 0.85]$ đối chiếu `Safety Leak Rate` vs. `False Escalation Rate` để kiểm chứng mốc `0.60`) — `[Cần bổ sung]`
* [ ] **5. RAG Retrieval Quality Evaluation** (Đo `Recall@3`, `MRR`, `Expired/Superseded Leak Rate` trên 60–80 truy vấn đại diện thay cho 6 câu golden queries) — `[Một phần / Mock]`
* [ ] **6. Retrieval Architecture Ablation Study** (So sánh thực nghiệm `bm25` vs. `tfidf` vs. `dense` vs. `hybrid` vs. `reranked` về độ chính xác thứ hạng và P95 latency) — `[Cần bổ sung]`
* [ ] **7. Non-Functional Performance & Cost Evaluation** (Đo SSE `TTFT/Fast Ack`, Non-streaming `P50/P95/P99` từng chặng, token/query, chi phí/1k requests giữa LLM và ML fallback để chốt baseline `OD-006`) — `[Một phần / Mock]`

### II.B. Chất lượng Bản nháp Đầu-Cuối — Tầng 2 Test Oracle (Ch. 14, Ch. 18)
* [ ] **8. Deterministic Hard Gates Evaluation** (Tỷ lệ bản nháp khớp 100% mã đơn/số tiền DB, mã `[POL-...]` còn hiệu lực, không vi phạm thẩm quyền) — `[Đã có]`
* [ ] **9. Atomic Claim Faithfulness Evaluation** (Tách mệnh đề nguyên tử và đối chiếu NLI/LLM với nội dung policy + DB để đo tỷ lệ trung thực & phát hiện bịa đặt) — `[Một phần / Mock]`
* [ ] **10. Calibrated LLM-as-a-Judge Evaluation** (Chấm theo checklist nhị phân cross-family, hiệu chuẩn đồng thuận với người chấm thật qua `Cohen's Kappa >= 0.70`) — `[Cần bổ sung]`
* [ ] **11. End-to-End Usable Draft Rate & Statistical Confidence Interval** (Tính tỷ lệ bản nháp đạt đồng thời cả 3 lớp Oracle kèm khoảng tin cậy `Wilson 95% CI`) — `[Cần bổ sung]`

### II.C. Nghiệm thu Con người Trong Vòng Lặp — Tầng 3 Human-AI Quality (Ch. 18)
* [ ] **12. Tiered Normalized Edit Distance (NED) Evaluation** (Phân tách 4 rổ: `Zero-Edit`, `Light Polish <= 0.15`, `Substantive Edit`, `Rewrite/Reject` để đo `High-Utility Rate`) — `[Một phần / Mock]`
* [ ] **13. Length-Adjusted Automation Bias / Rubber-Stamping Evaluation** (Đo tỷ lệ duyệt ẩu theo ngưỡng động $T_{\min}(d) = 1.5 + \text{words}/5$) — `[Một phần / Mock]`
* [ ] **14. Human Error Triage & Model Attribution Verification** (Đánh giá khả năng nhân viên CSKH nhận diện nguyên nhân lỗi dựa trên nhãn model/backend, confidence và citation hiển thị trên `/staff`) — `[Cần bổ sung]`
* [ ] **15. Within-Subjects Crossover UAT & Honeypot Study** (Thử nghiệm người dùng thật đối chứng Thủ công vs. Copilot: đo mức giảm thời gian xử lý $\Delta\text{AHT}$ có kiểm định $p$-value, `Final Sent Quality`, `Honeypot Error Catch Rate` và `Over-reliance Rate`) — `[Cần bổ sung]`

### II.D. Vận hành Thực tế, Trực quan hóa & Cổng Phát hành (Ch. 19, Ch. 29)
* [ ] **16. Live Drift Monitoring** (Giám sát cửa sổ trượt traffic thật: `PSI` của confidence, biến động `OOS rate`, `NED` và `Rubber-stamping rate`) — `[Một phần / Mock]`
* [ ] **17. Live Shadow Mode Evaluation** (Chạy song song model/prompt ứng viên trên traffic thật để so sánh độ an toàn, khớp thực thể/citation và $\Delta\text{Latency}$) — `[Một phần / Mock]`
* [ ] **18. Canary Rollout & Online A/B Testing** (Mở dần lưu lượng có kiểm soát và so sánh đối chứng `High-Utility Rate` & `AHT` trên `/staff`) — `[Cần bổ sung]`
* [ ] **19. Evaluation Dashboard Visualization & System Card** (4 thành phần trực quan trên React UI: `2D Slicing Heatmap`, `Error-Catching Funnel`, `Invariance Dumbbell Chart`, `Interactive Drill-down Inspector` + `System Quality Card`) — `[Cần bổ sung]`
* [ ] **20. Multi-Layer Release Gate Readiness (`Task 5`)** (Tổng hợp `GO / NO-GO` 4 lớp trong `run_release_gates.py`, xuất ra artifact path riêng không ghi đè file tracked, tách biệt `Engineering Gate` với `Production SLA`, fail-closed khi thiếu dữ liệu) — `[Một phần / Mock]`
