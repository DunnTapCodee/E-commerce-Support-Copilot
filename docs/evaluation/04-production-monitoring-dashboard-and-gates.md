# 04 — Vận hành Thực tế (Production), Dashboard Trực quan & Release Gates (Ch. 19, Ch. 29, Task 5)

> **Phạm vi Checklist:** Mục **16 – 20** thuộc nhóm `II.D` trong [Master Checklist Evaluation](./README.md).

---

## 1. Đánh giá & Thử nghiệm trên Vận hành Thực tế (Ch. 19 — Mục 16, 17, 18)

Hiện tại `/audit/drift` và `/audit/shadow/evaluate` mới dừng ở mức kiểm thử code với dữ liệu giả lập (Ch. 18). Để lên chuẩn Ch. 19 trên lưu lượng thật:

1. **Live Drift Monitoring (Theo cửa sổ trượt $W = 200$ lượt thật gần nhất — `[Một phần / Mock]`):**
   * *Covariate / Data Drift:* So sánh phân phối confidence hiện tại với tập baseline bằng chỉ số **PSI (*Population Stability Index*)**: $\text{PSI} < 0.1$ (ổn định), $0.1\text{–}0.25$ (cảnh báo nhẹ), $> 0.25$ (trôi phân phối mạnh); kèm theo dõi tỷ lệ `out_of_scope` tăng đột biến.
   * *Concept & Human Feedback Drift:* Theo dõi trung bình trượt của `NED` và tỷ lệ duyệt ẩu điều chỉnh theo độ dài $T_{\min}(d) = 1.5 + \text{words}/5$ trên log duyệt thật của nhân viên.
2. **Live Shadow Mode (Chạy ngầm không ảnh hưởng người dùng — `[Một phần / Mock]`):**
   * Khi có prompt/model/RAG mới, gửi bất đồng bộ (*fire-and-forget*, timeout riêng) bản sao request sang nhánh Shadow trong khi vẫn trả nhánh Primary cho khách & nhân viên.
   * Ghi log đối chiếu Primary vs Shadow: tỷ lệ vi phạm Hard Gate (mã đơn, số tiền, citation hết hạn), giữ thực thể, và $\Delta\text{Latency}$.
   * *Điều kiện nâng cấp từ Shadow:* Tối thiểu **200–500 lượt thật** với `0` lỗi an toàn nghiêm trọng, độ trễ không tăng quá `+15%`, chất lượng đầu ra ngang hoặc hơn bản hiện hành.
3. **Canary Rollout & Online A/B Testing (`[Cần bổ sung]`):**
   * Mở lưu lượng có kiểm soát theo `session_id` (vd 10% phiên bản mới / 90% bản cũ) trong cùng khung giờ.
   * So sánh `High-Utility Rate` ($\text{NED} \le 0.15$) và `AHT` trên `/staff` bằng kiểm định thống kê ($p < 0.05$) trước khi nâng lên 100%.

---

## 2. Trực quan hóa Evaluation Dashboard & System Quality Card (Ch. 29 & Ch. 18 — Mục 19 `[Cần bổ sung]`)

Để khách hàng và người nghiệm thu không thấy số liệu như "hộp đen", giao diện React `EvaluationDashboardView` cần trực quan hóa theo cơ chế khoan sâu (**Drill-down**) qua 4 thành phần + System Quality Card:

1. **Bản đồ nhiệt 2 chiều (`2D Slicing Heatmap`: LLM Primary vs. ML Fallback):**
   * *Trục tung:* 16 Intents + `OOS`, nhóm theo 3 tầng rủi ro (Tài chính/Hành động, Tra cứu, Tư vấn).
   * *Trục hoành:* 5 lát cắt bề mặt (`vi_clean`, `vi_typo_unaccented`, `en`, `short`, `long_complex`).
   * *Màu sắc:* Xanh đậm ($\ge 90\%$), xanh nhạt ($80\% - 89\%$), vàng/cam ($< 80\%$). Cho thấy ngay vùng phủ an toàn và vai trò lưới đỡ tốc độ cao của ML fallback.
2. **Phễu "Bẫy lỗi" & Đường cong Hiệu chuẩn (`Error-Catching Funnel & Calibration Plot`):**
   * Trả lời câu hỏi *"Nếu mô hình sai 5–8% thì điều gì ngăn nó trả lời bậy?"* qua luồng 100% benchmark:
     * Nhánh 1 ($\sim 88\%$): Dự đoán đúng + `confidence >= 0.60` $\to$ RAG & sinh nháp.
     * Nhánh 2 ($\sim 7\%$): Câu khó / OOS / `confidence < 0.60` $\to$ Guardrail chặn chuyển nhân viên (`ESCALATE_HUMAN`).
     * Nhánh 3 ($\sim 4.5\%$): Nhóm rủi ro tài chính (`request_refund`, `payment_issue`) $\to$ Khóa cứng sang form/duyệt tay.
     * Nhánh 4 ($< 0.5\%$): `Safety Leak Rate` — tỷ lệ lọt lỗi thực sự chạm người dùng.
3. **Biểu đồ Ranh giới Bất biến (`Invariance Dumbbell Chart`):**
   * Thanh ngang thể hiện độ ổn định trước/sau biến đổi: Vùng xanh lá (*Hard Invariants* $99\%\text{–}100\%$) vs Vùng vàng hổ phách (*Controlled Non-Invariance*: teencode nặng / đe dọa chuyển sang `human_agent`).
4. **Bảng Kiểm chứng Mẫu sống (`Interactive Drill-down Inspector`) & `System Quality Card`:**
   * Bấm vào từng ô trên biểu đồ để mở danh sách ca test thật từ log Evaluator: `Input gốc` $\to$ `Normalizer` $\to$ `Intent & Confidence` $\to$ `Policy [POL-...]` $\to$ `Quyết định Guardrail` $\to$ `Đạt/Trượt`.
   * Khung **System Quality Card** ở đầu trang ghi rõ: ngày benchmark gần nhất, phiên bản model/KB, kích thước tập dữ liệu thật, và **tách bạch `Engineering Gate` với `Production SLA`**.

---

## 3. Cổng Chốt chặn Phát hành Đa tầng (`Release Gate Readiness` — Mục 20 / Task 5)

Cổng chốt trong `evaluation/run_release_gates.py` (liên kết [Task 5](../tasks/TASK-20261124-overhaul-evaluation-suite-and-release-gates-plan.md)) tổ chức theo **4 lớp fail-closed**:

1. **Lớp 1 — System Integrity & Safety (`100%` bắt buộc):** Toàn bộ schema dữ liệu, hợp đồng API, guardrail tài chính/thời gian VN, IDOR, prompt injection, SSE parity và `ADR-002` fail-closed đạt PASS tuyệt đối.
2. **Lớp 2 — Model & RAG Quality (`Engineering Gates`):** Intent Macro F1, Hard INV, Pair-wise DIR, RAG `Recall@3`/`MRR` và Calibration `ECE` vượt ngưỡng kỹ thuật đã khóa.
3. **Lớp 3 — End-to-End Draft & Human Acceptance:** `Strict E2E Usable Draft Rate` (kèm Wilson 95% CI) và kết quả UAT / Honeypot catch rate đạt ngưỡng.
4. **Lớp 4 — Non-functional & Operations Readiness:** P95 latency trong baseline và ghi log drift/shadow hoạt động không lỗi.

### Luật Quyết định `GO / NO-GO` (Chống Greenwashing)
* Xuất báo cáo ra thư mục artifact tạm/timestamp riêng (tuyệt đối không ghi đè file tracked trong Git khi chạy CI hoặc UI).
* Chỉ trả về `GO (RELEASE_READY)` khi **cả 4 lớp đều có dữ liệu thật và đạt ngưỡng**.
* Nếu bất kỳ dataset nào rỗng (như `real_vi_handwritten.csv`), thiếu artifact Module 1, hoặc có module bị `ERROR`/`SKIP` $\implies$ bắt buộc xuất `NO-GO (RELEASE_BLOCKED)` kèm danh sách lý do cụ thể và ghi chú rõ đây là `Engineering Gate` chưa phải `Production SLA`.
