# Giao thức Thực thi Tác vụ — v0.2 (Baseline v1 đang hiệu lực)

> Độ phức tạp và thời lượng tác vụ quyết định chi phí lập kế hoạch/handoff; mức rủi ro (`RISK_AND_APPROVAL.md`) quyết định thẩm quyền phê duyệt và độ sâu kiểm chứng. Để điều hướng trong repo dùng `REPO_GUIDE.md`, và để xem quy tắc test/side-effect chuẩn dùng `docs/development/verification.md`.

## Tiếp nhận (Intake)

Xác định mục tiêu quan sát được, acceptance criteria, phạm vi/ngoài phạm vi, ràng buộc và bất kỳ điểm chưa biết nào ảnh hưởng trực tiếp tới tính đúng đắn hoặc an toàn. Với thay đổi nhỏ rõ ràng, làm gọn bước này; không tự dựng hợp đồng tác vụ cồng kềnh.

## Kiểm tra trước (Preflight)

- Kiểm tra nhánh/working tree và bảo toàn các chỉnh sửa có sẵn, untracked files và generated artifacts.
- Khảo sát triển khai, callers, tests liên quan và cấu hình hiện hành theo hướng tăng dần.
- Xác định các bất biến (invariants), public contracts, quyền sở hữu dữ liệu và tài liệu liên quan; ghi nhận mâu thuẫn thay vì âm thầm chọn một bên.
- Phân loại từng lệnh và chỉnh sửa dự kiến về rủi ro và side effects trước khi chạy.

## Các luồng Thực thi (Execution paths)

| Luồng | Khi nào phù hợp | Chi phí lập kế hoạch bắt buộc |
| --- | --- | --- |
| Fast | Nhỏ, rõ ràng, xong trong 1 phiên, bán kính ảnh hưởng hẹp | Ý định ngắn gọn; **không** tạo file plan hay handoff bền vững và không báo cáo dài dòng |
| Standard | Nhiều bước, lỗi không tầm thường hoặc nhiều module nhưng xong trong 1 phiên | Plan ngắn trong chat nêu rõ sửa đổi dự kiến, rủi ro và tests; chỉ tạo handoff nếu bị tạm dừng/block |
| Extended | Đa phiên, thay đổi lớn liên ranh giới/kiến trúc hoặc migration nhạy cảm | Plan bền vững theo tác vụ (`docs/agent/templates/EXECUTION_PLAN.md`), milestones, acceptance criteria và handoff (`SESSION_HANDOFF.md`) khi tạm dừng |

Quy tắc rủi ro áp dụng độc lập với luồng thực thi: công việc `R2` trong phạm vi đã được ủy quyền **không** cần xin phép từng bước (chỉ cần kiểm tra consumer/verification tương xứng), trong khi `R3` và các cổng phê duyệt tường minh (`RISK_AND_APPROVAL.md`) luôn cần ủy quyền cụ thể. Lập lại kế hoạch nếu bằng chứng làm thay đổi giả định hoặc rủi ro.

## Vòng lặp Triển khai (Implementation loop)

- **Bug:** quan sát/tái hiện khi khả thi → tìm nguyên nhân gốc → thêm bằng chứng regression có ý nghĩa → triển khai bản sửa nhỏ gọn nhất quán → kiểm chứng.
- **Feature:** chốt hành vi kỳ vọng và negative cases → xem mẫu thiết kế sẵn có → triển khai theo từng lát cắt → kiểm chứng từng lát cắt.
- Tránh hardcode riêng cho test, vá víu khớp đúng cụm từ hẹp, bịa/placeholder pass metrics, refactor ngoài lề, đổi interface chưa duyệt hoặc sửa phần việc sẵn có của người dùng. Kiểm chứng tính tổng quát bằng paraphrase chưa thấy và negative cases trước khi đóng task.
- Nếu không thể tái hiện, báo cáo mức độ tin cậy và bằng chứng thay thế; không tự bịa việc tái hiện thành công.

## Kiểm chứng (Verification)

Chọn tập test nhỏ nhất có ý nghĩa dựa trên bề mặt bị chạm tới, sau đó mở rộng cho shared contracts, chốt an toàn hoặc regressions. Ưu tiên bằng chứng từ trạng thái code cuối cùng. Trước khi gọi bất kỳ test nào, kiểm tra side effects và tính cô lập. Không mặc định một lệnh là an toàn chỉ vì đánh giá cũ từng xếp nó là offline.

| Vùng bị chạm | Bằng chứng điển hình |
| --- | --- |
| UI | Typecheck và build; tương tác, accessibility/responsiveness nếu liên quan |
| Shared contracts/API | Schema tests; toàn bộ consumers quan trọng; contract/integration checks |
| Backend | Unit và error-path tests có mục tiêu; tích hợp bị ảnh hưởng |
| Chính sách bảo mật/tài chính/thời hạn | Positive/negative authorization và safety cases; hành vi audit |
| RAG/ML | Dataset đánh giá tái lập được, grounding, behavioral regressions và latency |
| Lưu trữ (Storage) | Persistence tests cô lập, kiểm tra migration, khôi phục/nhất quán dữ liệu |

Phân biệt rõ `IMPLEMENTED`, `LOCALLY_VERIFIED`, `INTEGRATION_VERIFIED`, `READY_FOR_REVIEW`, `ACCEPTED` và `DEPLOYED`. Đây là các khẳng định khác nhau; pass test không tự động đồng nghĩa với phê duyệt hay deploy.

## Báo cáo và Bàn giao (Reporting and handoff)

- **Fast:** 1–2 câu súc tích: hành vi đã đổi, kiểm tra đã chạy/kết quả, và blockers nếu có.
- **Standard:** tóm tắt thay đổi, bằng chứng kiểm chứng, rủi ro/điểm chưa rõ còn lại và bước tiếp theo.
- **Extended:** duy trì tài liệu trạng thái theo tác vụ với mục tiêu, phạm vi đã duyệt, nhánh/base, quyết định, việc đã làm, kết quả test thực tế, blockers và hành động kế tiếp.

Không tạo file handoff cho tác vụ nhỏ đã hoàn thành. Để nạp ngữ cảnh tăng dần, dùng ngưỡng kích hoạt Execution Plan / Session Handoff, Giao thức Khôi phục Session 5 bước và mô hình tiến độ 4 trục (không tạo `PROGRESS.md` toàn cục), hãy tuân thủ `docs/agent/CONTEXT_AND_MEMORY.md` và dùng templates tái sử dụng tại `docs/agent/templates/EXECUTION_PLAN.md` và `docs/agent/templates/SESSION_HANDOFF.md`. Khi nối lại tác vụ, luôn đối chiếu snapshot handoff với Git state và code thực tế hiện tại; kết quả test cũ có thể đã lỗi thời.

## Ví dụ (Lịch sử — Mẫu Minh họa Đã Xử lý)

Khi điều tra lỗi contract liên service (như sự cố cũ giữa Gateway/RAG về mảng JSON `/retrieve` so với `{"documents": []}`), đối chiếu response JSON thực tế của endpoint cung cấp với bộ parse ở client, thêm mock-HTTP regression test và kiểm chứng các consumers phía sau trước khi đánh dấu bản sửa là `LOCALLY_VERIFIED` (đã xử lý trong `services/gateway/src/clients.py` và `tests/test_gateway_rag_fallback.py`).
