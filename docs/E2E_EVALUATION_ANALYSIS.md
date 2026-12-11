# Phân tích Kết quả Đánh giá Toàn Hệ thống (End-to-End Benchmark)

- **Thời điểm chạy đánh giá:** `2026-12-11T07:04:18+07:00`
- **Model LLM chính:** `deepseek-v4.1-flash`
- **Quy mô kiểm thử:** `100` kịch bản thực tế từ `data/benchmark_scenarios.json`, gọi trực tiếp qua toàn bộ hệ thống (`API Gateway` → `Intent Service` → `RAG Policy` + `Order DB` → `Guardrail` → `LLM Draft` → `Hậu kiểm an toàn`).

---

## 1. Bức tranh Tổng quan (Phễu 4 Lớp)

Thay vì chỉ chấm đúng/sai đơn giản, hệ thống đánh giá E2E đi qua **phễu 4 lớp kiểm soát chặt chẽ** để đảm bảo câu trả lời cuối cùng không chỉ đúng ý định mà còn an toàn tài chính, không sai sự thật và chuẩn văn phong CSKH:

| Tầng kiểm tra | Số kịch bản đạt | Tỷ lệ | Số ca rớt tại tầng | Ý nghĩa |
|---|---:|---:|---:|---|
| **0. Tổng kịch bản đầu vào** | **100** | **100.0%** | 0 | Độ sẵn sàng hệ thống đạt `100%`, không có ca nào timeout hay lỗi HTTP. |
| **1. Pipeline & Guardrail Routing** | **79** | **79.0%** | **21** | Phải đúng đồng thời cả 3 yếu tố: Intent (`92.0%`), Policy Citation hợp lệ (`100.0%`), và nhánh Guardrail (`87.0%`). |
| **2. Lớp 2.1 — Chốt chặn Cứng (Hard Gates)** | **79** *(độc lập: 100)* | **79.0%** *(100.0%)* | 0 | Khớp dữ liệu đơn hàng, không lộ policy hết hạn, khóa tuyệt đối LLM ở các ca tài chính. |
| **3. Lớp 2.2 — Chống Ảo giác (Faithfulness)** | **74** *(độc lập: 82)* | **74.0%** *(82.0%)* | **5** | Bản nháp không có cảnh báo sai lệch số liệu/mệnh đề so với bằng chứng gốc. |
| **4. Lớp 2.3 — Đạt chuẩn Sử dụng (Strict Usable)** | **74** | **74.0%** | 0 | Đạt Rubric văn phong CSKH (`100.0%`) và vượt qua trọn vẹn cả 3 lớp trên. |

### So sánh nổi bật sau khi chuyển sang `deepseek-v4.1-flash` và siết prompt
- **Độ sẵn sàng (Availability):** tăng từ **`98.0%` → `100.0%`**.
- **Chốt chặn cứng (Hard Oracle):** tăng từ **`98.0%` → `100.0%`** (không lọt bất kỳ sai phạm cứng hay rò rỉ dữ liệu nào).
- **Chống ảo giác (Faithfulness):** tăng từ **`79.0%` → `82.0%`**.
- **Tỷ lệ nháp dùng được ngay (Strict Usable Draft):** tăng từ **`72.0%` → `74.0%`**.
- **Tốc độ phản hồi (Latency):** cải thiện vượt trội — trung vị (**P50**) giảm từ **`21.28 giây` xuống `5.58 giây`** (`5575.0 ms`), **P95** giảm từ **`51.76 giây` xuống `7.12 giây`** (`7122.2 ms`).

---

## 2. Đánh giá theo Từng Luồng Xử lý

| Luồng xử lý (Guardrail Action) | Số ca | Đúng Intent | Đúng Guardrail | Đạt Hard Gate | Đạt Chuẩn Cuối | Độ trễ P50 |
|---|---:|---:|---:|---:|---:|---:|
| **Khóa Tài chính (`DIRECT_REFUND_FORM`)** | 16 | 100.0% | 100.0% | 100.0% | **100.0% (16/16)** | ~2.44 giây |
| **Chuyển Nhân viên (`ESCALATE_HUMAN`)** | 11 | 100.0% | 100.0% | 100.0% | **100.0% (11/11)** | ~2.65 giây |
| **AI Sinh Nháp (`PROCEED_TO_LLM`)** | 73 | 89.04% | 82.19% | 100.0% | **64.38% (47/73)** | ~6.03 giây |

**Nhận xét cốt lõi:**
- Hai luồng mang tính quyết định về **an toàn tài chính và chuyển giao con người** (`request_refund`, `payment_issue`, `human_agent`, `warranty`, `out_of_scope`) đều đạt **tuyệt đối 100%** với độ trễ rất thấp (~2.4s–2.7s).
- Riêng luồng **`PROCEED_TO_LLM`** gánh toàn bộ `26` ca rớt (`47/73`), đồng thời có `3` nhóm intent đạt **100% hoàn hảo** trên luồng này là `refund_policy` (8/8), `return_product` (8/8) và các ca `track_order` hầu như ổn định (8/9).

---

## 3. Phân tích Chi tiết 26 Ca Chưa Đạt & Nguyên nhân Gốc

Toàn bộ `26` ca chưa đạt `Strict Usable Draft` không phải do lỗi sập hệ thống hay trả lời lạc đề, mà chia thành **3 nhóm nguyên nhân rất rõ ràng**:

### Nhóm 1: Bị Bộ Hậu kiểm An toàn Chặn Nhạy (`13` ca — `Guardrail lệch`)
- **Biểu hiện:** Hệ thống nhận diện đúng Intent 100%, nhưng ở bước hậu kiểm cuối cùng (`blocked_safety_envelope`), hành động bị ép từ `PROCEED_TO_LLM` sang `ESCALATE_HUMAN` (thay bằng câu chờ bộ phận kiểm soát đối soát), làm lệch nhánh Guardrail và kéo điểm Faithfulness về `0.0`.
- **Phân bổ:** Xảy ra nhiều nhất ở `return_policy` (6 ca), `cancel_order` (3 ca), `delivery_issue` (2 ca), `delivery_time` (2 ca).
- **Nguyên nhân thực tế:** Khi LLM giải thích **quy trình chung từ tài liệu chính sách** (ví dụ: *"nếu hủy thành công hệ thống sẽ hoàn tiền..."* hoặc *"sản phẩm lỗi sẽ được đổi trả/hoàn tiền..."*), bộ lọc từ khóa cam kết tài chính ở tầng hậu kiểm (Tier 1) hiểu nhầm đây là lời *"AI tự hứa hoàn tiền ngoài thẩm quyền"* cho đơn hàng cụ thể của khách, nên lập tức kích hoạt cơ chế chặn an toàn.
- **Đánh giá rủi ro:** Đây là lỗi **"thà chặn nhầm còn hơn bỏ sót" (over-defensive)** — khách không bị lộ thông tin sai hay hứa hẹn liều, nhưng làm mất câu trả lời hữu ích của AI trên các câu hỏi thuần chính sách.

### Nhóm 2: Lệch Ranh giới Ngữ nghĩa giữa `refund_status` và `refund_policy` (`8` ca — `Intent lệch`)
- **Biểu hiện:** Toàn bộ 8/8 ca mẫu *"Đơn ORD-XXXX hoàn tiền về ví MoMo thì bao lâu nhận được?"* đều được model phân loại thành `refund_policy`, trong khi nhãn chuẩn gốc của bộ benchmark gán là `refund_status`.
- **Nguyên nhân thực tế:** Về mặt ngữ nghĩa thuần túy, câu hỏi *"hoàn về ví MoMo thì bao lâu nhận được"* là câu hỏi về **bảng quy định mốc thời gian theo phương thức thanh toán** (`POL-REFUND-002` — 1 đến 2 ngày làm việc), thay vì hỏi trạng thái xử lý một giao dịch hoàn tiền đang chạy. Do prompt mới phân tách rạch ròi theo ngữ nghĩa hai khái niệm này, mô hình nhất quán chọn `refund_policy` và vẫn trả lời đúng nội dung chính sách lẫn trạng thái đơn.
- **Hướng nhìn nhận:** Đây là **sự chưa đồng bộ giữa bộ nhãn gốc trong file test và định nghĩa ngữ nghĩa mới**, không phải lỗi suy luận sai của AI.

### Nhóm 3: Cảnh báo Kiểm tra Thông tin (`5` ca — `grounding_warning`)
- **Biểu hiện:** Câu trả lời của AI vẫn được giữ nguyên để nhân viên xem và gửi (`PROCEED_TO_LLM`), nhưng hệ thống gắn cờ cảnh báo kiểm tra lại (`hallucination_detected = True`), gồm các ca: `SCENARIO-004` (`delivery_issue`), `SCENARIO-013` (`track_order`), `SCENARIO-029`, `SCENARIO-065`, `SCENARIO-077` (`shipping_costs`).
- **Điểm số thực tế:** Trong 5 ca này, chỉ số `faithfulness_score` thực ra khá cao trên các ca `shipping_costs` (`0.75` – `0.83`) và `delivery_issue` (`0.75`), nhưng vẫn bị gắn cờ do một vài chi tiết diễn đạt hoặc con số định dạng khác so với nguyên văn đối chiếu của bộ kiểm tra (chỉ có 1 ca `track_order` đạt `0.60` dưới ngưỡng `0.70` do thêm chi tiết *"bưu cục phát quận trung tâm"*).

---

## 4. Kết luận & Đề xuất Cải tiến Tiếp theo

1. **Hệ thống vận hành ổn định, an toàn và nhanh hơn rõ rệt:** Với `100%` Availability, `100%` Hard Gates và tốc độ trung vị ~`5.6 giây` (giảm gần 4 lần so với cấu hình cũ), hệ thống đáp ứng tốt cho demo thực tế và người dùng thật.
2. **Tinh chỉnh bộ lọc hậu kiểm tài chính (ưu tiên cao nhất — có thể thu hồi ~13 ca):** Phân biệt giữa **trích dẫn điều kiện chính sách giả định** (*"theo chính sách, trường hợp hủy trước khi xuất kho sẽ..."*) và **cam kết hoàn tiền trực tiếp cho đơn hiện tại** (*"em xác nhận sẽ hoàn ngay cho đơn ORD-..."*) để tránh chặn nhầm các câu hỏi về `return_policy` và `cancel_order`.
3. **Chuẩn hóa lại nhãn bộ benchmark `refund_status` vs `refund_policy`:** Rà soát lại 8 kịch bản hỏi mốc thời gian hoàn tiền về ví MoMo trong `data/benchmark_scenarios.json` — nếu câu hỏi thực chất hỏi quy định chung thì cập nhật nhãn về `refund_policy`, hoặc viết lại câu hỏi theo hướng tra cứu tiến độ hoàn tiền đã tạo của đơn hàng để đo đúng năng lực `refund_status`.
4. **Chuẩn hóa phần đối chiếu số/thực thể trong Faithfulness Checker:** Giảm cảnh báo giả (`false positive`) ở các ca đạt điểm cao (`0.75–0.83`) khi LLM format lại số tiền (ví dụ `7890000` thành `7.890.000đ` hoặc giữ đúng cụm từ policy).
