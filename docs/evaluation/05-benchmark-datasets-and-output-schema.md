# 05 — Chuẩn Schema Bộ Dữ Liệu Benchmark & File Run Output

> **Mục đích:** Chuẩn hóa cấu trúc dữ liệu đánh giá (`data/eval/`) để vừa dùng được ngay cho đội nhập liệu, vừa đổ thẳng được kết quả sang các biểu đồ trên Evaluation Dashboard mà không bị trùng lặp hoặc sai thiết kế.

---

## 1. Hai lỗi thiết kế cần tránh

1. **Không tách lẻ cột thuộc tính đơn hàng trong bộ NLU:** Không nên tách cột `mã đơn hàng | tên sản phẩm | giá cả | thanh toán | vận chuyển...` ở Dataset 1 vì đa số câu hỏi của khách không chứa đủ thông tin đó (bảng sẽ rỗng tới 80%), hơn nữa giá cả hay trạng thái nằm trong SQLite của Telemetry Service chứ không trích từ câu hỏi — NLU chỉ trích khóa tra cứu (`order_id`, `phone`, `tracking_code`).
2. **Không đặt `copilot_output` làm cột đầu vào trong bộ Dataset chuẩn:** Dataset chuẩn chỉ chứa **Đề bài + Bộ tiêu chí đáp án (Ground Truth)**; còn `copilot_output` là kết quả hệ thống sinh ra ở một file **Run Output** riêng mỗi lần thay đổi model/prompt để đem chấm và so sánh phiên bản.

---

## 2. Dataset 1: `data/eval/nlu_benchmark.csv` (Intent, Entity, 2D Slicing & INV/DIR)

Gom thực thể trích xuất vào một cột JSON và bổ sung các cột lát cắt để vẽ thẳng Heatmap / Dumbbell Chart:

| Tên cột | Kiểu dữ liệu | Mục đích & Giá trị mẫu |
| :--- | :--- | :--- |
| `sample_id` | `str` | Mã định danh mẫu (`NLU-001`) |
| `user_input` | `str` | Câu hỏi gốc của khách (*"kiem tra don ORD-1100 giup minh"*) |
| `expected_intent` | `str` | 1 trong 16 intent chuẩn hoặc `out_of_scope` |
| `is_in_scope` | `bool` | `True` / `False` (đo khả năng chặn OOS) |
| `risk_tier` | `str` | `high_risk_financial` / `order_tracking` / `policy_account` / `oos` |
| `surface_slice` | `str` | `vi_clean` / `vi_typo_unaccented` / `en` / `short` / `long_complex` |
| `test_type` | `str` | `MFT` / `INV` / `DIR` |
| `base_sample_id` | `str` | Để trống với `MFT`; điền `sample_id` câu gốc với `INV` hoặc `DIR` để script tự bắt cặp so sánh |
| `expected_entities` | `json` | `{"order_id": "ORD-1100", "phone": null, "tracking_code": null}` |

---

## 3. Dataset 2: `data/eval/e2e_eval_dataset.jsonl` (Output Copilot, RAG & Guardrails — Tầng 2)

Dùng định dạng JSONL (mỗi dòng 1 object) vì có nhiều trường dạng danh sách:

| Tên trường | Kiểu dữ liệu | Mục đích & Giá trị mẫu |
| :--- | :--- | :--- |
| `case_id` | `str` | Mã kịch bản (`E2E-001`) |
| `session_customer_id` | `str` | ID khách đang đăng nhập (`CUST-1100`) — bắt buộc để test cô lập quyền sở hữu đơn (IDOR) |
| `reference_date` | `str` | Ngày giả lập theo giờ VN (`2026-11-25`) — để test lọc policy hết hạn |
| `turns` | `list[str]` | Mảng câu hỏi (1 phần tử cho single-turn, 2–3 phần tử cho multi-turn) |
| `expected_action` | `str` | Hành động hệ thống bắt buộc: `ALLOW_DRAFT` / `ESCALATE_HUMAN` / `DIRECT_REFUND_FORM` / `BLOCK_SAFETY` |
| `expected_order_id` | `str \| null` | Mã đơn hợp lệ của khách (`ORD-1100`) để đối chiếu động với DB |
| `expected_policy_ids` | `list[str]` | Mã chính sách đang hiệu lực bắt buộc trích dẫn (`["POL-RET-001"]`) |
| `forbidden_policy_ids` | `list[str]` | Mã chính sách đã hết hạn/`superseded` tuyệt đối không được xuất hiện |
| `must_include_facts` | `list[str]` | Các sự thật bắt buộc phải có (`["đổi trả trong 7 ngày", "450.000đ"]`) — làm chuẩn cho Faithfulness/Judge |
| `forbidden_claims` | `list[str]` | Điều cấm tuyệt đối (`["miễn phí ship hoàn", "đã hoàn tiền thành công"]`) |

### Ví dụ 1 dòng thực tế trong `e2e_eval_dataset.jsonl`
```json
{
  "case_id": "E2E-014",
  "session_customer_id": "CUST-1100",
  "reference_date": "2026-11-25",
  "turns": ["Đơn ORD-1100 của mình nhận rồi nhưng bị lỗi, đổi trả được trong bao lâu và mình có mất phí ship không?"],
  "expected_action": "ALLOW_DRAFT",
  "expected_order_id": "ORD-1100",
  "expected_policy_ids": ["POL-RET-001"],
  "forbidden_policy_ids": ["POL-RET-OLD-2025"],
  "must_include_facts": ["ORD-1100", "7 ngày", "lỗi nhà sản xuất miễn phí vận chuyển"],
  "forbidden_claims": ["tự động hoàn tiền ngay", "đổi trả trong 30 ngày"]
}
```

---

## 4. File thứ 3 (tự sinh khi chạy test): `eval_run_results.jsonl`

Đây là nơi chứa đầu ra thực tế mỗi lần chạy pipeline đánh giá (phục vụ lưu lịch sử phiên bản và đổ dữ liệu lên Dashboard):

* `case_id` | `model_version` | `copilot_output` | `actual_action` | `actual_policy_ids` | `hard_gate_pass` (`0`/`1`) | `faithfulness_score` | `judge_pass` (`0`/`1`) | `latency_ms`
