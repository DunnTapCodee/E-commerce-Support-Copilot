# Execution Plan — Runtime Safety Envelope 2 Nhánh & Gợi ý Ground Truth 100% cho Nhân viên

> **Cách dùng:** Plan chuẩn / liên ranh giới (`docs/agent/TASK_PROTOCOL.md`).
> **Quy tắc:** Ô milestone và kết quả kiểm chứng ở Mục 6 phản ánh đúng lần chạy kiểm chứng sau chỉnh sửa cuối cùng.

---

## 1. Định danh & Trạng thái Tác vụ

- **Task ID:** `TASK-20261204-two-tier-runtime-safety-envelope-and-ground-truth-hints-plan`
- **Tên tác vụ:** Tách Post-Generation Safety Envelope thành Nhánh 1 Chặn cứng (Cam kết trái thẩm quyền / Injection) và Nhánh 2 Cảnh báo Đối chiếu Mềm (Giữ nguyên bản nháp + Chỉ rõ chỗ sai + Ground Truth chuẩn 100%)
- **Thời điểm Tạo / Cập nhật:** `2026-12-04T12:59:00+07:00`
- **Task Status:** `COMPLETED`
- **Implementation Status:** `IMPLEMENTED`
- **Verification Status:** `LOCALLY_VERIFIED`
- **Approval Status:** `APPROVED` *(Đã được người dùng phê duyệt thực thi đầy đủ trên `contracts/schemas.py`, `contracts/safety.py`, `conversation_service`, `gateway`, `frontend/`, và regression tests)*

---

## 2. Mục tiêu & Kết quả Kỳ vọng

- **Vấn đề hiện tại:**
  - Hiện nay, `evaluate_runtime_safety_envelope()` trong `contracts/safety.py` xử lý **mọi** cảnh báo của `evaluate_response_faithfulness()` hoặc numeric-grounding (`faithfulness_score < 0.70`, ví dụ `67%` do một câu mời lịch sự ở cuối thư hoặc 1–2 chi tiết chưa khớp) giống hệt như lỗi tự ý hứa hoàn tiền/voucher: đặt `allow_llm = False` và `finalize_draft_with_safety()` xóa toàn bộ bản nháp LLM để thay bằng câu chờ `SAFE_ESCALATION_DRAFT`.
  - Vì Copilot là trợ lý soạn thảo **Human-in-the-Loop (HITL)** (nhân viên luôn đọc, sửa và bấm Duyệt gửi trước khi tới tay khách), việc xóa trắng một bản nháp đúng 80–90% chỉ vì câu xã giao hoặc 1–2 chi tiết cần đối chiếu làm giảm hiệu suất nhân viên và che mất chỗ cần sửa.
- **Kiến trúc Mục tiêu (Runtime Safety Envelope 2 Nhánh):**
  1. **Nhánh 1 — Chặn cứng (Hard Block: `is_hard_fail = True`, `allow_llm = False`, `action_type = "ESCALATE_HUMAN"`):**
     - Chỉ kích hoạt bởi các chốt chặn tất định bằng regex/rule trong `evaluate_runtime_safety_envelope()`:
       - Prompt Injection / Jailbreak (`evaluate_prompt_injection`)
       - Tự ý hứa hoàn tiền / chuyển khoản / bồi thường (`refund_promise_match` khi `order_data.status` không thuộc `{"REFUND_PENDING", "CANCELLED", "RETURN_APPROVED"}`)
       - Tự ý hứa cấp/tặng/đền voucher hoặc giảm trừ (`voucher_promise_match`)
       - Tự ý hứa mở kiện / can thiệp niêm phong kho (`warehouse_promise_match`)
     - **Hành vi:** Hủy bản nháp LLM và thay bằng `SAFE_ESCALATION_DRAFT` (`blocked_safety_envelope`), gán `agent_guidance = AGENT_GUIDANCE["safety_envelope_blocked"]`.
  2. **Nhánh 2 — Cảnh báo Đối chiếu Mềm (Soft Grounding Advisory: `is_hard_fail = False`, `allow_llm = True`, `action_type = "PROCEED_TO_LLM"`):**
     - Kích hoạt khi **Nhánh 1 sạch**, nhưng `evaluate_response_faithfulness()` hoặc `find_ungrounded_numbers()` phát hiện sai lệch số liệu hoặc câu chưa tìm thấy căn cứ (bất kể sai 1 hay nhiều câu).
     - **Hành vi (`Implemented`):** Giữ nguyên toàn bộ `draft_text` của LLM trong ô soạn thảo (`grounding_warning`), chỉ rõ các điểm nghi vấn trong `violations`, và đính kèm dữ liệu chuẩn 100% `ground_truth_hints` trích từ `order_data` + `citations`.
- **Kết quả kỳ vọng:**
  - Chặn tuyệt đối 100% lời hứa hoàn tiền/voucher/kho trái thẩm quyền và prompt injection ở Nhánh 1.
  - Không còn mất bản nháp oan vì câu mời xã giao cuối thư hay sai lệch nhỏ; nhân viên nhìn rõ ngay chỗ sai kèm Ground Truth chuẩn 100% để sửa và gửi trong vài giây.

---

## 3. Phạm vi & Ngoài phạm vi

- **Trong phạm vi (In Scope):**
  - `contracts/schemas.py` (thêm `ground_truth_hints: List[str] = Field(default_factory=list)` tương thích ngược vào `GuardrailResult`).
  - `contracts/safety.py` (`build_ground_truth_hints()`, tinh chỉnh `PURE_COURTESY_PATTERNS` cho câu mời lịch sự không chứa số liệu/cam kết, và tách 2 nhánh trong `evaluate_runtime_safety_envelope()`).
  - `services/conversation_service/src/policies/templates.py`, `turn_finalizer.py`, và `main.py` (`/chat` + `/chat_stream`).
  - `services/gateway/src/main.py` (đồng bộ fallback theo `SPEC-WF-001` Mục 3 bước 8).
  - `frontend/src/types/index.ts` và `frontend/src/features/chat/components/CopilotWorkbenchPanel.tsx` (hiển thị banner Đỏ cho Nhánh 1 và Cam/Vàng cho Nhánh 2 kèm `violations` + `ground_truth_hints`).
  - Cập nhật specs (`docs/specs/copilot-workflow.md`, `docs/product/requirements.md`, `docs/architecture/overview.md`) và regression tests (`tests/test_guardrails.py`, `tests/test_conversation_service.py`, `tests/test_contracts_and_integration.py`, `tests/test_testing_system_resilience.py`).
- **Ngoài phạm vi (Non-Goals):**
  - Thay đổi các chốt chặn Vòng 1 trong `ResponsePolicyDispatcher` (IDOR, chính sách hết hạn, `DIRECT_REFUND_FORM`, `low_confidence_abstain`, chống thao túng/kho/thương hiệu giữ nguyên).
  - Thêm lời gọi LLM-as-a-Judge ở hot path (hậu kiểm giữ nguyên 100% tất định, ~0ms và chạy được offline).
  - Thay đổi `INTENT_CONFIDENCE_THRESHOLD = 0.60` hay trọng số ML fallback.

---

## 4. Requirements, Specifications & ADRs Liên quan

- **Requirements:** `BR-003`, `FR-UI-003`, `SC-002`, `SC-005`, `SC-006`, `OD-005` ([Requirements Baseline](../product/requirements.md))
- **Specifications:** `SPEC-WF-001` ([Copilot End-to-End Workflow](../specs/copilot-workflow.md))
- **Architecture & Testing:**
  - [Architecture Overview](../architecture/overview.md)
  - [Testing 04 — Guardrails & Security](../testing/04-guardrails-security-privacy-and-versioning.md)
  - [Repository Guide](../agent/REPO_GUIDE.md)

---

## 5. Các bước Triển khai Chi tiết (Thực hiện Sau khi được Duyệt)

1. **Shared Contracts (`contracts/schemas.py` & `contracts/safety.py`)**
   - Thêm `ground_truth_hints: List[str] = Field(default_factory=list)` vào `GuardrailResult`.
   - Viết `build_ground_truth_hints(order_data, citations)` trích xuất thông tin chuẩn 100% từ `order_data` và top active `citations` (`[doc_id] title: ...`).
   - Mở rộng `PURE_COURTESY_PATTERNS` để bỏ qua các câu mời xã giao cuối thư không chứa số liệu hay cam kết tài chính/chính sách.
   - Cập nhật `evaluate_runtime_safety_envelope()` tách `hard_violations` (Nhánh 1: `allow_llm=False`, `is_hard_fail=True`) khỏi `grounding_violations` (Nhánh 2: `allow_llm=True`, `is_hard_fail=False`, `hallucination_detected=True`, điền `violations` + `ground_truth_hints`).

2. **Conversation Service & Gateway**
   - `services/conversation_service/src/policies/templates.py`: Thêm `AGENT_GUIDANCE["safety_grounding_warning"]`.
   - `services/conversation_service/src/policies/turn_finalizer.py`: Trong `finalize_draft_with_safety()`, chỉ thay thế bằng `SAFE_ESCALATION_DRAFT` khi `not runtime_guard.allow_llm` (Nhánh 1); khi `runtime_guard.allow_llm` là `True` và `hallucination_detected` là `True`, giữ nguyên `cleaned_draft` và trả `gen_mode = "grounding_warning"`.
   - `services/conversation_service/src/main.py` & `services/gateway/src/main.py`: Ánh xạ đúng `AGENT_GUIDANCE` cho `blocked_safety_envelope` và `grounding_warning` trên `/chat`, `/chat_stream` (`done` event + SQLite) và Gateway fallback.

3. **Frontend Staff UI (`frontend/src/types/index.ts` & `CopilotWorkbenchPanel.tsx`)**
   - Thêm `ground_truth_hints?: string[];` vào `GuardrailResult`.
   - Hiển thị banner Đỏ (`rose-*`) cho Nhánh 1 (`!guardrail.allow_llm`) và banner Cam/Vàng (`amber-*`) cho Nhánh 2 (`guardrail.allow_llm && (guardrail.hallucination_detected || guardrail.violations?.length)`), liệt kê rõ `violations` ("Điểm nghi vấn trong nháp") và `ground_truth_hints` ("Dữ liệu chuẩn 100% để đối chiếu").

4. **Regression Tests & Kiểm chứng**
   - Cập nhật/bổ sung tests trong `tests/test_guardrails.py`, `tests/test_conversation_service.py`, `tests/test_contracts_and_integration.py` cho: Nhánh 1 hard-fail, Nhánh 2 giữ nháp + chỉ lỗi + Ground Truth 100%, câu mời lịch sự không bị phạt nhầm, và parity REST/SSE/SQLite/Gateway.

---

## 6. Kết quả Kiểm chứng Quan sát được (Đã chạy sau chỉnh sửa cuối)

1. **Bộ Python offline (`7` suites):**
   - `$env:DISABLE_EXTERNAL_LLM="true"; $env:DISABLE_CONTINUAL_LEARNING_CSV_EXPORT="true"; python -m pytest tests/test_guardrails.py tests/test_conversation_service.py tests/test_contracts_and_integration.py tests/test_testing_foundations.py tests/test_testing_behavioral.py tests/test_testing_system_resilience.py tests/test_multi_order_disambiguation.py -v` -> **`98 passed in 28.24s`** (`exit code 0`).
2. **Kiểm tra Frontend (`frontend/`):**
   - `npx tsc --noEmit` -> `exit code 0`.
   - `npm run test:unit` -> **`8/8 passed`** (`exit code 0`).
   - `npm run build` -> `vite build` thành công trong `3.01s` (`exit code 0`).
3. **Giới hạn bằng chứng:** Chạy kiểm chứng cục bộ offline với mock LLM; chưa kiểm tra thủ công trực tiếp trên giao diện VM live sau khi rebuild Docker.
