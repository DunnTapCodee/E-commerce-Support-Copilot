# Giao thức Kỹ thuật Ngữ cảnh & Bộ nhớ — Phần mở rộng v0.2 (Baseline v1)

> **Mục đích:** Giao thức vận hành cho Coding Agents để nạp ngữ cảnh tăng dần (progressive loading), quản lý Execution Plans và Handoffs đa phiên, đối chiếu trạng thái repo trực tiếp và theo dõi tiến độ mà không trùng lặp kiến thức dự án.
> **Phạm vi:** Thuộc **Reusable Core** của Agent Harness v0.2. Các đường dẫn và câu lệnh đặc thù dự án được tra cứu qua `docs/agent/REPO_GUIDE.md`.

---

## 1. Các tầng Bộ nhớ & Vòng đời

Ngữ cảnh (context) là thứ được nạp vào lượt hiện tại; bộ nhớ (memory) là thứ tồn tại bền vững qua các lượt hoặc các session. Không bao giờ coi bộ nhớ cũ là bằng chứng cho trạng thái hiện tại của repo.

| Tầng | Mục đích | Vị trí Chuẩn | Vòng đời | Mức độ Thẩm quyền |
| --- | --- | --- | --- | --- |
| **Working Context** | Thông tin ngắn hạn nạp cho lượt/session đang chạy (prompt, kết quả tool gần đây, đoạn file đang đọc). | Cửa sổ hội thoại trong bộ nhớ | Tạm thời; bị loại bỏ hoặc nén (compact) khi session kết thúc. | Chỉ có giá trị ở lượt hiện tại; phải đọc lại nếu file thay đổi. |
| **Task Memory** | Trạng thái bền vững cho tác vụ phức tạp/đa phiên: Execution Plan và Session Handoff. | File theo phạm vi task khi được kích hoạt (VD: `docs/tasks/<task-id>-plan.md`, `docs/tasks/<task-id>-handoff.md`) dùng `docs/agent/templates/`. | Tạo khi kích hoạt Standard/Extended; cập nhật tại các checkpoint; đóng/lưu trữ khi xong task. | Ảnh chụp lịch sử của ý định & tiến độ tại mốc thời gian; xếp sau Git hiện hành và Specs đã duyệt. |
| **Project Knowledge** | Tài liệu hệ thống dài hạn: Architecture, Requirements, Specifications, ADRs, Assumptions, Verification Matrix. | `docs/architecture/`, `docs/product/`, `docs/specs/`, `docs/decisions/`, `docs/development/`, `docs/assumptions.md` | Sống lâu dài; chỉ cập nhật khi kiến trúc, yêu cầu hoặc baseline kiểm chứng thay đổi. | Có thẩm quyền cho *hành vi mong muốn* (`Confirmed`) và *thiết kế đã ghi nhận* (`Observed`). |
| **External State** | Chân lý hiện thực trực tiếp của code, lịch sử, tests và tasks. | Git (`HEAD`, working tree, diff, branches), filesystem, issue/PR tracker, kết quả chạy test mới nhất. | Trạng thái thời gian thực liên tục. | Thẩm quyền kỹ thuật cao nhất cho *những gì đang tồn tại* và *những gì đang pass*. |

---

## 2. Chiến lược Nạp Ngữ cảnh Tăng dần (Progressive Context Loading)

**Không** đọc toàn bộ cây `docs/` hay quét cả codebase ở mọi tác vụ. Nạp ngữ cảnh theo 4 tầng tăng dần và dừng mở rộng ngay khi đủ bằng chứng:

1. **Tầng 1 — Sứ mệnh & Kiểm tra Trực tiếp (Luôn chạy):**
   - Đọc yêu cầu của người dùng và `AGENTS.md`.
   - Chạy kiểm tra Git chỉ đọc (`git status --short`, nhánh hiện tại, commit `HEAD`) để nhận diện các chỉnh sửa đang có cần bảo vệ.
2. **Tầng 2 — Điều hướng & Bộ nhớ Tác vụ Hiện hành (Luôn định tuyến, nạp memory nếu nối lại việc cũ):**
   - Đọc `docs/agent/REPO_GUIDE.md` làm bản đồ điều hướng repo để định vị modules liên quan, vùng nhạy cảm và đầu mối tài liệu.
   - Đọc `docs/development/verification.md` làm Single Source of Truth cho danh mục test, lệnh kiểm chứng an toàn và phân loại side-effect.
   - Nếu đang tiếp tục tác vụ dang dở, nạp Session Handoff và/hoặc Execution Plan đang hoạt động của tác vụ đó.
3. **Tầng 3 — Kiến thức Dự án Có Mục tiêu (Đọc theo Nhu cầu Phạm vi Task):**
   - Chỉ nạp đúng các Requirement IDs (`docs/product/requirements.md`), Specification (`docs/specs/*.md`), ADR (`docs/decisions/ADR-*.md`), Assumption (`docs/assumptions.md`) hoặc mục trong Verification matrix (`docs/development/verification.md`) bị tác động trực tiếp.
   - Nạp `docs/agent/RISK_AND_APPROVAL.md` khi hành động tiệm cận ranh giới R2/R3 hoặc side effects chưa rõ.
4. **Tầng 4 — Artifacts Triển khai & Kiểm chứng (Đọc Đúng Đoạn Cần thiết):**
   - Chỉ đọc đúng source files, contracts, configs và test files cần để triển khai và kiểm chứng thay đổi.
   - Không đọc lại các file tĩnh không đổi đã nạp trong session; luôn kiểm tra lại các file có thay đổi sau khi chỉnh sửa hoặc sau thao tác bên ngoài.

---

## 3. Ngưỡng Kích hoạt Plan & Handoff (Adaptive Overhead)

Tách biệt **chi phí lập kế hoạch** (phụ thuộc độ phức tạp và thời lượng đa phiên) khỏi **mức độ chặt chẽ của phê duyệt/kiểm chứng** (phụ thuộc mức rủi ro `R0`–`R3` trong `docs/agent/RISK_AND_APPROVAL.md`):

| Kịch bản | Execution Plan Lưu file? | Session Handoff Lưu file? | Hành động |
| --- | --- | --- | --- |
| **Fast Path** (tác vụ nhỏ, xong trong 1 phiên) | **Không** | **Không** | Nêu ngắn gọn ý định trong chat, thực thi, kiểm chứng và báo cáo súc tích. |
| **Standard Path — 1 Phiên** (sửa nhiều file hoàn tất trong 1 phiên, gồm cả `R2` được ủy quyền) | **Không** (dùng plan ngắn trong chat) | **Không** | Phác thảo plan ngắn trong hội thoại; chỉ tạo handoff nếu phiên phải dừng giữa chừng hoặc gặp blocker. |
| **Extended Path / Đa Phiên / Migration Nhạy cảm** (làm nhiều phiên, thiết kế liên ranh giới lớn, hoặc `R3` theo giai đoạn) | **Có** (`docs/agent/templates/EXECUTION_PLAN.md`) | **Có, khi tạm dừng/chuyển giao** (`docs/agent/templates/SESSION_HANDOFF.md`) | Duy trì plan theo phạm vi task và cập nhật handoff trước khi kết thúc phiên hoặc chờ cổng R3/phê duyệt. |
| **Hoàn thành & Được chấp nhận** | Đóng / Lưu trữ | Đóng / Lưu trữ | Đánh dấu trạng thái `COMPLETED` (hoặc xóa file tạm nếu được yêu cầu) để không tồn đọng plan cũ. |

Lưu ý: Công việc `R2` đã được ủy quyền trong phạm vi thống nhất có thể tiến hành không cần xin phép từng bước (nhưng vẫn phải kiểm tra consumer & verification tương xứng); chỉ các hành động `R3`, thay đổi phạm vi/hành vi và cổng phê duyệt tường minh mới phải dừng lại xin phép.

---

## 4. Thứ tự Thẩm quyền Nguồn & Giải quyết Xung đột

Khi thông tin mâu thuẫn giữa các file hoặc các session, giải quyết theo thứ tự ưu tiên nghiêm ngặt sau:

1. **An toàn, Quyền hạn & Chỉ dẫn Tường minh của Người dùng (`AGENTS.md`, `RISK_AND_APPROVAL.md`, prompt hiện tại):** Ghi đè mọi chỉ dẫn khác về những hành động được phép làm.
2. **Git & Filesystem Trực tiếp (`git status`, `git diff`, `HEAD`, file thực tế trên đĩa):** Thẩm quyền duy nhất về *trạng thái workspace hiện tại*. Nếu Handoff ghi một file đã sửa hoặc nhánh đã checkout nhưng Git thực tế nói khác, **Git thực tế thắng** — và phải báo cáo sự sai lệch đó.
3. **Requirements, Specifications & ADRs đã Duyệt (các mục `Confirmed`):** Thẩm quyền về *hành vi sản phẩm/kiến trúc mong muốn*. Nếu code lệch khỏi requirement `Confirmed`, coi đó là thiếu sót triển khai hoặc bug (không âm thầm hạ cấp requirement).
4. **Kết quả Kiểm chứng Mới nhất:** Thẩm quyền về *tình trạng test/build hiện tại*. Kết quả pass ghi trong Handoff cũ chỉ áp dụng cho snapshot commit/diff tại thời điểm bàn giao.
5. **Báo cáo Lịch sử & Quan sát Chưa xác nhận (`Observed` / `reports/*`):** Chỉ xem là ngữ cảnh lịch sử, tuyệt đối không coi là product requirements ràng buộc.

---

## 5. Vòng đời Bộ nhớ & Quy tắc Vệ sinh Dữ liệu

1. **Ghi nhận (Capture):** Chỉ ghi các quyết định có tín hiệu cao, đường dẫn file, requirement IDs, câu lệnh/kết quả kiểm chứng chính xác và blockers còn lại. Không dán nguyên file code dài, log terminal dài, secrets, API keys, tokens hay PII thô.
2. **Gắn nhãn (Validate):** Gắn trạng thái nhận thức/thực thi cho mọi phát biểu:
   - `Confirmed` (đã được người dùng duyệt) | `Observed` (đã xác minh trong repo/runtime) | `Planned` (chưa code) | `Implemented` (đã code, chưa kiểm chứng) | `Verified` (có bằng chứng test mới) | `Blocked` (dừng do phụ thuộc/phê duyệt) | `Unknown` (chưa xác minh).
3. **Cập nhật (Update):** Làm mới tiến độ và bằng chứng kiểm chứng khi hoàn thành milestone hoặc phạm vi thay đổi.
4. **Đóng & Lưu trữ (Close & Archive):** Khi tác vụ đạt `COMPLETED`, đánh dấu đóng Plan/Handoff để các agent sau không nhầm việc đã xong thành tác vụ đang mở.

---

## 6. Giao thức Khôi phục Session (Liên tục Đa Phiên)

Khi bắt đầu một session mới để làm tiếp công việc trước đó, thực hiện tuần tự 5 bước sau mà không hỏi lại người dùng những thông tin đã có sẵn trong repo:

### Bước 1 — Xác định Tác vụ Mục tiêu
- Xác định tác vụ từ yêu cầu người dùng hoặc tìm Execution Plan / Session Handoff đang mở.
- Nếu có nhiều tác vụ dang dở và mục tiêu chưa rõ, hỏi ngắn gọn để làm rõ trước khi sửa file.

### Bước 2 — Nạp Ngữ cảnh Liên quan (Tăng dần)
- Đọc `AGENTS.md` và `docs/agent/REPO_GUIDE.md`.
- Đọc Session Handoff và/hoặc Execution Plan của tác vụ.
- Chỉ nạp các Requirements, Specifications, ADRs và quy tắc Verification được liệt kê trong hướng dẫn khôi phục của Handoff.

### Bước 3 — Đối chiếu Trạng thái Hiện tại với Snapshot
- Chạy kiểm tra Git chỉ đọc: `git status --short`, nhánh hiện tại (`git rev-parse --abbrev-ref HEAD`), và commit `HEAD` (`git rev-parse --short HEAD`).
- So sánh trạng thái thực tế với **Repository Snapshot** trong Handoff:
  - Các thay đổi lúc bàn giao đã được commit, sửa tiếp hay revert chưa?
  - Có file mới chưa track hoặc file người dùng vừa sửa cần bảo vệ không?
- Kiểm tra các file cụ thể trong mục Đã xong / Còn lại để xác nhận thực tế trên đĩa. Báo cáo mọi xung đột trước khi làm tiếp.

### Bước 4 — Tiếp tục Thực thi
- Chọn bước tiếp theo chưa hoàn thành và không bị block từ trạng thái đã đối chiếu.
- Không áp lại những thay đổi đã có sẵn; không chạy lệnh git phá hủy; thực hiện các bước `R0`/`R1` và `R2` đã được ủy quyền trong phạm vi, và dừng xin phép trước mọi hành động `R3`, thay đổi phạm vi/hành vi hoặc cổng phê duyệt (`docs/agent/RISK_AND_APPROVAL.md`).

### Bước 5 — Kiểm chứng & Cập nhật Bộ nhớ
- Chạy các lệnh kiểm chứng an toàn, cô lập đã ánh xạ trong `docs/development/verification.md`.
- Cập nhật Execution Plan / Session Handoff với bằng chứng mới, hoặc đánh dấu `COMPLETED` nếu mọi acceptance criteria đã đạt.

---

## 7. Chiến lược Theo dõi Tiến độ (Không tạo Tracker Cạnh tranh)

Để giữ Single Source of Truth, **không tạo file `PROGRESS.md` toàn cục** hay file backlog trùng lặp:

- **Trạng thái Code & Thay đổi:** Theo dõi tự nhiên qua Git (`branch`, `HEAD`, `git status`, `git diff`, Pull Requests).
- **Trạng thái Sản phẩm / Kiểm chứng Dài hạn:** Theo dõi trong `docs/product/requirements.md` và `docs/development/verification.md`.
- **Trạng thái Tác vụ Đa phiên Đang chạy:** Theo dõi trong Execution Plan và Session Handoff của riêng tác vụ đó (`docs/agent/templates/`).

Luôn tách bạch **4 Trục Trạng thái** trong plans, handoffs và báo cáo:
1. **Task Status:** `NOT_STARTED | IN_PROGRESS | BLOCKED | COMPLETED | ARCHIVED`
2. **Implementation Status:** `PLANNED | IN_PROGRESS | PARTIAL | IMPLEMENTED` (mức sẵn sàng kiểm chứng theo dõi độc lập qua Trục 3)
3. **Verification Status:** `NOT_VERIFIED | LOCALLY_VERIFIED | INTEGRATION_VERIFIED | BLOCKED`
4. **Approval Status:** `NOT_REQUIRED (R0/R1 hoặc R2 đã ủy quyền trong phạm vi) | PENDING_APPROVAL (cổng R3 / phê duyệt hoặc đổi phạm vi) | APPROVED | ACCEPTED`

---

## 8. Reusable Core vs. Project-Specific Adapter

| Lớp | Thành phần | Tính di động |
| --- | --- | --- |
| **Reusable Core (80–90% Starter Kit)** | `AGENTS.md` (thỏa thuận cốt lõi), `docs/agent/TASK_PROTOCOL.md`, `docs/agent/RISK_AND_APPROVAL.md`, `docs/agent/CONTEXT_AND_MEMORY.md`, `docs/agent/templates/EXECUTION_PLAN.md`, `docs/agent/templates/SESSION_HANDOFF.md` | Độc lập dự án; tái sử dụng sang các repo khác mà không cần sửa. |
| **Project-Specific Adapter (10–20%)** | `docs/agent/REPO_GUIDE.md`, `docs/architecture/overview.md`, `docs/product/requirements.md`, `docs/specs/*`, `docs/decisions/ADR-*`, `docs/development/verification.md`, `docs/assumptions.md` | Tùy chỉnh theo các service, đường dẫn, contracts và lệnh test của từng repo cụ thể. |
