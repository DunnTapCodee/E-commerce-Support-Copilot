# 01 — Nền tảng Mã nguồn, Dữ liệu & Đường ống Thành phần (Ch. 14, 16, 17)

> **Phạm vi Checklist:** Mục **1 – 9** thuộc nhóm `I.A` và `I.B` trong [Master Checklist Testing](./README.md).

---

## 1. Nền tảng Mã nguồn (Ch. 14)

### 1.1 Static Analysis & Linting (Mục 1 — `[Đã có]`)
* Kiểm tra cú pháp, AST Python trên toàn bộ `services/`, `contracts/`, `scripts/`, `evaluation/` và code TypeScript trong `frontend/`.
* **Static Guard bắt buộc trong CI:**
  * Zero `verify=False` (tuân thủ [ADR-004](../decisions/ADR-004-tls-verification-default-enabled.md)).
  * Zero `hours=12` / cộng lệch giờ thủ công (tuân thủ [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md)).
  * Kiểm tra tính hợp lệ của Agent Skills (`python scripts/validate_skills.py`) và liên kết nội bộ trong `docs/**/*.md`.

### 1.2 Static Type Checking (Mục 2 — `[Đã có]`)
* **Backend:** Kiểm tra kiểu dữ liệu Pydantic DTO (`contracts/schemas.py`) và type hints Python ở các service cốt lõi.
* **Frontend:** Chạy `tsc --noEmit` đảm bảo `0` lỗi kiểu TypeScript giữa API payload, state hooks và UI components.

---

## 2. Kiểm định Dữ liệu & Chống Rò rỉ (Ch. 16)

### 2.1 Data Schema & Integrity Validation (Mục 3 — `[Đã có]`)
* Kiểm tra tính toàn vẹn của `policies.json` và `mock_orders.json`:
  * Tính duy nhất (`uniqueness`) của `policy_id` / `order_id`.
  * Kiểu dữ liệu hợp lệ, không âm (`non-negative amount`), trạng thái đơn hàng và danh mục `TARGET_INTENTS` hợp lệ (`OD-004`).

### 2.2 Temporal & Timezone Policy Validation (Mục 4 — `[Một phần / Mock]`)
* Kiểm chứng quy tắc lọc hiệu lực chính sách theo múi giờ Việt Nam thực tế `Asia/Ho_Chi_Minh` (`+07:00`, theo [ADR-003](../decisions/ADR-003-vietnam-time-no-12h-offset.md)):
  * Chính sách có trạng thái `expired` hoặc `superseded` hoặc quá hạn `effective_to` theo giờ `+07:00` (đặc biệt qua ranh giới nửa đêm `23:59 -> 00:01`) phải bị chặn hoàn toàn.
  * Tương thích khi đọc lẫn timestamp cũ (naive) với dữ liệu mới có offset `+07:00`, sắp xếp đúng thứ tự thời gian thực, không bị lệch 12 giờ.

### 2.3 Data Leakage & Split Contamination Check (Mục 5 — `[Cần bổ sung]`)
* **Mục tiêu:** Đảm bảo điểm đánh giá NLU/RAG không bị "ảo" do trùng lặp mẫu.
* **Kiểm tra tự động:**
  * Quét chuẩn hóa (lowercase, stripped whitespace/punctuation) giữa tập huấn luyện / few-shot của ML fallback (`ML-model/`, tập train) với tập benchmark (`data/eval/nlu_benchmark.csv`, `data/eval/real_vi_handwritten.csv`, `data/retrieval_eval.json`).
  * Phát hiện trùng lặp exact-match hoặc near-duplicate vượt ngưỡng giữa các split để báo lỗi `Leakage Detected` trước khi đánh giá.

---

## 3. Đường ống & Thành phần Đơn lẻ (Ch. 17)

### 3.1 Backend Unit Testing (Mục 6 — `[Đã có]`)
* Bao phủ các hàm xử lý cốt lõi cô lập trên thư mục/DB tạm (`tempfile.TemporaryDirectory`):
  * Chuẩn hóa tiếng Việt không dấu/lỗi gõ phím (`normalizer.py`).
  * Trích xuất thực thể (`order_id`, số điện thoại, `tracking_code`).
  * LRU cache đơn hàng, quản lý trạng thái hội thoại (`dialogue_state`), kiểm toán & rollback chính sách (`policy_manager.py`).

### 3.2 Frontend Unit Testing (Mục 7 — `[Đã có]`, cần mở rộng sang hooks/time ở Task 6)
* Hiện có kiểm thử `chat-helpers.ts` (sắp xếp khách hàng ưu tiên trên `/staff`, trích dẫn câu hỏi kiểu Messenger, trích xuất/render `[POL-...]`).
* Định hướng bổ sung (liên kết [Task 6](../tasks/TASK-20261124-automated-testing-e2e-and-ci-hardening-plan.md)): Kiểm thử `frontend/src/lib/time.ts`, SSE parser, hooks (`useCopilotInference`, `useSessionPollingSync`, `useOrderQuickApproval`) và render trạng thái lỗi Dashboard.

### 3.3 Artifact Loading & Reproducibility Testing (Mục 8 — `[Một phần / Mock]`)
* Kiểm chứng quá trình nạp artifact ML Module 1 (`artifacts/models/intent/` / `ML-model/`) và vector index (`artifacts/vector_store/policy_index.pkl`):
  * Khi artifact vắng mặt, bị hỏng (corrupted), hoặc lệch phiên bản thư viện (ví dụ sklearn `1.6.1` vs `1.9.1`), hệ thống **phải báo lỗi tường minh**, cập nhật cờ `has_ml_artifacts = False` và chuyển trạng thái `degraded` thay vì sập ngầm hay trả nhãn giả.

### 3.4 Indexing & Training Pipeline Sanity Smoke Testing (Mục 9 — `[Cần bổ sung]`)
* Chạy thử luồng lập chỉ mục (`/sync-kb`, ingest từ `policies.json`) và pipeline train mô hình phân loại ML fallback trên một tập dữ liệu siêu nhỏ (toy/smoke dataset) trong thư mục tạm:
  * Xác nhận pipeline chạy thông từ đầu đến cuối (end-to-end training/indexing), xuất artifact hợp lệ và không ghi đè vào artifact thật của repo.
