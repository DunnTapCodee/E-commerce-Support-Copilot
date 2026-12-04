# Chính sách Rủi ro & Phê duyệt — v0.2 (Baseline v1 đang hiệu lực)

> Chính sách chuẩn cho rủi ro và thẩm quyền. File `AGENTS.md` ở gốc chỉ là bản tóm tắt. Markdown không phải ranh giới bảo mật: luôn thực thi giới hạn quan trọng bằng quyền hạn tối thiểu (least-privilege), cô lập và CI khi khả dụng.

## Tự chủ (Autonomy) so với Thẩm quyền (Authority)

- **Tự chủ:** Agent tự chọn các bước điều tra, thiết kế, triển khai và kiểm chứng trong phạm vi tác vụ được ủy quyền.
- **Thẩm quyền:** Agent được phép thực hiện một hành động cụ thể hoặc tạo ra một side effect cụ thể hay không.

Phân loại các **hành động** có ý nghĩa (không chỉ cả tác vụ) theo mức rủi ro cao nhất áp dụng. Mức rủi ro quyết định **thẩm quyền phê duyệt và độ chặt kiểm chứng**, còn độ phức tạp/thời lượng (`docs/agent/TASK_PROTOCOL.md`) quyết định có cần file Execution Plan bền vững hay không. Một thay đổi 1 dòng trong quy tắc phân quyền vẫn có thể là rủi ro cao.

| Mức | Ví dụ | Phản ứng mặc định |
| --- | --- | --- |
| R0 — kiểm tra (inspection) | Đọc code/tài liệu không chứa secret, xem `git status`, tìm symbols | Thực hiện trong quyền hiện có; tránh để lộ nội dung secret |
| R1 — phạm vi hẹp/hoàn tác được | Sửa lỗi cục bộ, thêm test, sửa tài liệu, sửa UI cô lập | Thực hiện trong phạm vi task; chỉ dùng kiểm chứng đã đánh giá side-effect |
| R2 — liên ranh giới (cross-boundary) | Shared contracts, hành vi đa service, thay đổi persistence, dependencies lớn | Thực hiện trong **phạm vi được ủy quyền** mà không cần xin phép từng bước: ánh xạ consumers, tính tương thích, kiểm chứng và phương án lùi tương xứng; chỉ dừng xin phép nếu phạm vi/hành vi thống nhất thay đổi hoặc chạm cổng phê duyệt |
| R3 — nhạy cảm/tác động lớn | Xóa hoặc làm hỏng dữ liệu, truy cập/deploy production, sửa chính sách tài chính/bảo mật, thao tác credential, gọi API ngoài trả phí/chưa duyệt | Dừng lại trước hành động và xin ủy quyền cụ thể, tường minh |

## Cổng Phê duyệt (Approval gates)

Bắt buộc xin phê duyệt cụ thể theo tác vụ trước khi:

- Xóa, ghi đè hoặc migrate mang tính phá hủy đối với dữ liệu quan trọng/shared/production; reset hoặc dọn working tree, viết lại lịch sử Git, hoặc xóa công việc của người khác.
- Push, merge, force-push, khởi động lại/deploy môi trường live, hoặc sửa cấu hình production.
- Thay đổi trọng yếu chính sách bảo mật/phân quyền/tài chính; tạo breaking API hoặc breaking schema change; thực hiện refactor diện rộng ngoài yêu cầu.
- Gọi dịch vụ ngoài trả phí hoặc nhạy cảm, gửi tin nhắn/giao dịch tới bên thứ ba, hoặc truyền dữ liệu nhạy cảm vượt quá quyền truy cập đã cấp.
- Thu hồi, xoay vòng hoặc phân phối credentials, hay thay đổi hạ tầng và quyền truy cập.

Phê duyệt cho việc **điều tra** không đồng nghĩa với quyền thực thi sửa lỗi, migration, deployment hoặc dọn dẹp. Quyền hạn tool thực tế có thể chặt hơn tài liệu này.

## Cổng Kiểm tra Side-Effect Trước khi Chạy Lệnh

Trước khi chạy một test, script, build hoặc service, kiểm tra xem lệnh đó có thể:

1. Ghi vào các file đang track, cơ sở dữ liệu SQLite, dữ liệu JSON chính sách, model/index artifacts, datasets, build outputs hoặc trạng thái khác không.
2. Kết nối tới LLM APIs, các service local đang chạy trên dữ liệu thật, remote endpoints hoặc production; tiêu tốn credit hay gửi nội dung ra ngoài không.
3. Đọc/lộ secrets, đổi biến môi trường, bind cổng service hoặc kích hoạt thao tác phá hủy không.

Xem `docs/agent/REPO_GUIDE.md` để biết **phân loại ứng viên**, sau đó kiểm tra câu lệnh hiện tại, imports/fixtures/config và môi trường đích. Đánh giá tĩnh không thay thế đảm bảo runtime. Ưu tiên worktree dùng một lần, snapshot, DB tạm, mocks hoặc cô lập tường minh. Hành vi chưa rõ không tự động được phép.

## Leo thang khi Rủi ro Tăng

Dừng lại trước bước mới phát sinh rủi ro; bảo toàn trạng thái hiện tại; giải thích bằng chứng, điểm chưa chắc chắn, phạm vi ảnh hưởng, phương án thay thế an toàn, kiểm chứng và cách khôi phục; chỉ hỏi đúng phần phê duyệt cần thiết để vượt qua ranh giới. Việc điều tra an toàn độc lập vẫn có thể tiếp tục.

## Mẫu Xin Phê duyệt Ngắn

`Hành động đề xuất | Lý do cần thiết | File/dữ liệu/môi trường bị ảnh hưởng chính xác | Tác động/cách rollback | Kiểm chứng dự kiến | Phê duyệt cần xin`

## Phản ứng Bảo mật

Nếu có bằng chứng credentials bị nhúng trong source hoặc lộ trong lịch sử Git, chỉ báo cáo **vị trí và nguy cơ lộ**, tuyệt đối không nêu giá trị secret. Ưu tiên để chủ sở hữu thu hồi/xoay vòng và rà soát mức độ lộ; việc xóa key khỏi commit mới nhất không xóa được dấu vết ở lịch sử cũ. Nhận diện việc tắt xác thực TLS như một lỗi riêng và không mở rộng việc dùng nó. Xem đầu mối cụ thể của repo trong `REPO_GUIDE.md`.

## Thực thi (Enforcement)

Áp dụng giới hạn quyền thật, bảo vệ nhánh (branch protections), quét secret, sandboxed tests, CI và cổng duyệt phát hành ở nơi khả dụng. Không coi một prompt thành công là bằng chứng của cơ chế cưỡng chế bảo mật.
