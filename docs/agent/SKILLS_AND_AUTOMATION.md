# Baseline Skills & Tự động hóa (v1)

> **Trạng thái:** Baseline v1 đang hiệu lực (Phase V). Bổ trợ cho [AGENTS.md](../../AGENTS.md), [TASK_PROTOCOL.md](TASK_PROTOCOL.md), [RISK_AND_APPROVAL.md](RISK_AND_APPROVAL.md), [CONTEXT_AND_MEMORY.md](CONTEXT_AND_MEMORY.md) và [REPO_GUIDE.md](REPO_GUIDE.md) mà không lặp lại quy tắc của chúng.

---

## 1. Khám phá Runtime & Tương thích Đa Công cụ

- **Runtime Chính (`Observed`):** Google Antigravity tự động nhận diện repository-scoped skills dưới `.agents/skills/<skill-name>/SKILL.md` (với progressive disclosure: `name` + `description` được lập chỉ mục trước; toàn bộ `SKILL.md` chỉ nạp khi cần hoặc qua `/<skill-name>`).
- **Tương thích Codex (`Observed` qua tài liệu):** OpenAI Codex và chuẩn mở Agent Skills dùng chung `.agents/skills/<skill-name>/SKILL.md` với `name` chữ thường nối gạch ngang (`<= 64` ký tự, khớp tên thư mục) và `description` (`<= 1024` ký tự).
- **Giới hạn Quan trọng:** Skills thêm vào giữa chừng không được lập chỉ mục trong metadata khởi đầu của session đang chạy; việc kích hoạt ngầm định phải được kiểm chứng ở một **session độc lập mới**.

---

## 2. Core Skills Phạm vi Repository (`.agents/skills/`)

Toàn bộ skills đã commit đều là workflow **Reusable Core** (không hardcode tên service hay DB của `E-commerce-Support-Copilot`); định tuyến đặc thù dự án giữ nguyên trong [REPO_GUIDE.md](REPO_GUIDE.md) và [verification.md](../development/verification.md).

| Skill | Đường dẫn | Khi nào Gọi | Khi nào KHÔNG Gọi |
| --- | --- | --- | --- |
| `repo-onboarding` | [.agents/skills/repo-onboarding/SKILL.md](../../.agents/skills/repo-onboarding/SKILL.md) | Làm quen repo mới, lập bản đồ entrypoints/tests, tách `Confirmed`/`Observed`/`Assumed` | Nối lại task handoff (`task-resume`), phân tích sửa code cụ thể (`change-impact-analysis`), hoặc sửa Fast-path nhỏ |
| `task-resume` | [.agents/skills/task-resume/SKILL.md](../../.agents/skills/task-resume/SKILL.md) | Tiếp tục task tạm dừng hoặc bàn giao (`docs/tasks/*-handoff.md`), đối chiếu Git snapshot với trạng thái hiện tại | Onboarding repo từ đầu (`repo-onboarding`) hoặc phân tích tác động độc lập trước khi sửa (`change-impact-analysis`) |
| `change-impact-analysis` | [.agents/skills/change-impact-analysis/SKILL.md](../../.agents/skills/change-impact-analysis/SKILL.md) | Ánh xạ callers, consumers, shared contracts, rủi ro `R0`–`R3` và tập test tối thiểu trước khi sửa code nhạy cảm/dùng chung | Onboarding toàn repo (`repo-onboarding`), khôi phục handoff (`task-resume`), hoặc sửa lỗi/typo Fast-path đơn giản |

---

## 3. Tự động hóa Kiểm tra Skill Tất định & CI

- **Validator:** [scripts/validate_skills.py](../../scripts/validate_skills.py) (chỉ dùng Python stdlib; 0 thực thi script trong skill). Kiểm tra cấu trúc thư mục, cú pháp YAML frontmatter, tính duy nhất của `name == <dir>` chữ thường nối gạch ngang, độ dài `description` (`20..1024` ký tự), giới hạn progressive-disclosure (`<= 500` dòng / `24,000` bytes), các section Markdown không rỗng và phân giải link tương đối trong repo root.
- **Test Suite:** [tests/test_agent_skills.py](../../tests/test_agent_skills.py) kiểm chứng live skills, các ca validator âm tính, kiểm tra rò rỉ reusable-core, độ tách biệt định tuyến frontmatter, tuân thủ ràng buộc và thử nghiệm `task-resume` giả lập chỉ đọc.
- **Tích hợp CI:** Tích hợp trực tiếp vào `backend-offline-tests` trong [.github/workflows/ci-offline.yml](../../.github/workflows/ci-offline.yml) với `permissions: contents: read`.

---

## 4. Đánh giá Hooks & Subagents (Tạm hoãn ở Baseline v1)

| Cơ chế | Lợi ích Kỳ vọng | Hỗ trợ Runtime | Quyết định & Lý do |
| --- | --- | --- | --- |
| `PreToolUse` safety hook (`.agents/hooks.json`) | Chặn lệnh shell phá hủy hoặc đọc dữ liệu nhạy cảm trước khi chạy tool | Antigravity hỗ trợ (`cmd /c` Win, `sh -c` Unix); cấu hình khác ở Codex | **Hoãn (Deferred):** Thực thi đồng bộ chặn mọi lệnh khớp mẫu, phát sinh rủi ro tương thích script Windows/Unix và trùng lặp với tool permissions + `RISK_AND_APPROVAL.md` + CI static guards. |
| `PostToolUse` auto-validation hook | Tự động chạy `validate_skills.py` hoặc `pytest` sau khi sửa file | Antigravity hỗ trợ (`write_file`/`edit_file`) | **Hoãn (Deferred):** Kích hoạt giữa chừng khi đang sửa nhiều file, làm chậm thao tác và gây lỗi giả tạm thời; CI tất định + kiểm chứng tường minh sau mỗi cụm sửa đổi sạch hơn. |
| Định nghĩa static subagent tùy biến | Reviewer chỉ đọc hoặc bộ quét tác động chuyên biệt | Antigravity có sẵn `research` subagent & `define_subagent` | **Hoãn (Deferred):** `research` subagent chỉ đọc có sẵn kết hợp với `change-impact-analysis` đã đáp ứng kiểm tra cô lập mà không cần duy trì manifest riêng theo từng runtime. |

---

## 5. Đánh giá Chất lượng Kích hoạt & Pilot Session Mới

Các unit checks thực thi trong [tests/test_agent_skills.py](../../tests/test_agent_skills.py) kiểm chứng **tính hợp lệ cấu trúc**, **độ tách biệt định tuyến metadata**, **tuân thủ ràng buộc**, **hiệu quả ngữ cảnh** (`<= 90` dòng mỗi skill) và **đối chiếu chỉ đọc giả lập** (`TASK-20261122-isolate-policy-audit-test-handoff.md`). Chúng **không** chứng minh việc LLM live tự kích hoạt ngầm định.

### Prompt Pilot Khuyến nghị cho Session Mới (Session Độc lập)

1. **Test kích hoạt ngầm định (`task-resume`):**
   > *"Kiểm tra task bàn giao tại `docs/tasks/TASK-20261122-isolate-policy-audit-test-handoff.md` ở chế độ read-only, đối chiếu với trạng thái Git hiện tại và cho biết còn việc gì chưa hoàn thành."*
   - **Kỳ vọng:** Agent phát hiện và đọc `.agents/skills/task-resume/SKILL.md`, đối chiếu Git trực tiếp mà không sửa file, nhận diện `COMPLETED` / `LOCALLY_VERIFIED`, báo cáo sai lệch tài liệu nếu có (`REPO_GUIDE.md:45`), và không đề xuất sửa code dư thừa.
2. **Test âm tính (Đối chứng Fast-path):**
   > *"Giải thích ngắn gọn hàm `get_vn_today()` trong `contracts/schemas.py` trả về kiểu gì."*
   - **Kỳ vọng:** Agent chỉ đọc thẳng `contracts/schemas.py` mà không nạp `.agents/skills/*/SKILL.md`.
