# Kế Hoạch Thực Thi (Task 4/6): Mô-đun Hóa Giao Diện `ChatView`, Xóa Phân Loại Từ Khóa Dưới Trình Duyệt & Chuẩn Hóa Hiển Thị Lỗi Kiểm Định

> **Trình tự thực thi:** **Bước 4 / 6** — Thực hiện sau các task Backend lõi (**Task 1–3**), hoàn toàn độc lập trong phạm vi `frontend/` để chuẩn bị nền tảng sạch cho kiểm thử tự động UI ở **Task 6**.
> **Quy tắc:** Dấu tích ở milestone chỉ thể hiện hoàn thành bước triển khai, **không** thay thế bằng chứng kiểm thử thực tế tại Mục 8. Tuyệt đối không lưu secret, API key, PII thật hoặc log thô vào tài liệu này.

---

## 1. Định danh & Trạng thái Task (4 Trục Trạng Thái)

- **Mã Task:** `TASK-20261124-frontend-chat-modularization-and-state-cleanup`
- **Tên Task:** `Tách nhỏ God Component ChatView.tsx (~2.530 dòng) thành các hooks/sub-components rõ trách nhiệm, gỡ bỏ bộ if/else đoán từ khóa câu đệm ở trình duyệt và chuẩn hóa hiển thị lỗi ERROR/WARNING trên EvaluationDashboardView`
- **Thời gian tạo / cập nhật:** `2026-11-25T15:30:00+07:00`
- **Trạng thái Task (`Task Status`):** `COMPLETED`
- **Trạng thái triển khai (`Implementation Status`):** `IMPLEMENTED`
- **Trạng thái kiểm thử (`Verification Status`):** `LOCALLY_VERIFIED`
- **Trạng thái phê duyệt (`Approval Status`):** `APPROVED (Chủ dự án đã yêu cầu thực hiện đầy đủ Task 4)`

---

## 2. Mục tiêu & Kết quả kỳ vọng

- **Mục tiêu:**
  1. Giải quyết cấu trúc "God Component" của `frontend/src/features/chat/ChatView.tsx` (~2.530 dòng trộn lẫn quản lý danh sách khách hàng, polling SQLite 2.5s, SSE streaming, khóa bản nháp FIFO, duyệt nhanh thao tác đơn hàng và hiển thị chính sách) — nguyên nhân gốc gây khó bảo trì, khó viết unit test và dễ nảy sinh lỗi tranh chấp trạng thái (race-condition).
  2. Xóa bỏ khối `if / else if` bắt từ khóa tiếng Việt cứng (bao gồm cả `ronaldo`, `thời tiết`, `phương trình`...) tại `ChatView.tsx#L1003-L1020` đang tự sinh câu phản hồi đệm dưới trình duyệt; chuyển sang dùng thống nhất phản hồi từ `/api/v1/copilot/fast_ack` (kèm 1 câu chờ lịch sự chung duy nhất khi chờ mạng).
  3. Sửa lỗi hiển thị trên `EvaluationDashboardView.tsx` (hiện đang tô màu xám trung tính `neutral` cho các module bị crash `status === 'ERROR'` và dùng chuỗi điều kiện nối tạm để lọc danh mục `category`).
- **Kết quả kỳ vọng:**
  - `ChatView.tsx` gọn nhẹ, chỉ đóng vai trò bố cục (layout container) kết nối các custom hooks (`useCopilotSessions`, `useCopilotStreaming`) và các component con chuyên biệt, giữ nguyên 100% tính năng và giao diện người dùng hiện tại.
  - Không còn logic đoán ý định/từ khóa nghiệp vụ bị nhân bản dưới tầng trình duyệt.
  - Mọi trạng thái `ERROR` / `FAILED` / `WARNING` trên Tab Kiểm định hiển thị đúng mức độ cảnh báo trực quan (đỏ/vàng) và lọc chính xác theo danh mục chuẩn.

---

## 3. Phạm vi & Ngoài phạm vi

- **Trong phạm vi (`In Scope`):**
  - `frontend/src/features/chat/ChatView.tsx` và các module tách ra trong `frontend/src/features/chat/` (`hooks/`, `components/`)
  - `frontend/src/features/evaluation/EvaluationDashboardView.tsx`
  - `frontend/src/types/index.ts` (bổ sung kiểu dữ liệu chặt chẽ cho `EvaluationSummary`, `EvaluationModule`, `PendingDraftItem` thay cho `any`)
- **Ngoài phạm vi (`Out of Scope / Non-Goals`):**
  - Không thay đổi thiết kế mỹ thuật/bố cục UX đã được duyệt của màn hình Nhân viên và Khách hàng.
  - Không đụng tới giao diện cũ Streamlit (`services/ui_service/` — giữ nguyên theo `ADR-001`).
  - Việc cài đặt Vitest / viết bộ test tự động cho các hooks & components mới được tách riêng ở **Task 6**.

---

## 4. Yêu cầu, Đặc tả & ADR liên quan

- **Yêu cầu:** `PG-002`, `FR-UI-001`, `FR-UI-003`, `FR-UI-004` ([Requirements Baseline v1](../product/requirements.md))
- **Đặc tả:** [SPEC-WF-001](../specs/copilot-workflow.md)
- **ADR & Kiến trúc:** [ADR-001 (Primary UI React, Legacy Streamlit)](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md), [AGENTS.md](../../AGENTS.md)

---

## 5. Ràng buộc & Phân loại Rủi ro

- **Mức rủi ro cao nhất (`R0`–`R3`):** `R1`–`R2` (Tái cấu trúc nội bộ thư mục `frontend/src/` không đổi hợp đồng API backend — tham chiếu [RISK_AND_APPROVAL.md](../agent/RISK_AND_APPROVAL.md)).
- **Ràng buộc cứng:**
  - Bảo toàn tuyệt đối toàn bộ các bản vá chống lỗi giao diện đã thực hiện trước đó: (1) không ghi đè ô soạn thảo khi nhân viên đang gõ (`isDraftDirty`), (2) khóa hàng đợi nháp FIFO theo `activeDraftInteractionId`, (3) khóa chống gọi trùng luồng sinh nháp (`inFlightSessionsRef`) và chống lặp câu phản hồi đệm (`hasExistingAck`).
  - Loại bỏ kiểu `any` lỏng lẻo ở các props/state mới tách; `npx tsc --noEmit` và `npm run build` phải sạch lỗi 100%.
- **Cổng phê duyệt (`Approval Gates`):** Xác nhận từ chủ dự án trước khi triển khai.

---

## 6. Hướng giải quyết Kỹ thuật Đề xuất

1. **Phân tách `ChatView` theo kiến trúc Hooks + Presentational Components:**
   - **Hooks (`frontend/src/features/chat/hooks/`):**
     - `useSessionPollingSync.ts`: Quản lý tải danh sách phiên chat, đồng bộ định kỳ 2.5s từ SQLite mà không đè lên bản nháp đang chỉnh sửa (`isDraftDirty`).
     - `useCopilotInference.ts`: Quản lý luồng SSE streaming (`onMeta`, `onToken`, `onDone`, `onError`), khóa chống chạy trùng theo phiên (`inFlightSessionsRef`), và khử trùng lặp câu đệm / bản nháp hàng đợi.
   - **Components (`frontend/src/features/chat/components/`):**
     - `CustomerSessionSidebar.tsx` (Cột 1: chọn khách hàng, tìm kiếm, quản lý phiên chat).
     - `ConversationStreamPanel.tsx` (Cột 2: luồng tin nhắn, trích dẫn câu hỏi trả lời, thanh nhập liệu & chuyển chế độ).
     - `CopilotWorkbenchPanel.tsx` (Cột 3: hàng đợi nháp FIFO, trình soạn thảo/duyệt nháp, thẻ duyệt nhanh thao tác đơn `OrderQuickApprovalCard`, chẩn đoán pipeline & danh sách đơn hàng của khách).
     - `PolicyViewerModal.tsx` & `CustomerOrdersDrawer.tsx`.
2. **Chuẩn hóa sinh câu phản hồi đệm (`fast_ack`) ở chế độ giả lập khách hàng:**
   - Khi gửi tin nhắn giả lập khách hàng có bật tự động gọi Copilot, gọi `apiClient.getFastAck()` (hoặc hiển thị câu đệm trung tính ngắn gọn trong lúc chờ rồi cập nhật theo `customer_acknowledgement` từ sự kiện `meta` đầu tiên của SSE chỉ sau vài chục ms), xóa hoàn toàn 20 dòng `if/else` bắt từ khóa cứng ở client.
3. **Sửa hiển thị trạng thái trên `EvaluationDashboardView.tsx`:**
   - Hiển thị `<Badge variant="danger">ERROR</Badge>` cho `mod.status === 'ERROR'`, `<Badge variant="warning">WARNING</Badge>` cho `mod.status === 'WARNING'`, và hiển thị rõ thông báo `mod.error` ngay bên trong thẻ module khi bị lỗi để kỹ sư nhận biết tức thì.
   - Định nghĩa kiểu TypeScript `EvaluationRunReport` chặt chẽ trong `frontend/src/types/index.ts`.

---

## 7. Các bước triển khai (Milestones)

- [x] **M1 (`[VERIFIED]`):** Bổ sung đầy đủ các interface TypeScript chặt chẽ vào `frontend/src/types/index.ts` và tách custom hooks (`useResizablePanels`, `useSessionPollingSync`, `useCopilotInference`, `useOrderQuickApproval`) giữ nguyên toàn bộ bất biến chống race-condition (`isDraftDirty`, khóa FIFO `activeDraftInteractionId`, `inFlightSessionsRef`, `hasExistingAck`).
- [x] **M2 (`[VERIFIED]`):** Tách `constants.ts` và 6 component con (`CustomerSessionSidebar`, `ConversationStreamPanel`, `CopilotWorkbenchPanel`, `OrderQuickApprovalCard`, `PolicyTextRenderer`, `PolicyViewerModal`), rút gọn `ChatView.tsx` xuống **253 dòng** và xóa hoàn toàn khối `if/else` đoán từ khóa câu đệm ở trình duyệt.
- [x] **M3 (`[VERIFIED]`):** Cập nhật `EvaluationDashboardView.tsx` dùng kiểu dữ liệu chặt chẽ, `normalizeModuleCategory()`, huy hiệu cảnh báo `ERROR` (đỏ) / `WARNING` (vàng) và hiển thị chi tiết `mod.error` trực quan khi module lỗi/thất bại.
- [x] **M4 (`[VERIFIED]`):** Kiểm tra biên dịch TypeScript (`tsc --noEmit`), đóng gói production (`vite build`), chạy `test:unit` và kiểm tra hợp đồng DTO backend–frontend (`test_contracts_and_integration.py`).

---

## 8. Chiến lược Kiểm thử & Bằng chứng Thực thi

- **Các lệnh kiểm thử an toàn đã chạy:**
  - `.\frontend\node_modules\.bin\tsc.cmd -p frontend/tsconfig.json --noEmit`
  - `npm --prefix frontend run build` (`tsc && vite build`)
  - `npm --prefix frontend run test:unit`
  - `python -m pytest tests/test_contracts_and_integration.py -v`
- **Kết quả kiểm thử quan sát được:**
  - `Command:` `tsc --noEmit` + `npm --prefix frontend run build` + `npm --prefix frontend run test:unit` + `pytest tests/test_contracts_and_integration.py` + DoD assertions
  - `Result:` `tsc --noEmit` (0 lỗi), `vite build` (`1524 modules transformed`, `✓ built in 5.33s`), `test:unit` (`4/4 passed`), `pytest` (`11 passed in 4.90s`), `ChatView_LINES: 253` (< 350), `BANNED_TERMS: []`, `BROKEN_DOC_LINKS: 0`.
  - `Limitations:` Kiểm thử component/UI mức DOM cho các hooks & sub-components vừa tách sẽ được bổ sung ở **Task 6**.

---

## 9. Phụ thuộc & Điểm nghẽn (Dependencies & Blockers)

- **Phụ thuộc:** Đã hoàn thành sau **Task 1–3**.
- **Điểm nghẽn hiện tại:** Không còn điểm nghẽn; sẵn sàng cho **Task 5** và **Task 6**.

---

## 10. Tiêu chí Nghiệm thu (Definition of Done)

- [x] `ChatView.tsx` giảm xuống **253 dòng** (< 350 dòng), tách rõ hooks (`hooks/`) và presentational components (`components/`).
- [x] Không còn đoạn `if/else` bắt từ khóa tiếng Việt (`ronaldo`, `thời tiết`, `phương trình`...) để chế câu đệm trong mã nguồn `frontend/src/features/chat/`.
- [x] Trên `EvaluationDashboardView.tsx`, module `status: "ERROR"` hiển thị badge đỏ `ERROR` và bóc tách rõ thông điệp `mod.error`; trạng thái `WARNING` hiển thị badge vàng `WARNING`.
- [x] `tsc --noEmit`, `npm --prefix frontend run build`, `npm --prefix frontend run test:unit` và `tests/test_contracts_and_integration.py` pass 100%.

---

## 11. Nhật ký Quyết định & Thay đổi Kế hoạch

| Thời gian | Quyết định / Thay đổi | Lý do / Bằng chứng | Trạng thái (`Confirmed` / `Observed`) |
| --- | --- | --- | --- |
| `2026-11-24T23:12:00+07:00` | Lập kế hoạch Task 4 tách riêng phần mô-đun hóa Frontend & chuẩn hóa hiển thị lỗi | `ChatView.tsx` hiện dài >2.500 dòng gây khó test tự động; `EvaluationDashboardView.tsx#L527` đang gán badge xám `neutral` cho module bị `ERROR` | `Observed` |
| `2026-11-25T15:30:00+07:00` | Triển khai & nghiệm thu đầy đủ M1–M4 | Tách 4 hooks + 6 components con, rút `ChatView.tsx` còn 253 dòng, chuẩn hóa `EvaluationDashboardView.tsx` và pass toàn bộ `tsc`, `vite build`, `test:unit`, `test_contracts_and_integration.py` | `Confirmed` |

---

## 12. Tiến độ Hiện tại & Tài liệu Tham chiếu

- **Đã hoàn thành:** Triển khai và kiểm thử cục bộ đầy đủ **Task 4/6**.
- **Hành động tiếp theo:** Chuyển sang **Task 5/6** (`TASK-20261124-overhaul-evaluation-suite-and-release-gates-plan.md`) khi chủ dự án yêu cầu.
- **Tham chiếu:** [ADR-001](../decisions/ADR-001-primary-ui-react-legacy-streamlit.md), [REPO_GUIDE.md](../agent/REPO_GUIDE.md), [verification.md](../development/verification.md).
