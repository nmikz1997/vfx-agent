# 0.3c • CRUD và lịch sử project

**Trạng thái: kế hoạch.** Tách từng checkbox thành một PR. Đọc hợp đồng chung và task được giao. [PM01–04](03-project.md) sở hữu bảng nền và các tool create_project, attach_asset, get_project, save_project_version, open_project, restore_project_version và job render. Mở rộng các tool này tại chỗ, không tạo API thứ hai. Hoàn thành PM04 trước PJ01. Không cần triển khai timeline nhiều lớp ở đây.

## Hợp đồng chung

- Dùng project_id do hệ thống cấp, không dùng tên làm khóa. Tên hiển thị được trùng. Nếu yêu cầu bằng tên khớp nhiều project, trả danh sách rút gọn để chọn ID trước khi ghi.
- Phân biệt lock_version (số lần thay đổi trạng thái project) với revision (số phiên bản nội dung). Project mới có lock_version=1, head_revision=null. Ghi nội dung đầu tiên dùng expected_revision=0. Mọi thay đổi project thành công tăng lock_version đúng một lần trong cùng transaction. Render và đọc không tăng.
- Thao tác metadata nhận expected_lock_version. Save/restore nội dung so sánh expected_revision với head hiện tại và kiểm tra active trong cùng transaction. Nếu stale, trả CONFLICT kèm giá trị hiện tại, không tự retry. Không giữ transaction trong lúc chờ người dùng hoặc encode.
- Lịch sử chỉ thêm. Revision là số nguyên tăng dần trong từng project. parent_revision chỉ nguồn nội dung, có thể khác revision ngay trước đó. Nhãn hiển thị tùy chọn không dùng để định danh. schema_version, preset revision và project revision là ba khái niệm riêng.
- Xác thực DTO tại biên MCP. Giữ nghiệp vụ trong service, SQL trong repository, renderer chỉ nhận manifest đã resolve. Lỗi có code ổn định: INVALID_ARGUMENT, NOT_FOUND, CONFLICT, ARCHIVED, ASSET_CHANGED, DEPENDENCY_MISSING. Không trả DSN, đường dẫn tuyệt đối hay stack trace.
- Mỗi task có test unit và MCP bằng dữ liệu giả. Thay đổi lưu trữ phải chạy trên SQLite và PostgreSQL, kiểm tra cả DB mới và migration có dữ liệu. Thêm migration tiến, hướng dẫn restore và cập nhật README khi đổi API. Chạy bash scripts/check.sh, ghi phần chưa test vào PR.

## Backlog

- [ ] **PJ01 — Danh mục và sửa metadata** · Sau PM04.

  Dùng lại description, updated_at UTC, lock_version và head_revision từ PM01–02. Không tạo lại cột. Kiểm tra tính nhất quán giữa head và MAX(revision) theo project, giữ null nếu trống. Khi khác nhau, báo lỗi kiểm tra, không tự ghi đè. Index theo trạng thái, updated_at và id. Không sao chép manifest vào bảng projects. Bật foreign key trên từng kết nối SQLite.

  create_project(name, description?) trả metadata và ID. get_project(project_id) trả thêm số asset, head và trạng thái. list_projects(query?, status=active, cursor?, limit=20) lọc theo tên và active/archived/all, sắp xếp updated_at DESC, id DESC. Giới hạn 1–100, cursor dùng cùng bộ lọc, không trả manifest hàng loạt. update_project(project_id, patch, expected_lock_version) chỉ nhận name và description. Trim tên, từ chối tên trống, tối đa 150 ký tự, mô tả tối đa 2000 ký tự. Từ chối patch rỗng và trường hệ thống.

  **Đạt:** tạo hai project trùng tên, phân trang khi trùng timestamp không lặp/mất record trên tập tĩnh. Đổi tên không tạo revision hay đổi dữ liệu render. Hai client dùng cùng lock chỉ một cập nhật thành công. Migration giữ nguyên asset và revision cũ.

- [ ] **PJ02 — Xóa mềm và khôi phục** · Sau PJ01.

  archive_project(project_id, expected_lock_version) đặt archived_at UTC. restore_project(project_id, expected_lock_version) bỏ mốc này. Trả trạng thái hiện tại nếu gọi lại cùng đích với lock hợp lệ, không tăng lock khi không có thay đổi. Không cung cấp hard delete. Project archive được đọc lịch sử, không được sửa metadata, gắn asset, tạo revision, duyệt hay tạo job mới. Job đã nhận giữ snapshot gốc và được hoàn tất. Không xóa file, không hủy liên kết, không tự dọn asset.

  **Đạt:** archive → ẩn mặc định → mở qua ID → restore đúng ID, head và lịch sử. Kiểm tra archive cạnh tranh với save, không ghi mới sau khi archive đã commit. Hai project dùng chung media vẫn đọc được. Phân biệt restore_project với restore_project_version.

- [ ] **PJ03 — Lịch sử, diff và rollback** · Sau PJ02.

  list_project_versions(project_id, before_revision?, limit=20) trả revision, parent, thời gian và tóm tắt, thứ tự giảm dần. open_project(project_id, revision?) mở đúng snapshot, mặc định head. compare_versions(project_id, from_revision, to_revision, cursor?, limit=50) trả added/removed/changed, đường dẫn, before/after rút gọn và cờ truncated. So layer theo ID ổn định, báo reorder riêng. Không gửi blob, toàn bộ tracking hay prompt. Cấm tham chiếu revision thuộc project khác.

  save_project_version nhận thêm base_revision tùy chọn, mặc định head. Khóa ghi vẫn kiểm tra head, kể cả khi base cũ. restore_project_version tạo bản mới sao chép manifest nguồn. Nếu không có asset để render thì vẫn mở được lịch sử và báo rõ asset thiếu.

  **Đạt:** head=4, sửa màu từ bản 2 với expected_revision=4 tạo bản 5 có parent=2. Các bản 1–4 không đổi. Diff 2→5 chỉ có màu. Restore 2 với expected_revision=5 tạo 6. Hai client cùng ghi phải phát hiện conflict. Test thêm/xóa/đổi thứ tự layer và phân trang diff.

- [ ] **PJ04 — Nhân bản từ snapshot** · Sau PJ03.

  duplicate_project(source_project_id, source_revision, name) tạo ID mới, revision 1, parent nội bộ null, ghi provenance bằng cặp source_project_id/source_revision. Sao chép manifest và liên kết asset cần thiết trong một transaction. Không copy bytes, job, output, lịch sử duyệt hoặc cache tạm. Dùng khóa ngoại ghép cho provenance. Bản sao active và chưa duyệt. Từ chối nguồn archive hoặc revision thiếu.

  **Đạt:** nhân bản revision cũ dù head đã thay đổi, sửa bản sao không ảnh hưởng nguồn. Archive nguồn không làm mất media của bản sao. Tiêm lỗi giữa giao dịch không để lại project dở.

- [ ] **PJ05 — Bản nháp, bản duyệt và render theo revision** · Sau PJ04.

  Thêm published_revision nullable tham chiếu đúng (project_id, revision) và lịch sử sự kiện duyệt. publish_project_version(project_id, revision, expected_lock_version) chỉ đánh dấu bản đã duyệt trong DB local theo yêu cầu rõ ràng. Không upload hoặc chia sẻ. Head khác published thì còn bản nháp. Mở bản cũ không tự đổi head hoặc published.

  render_project_version(project_id, revision, profile) dùng pipeline PM04. Profile preview hoặc final. Pin manifest, seed, phiên bản plugin, hash nguồn, điểm sửa tay, preset revision và overrides trước khi enqueue. Không tra latest khi worker chạy. Thiếu dependency hoặc sai hash phải báo lỗi có thể xử lý. Trả job_id và revision. Không tự duyệt khi xuất final.

  **Đạt:** duyệt bản 2, tạo bản 3, render bản 2 sau khi restart vẫn dùng đúng bản 2. Đổi preset mới không đổi kết quả cũ trong cùng môi trường. Kiểm tra job lưu đúng snapshot, published không đổi sau rollback, project khác không thể trỏ tới revision của nguồn.

## Demo để review

Dùng clip giả, tạo A → lưu v1 → đổi màu v2 → duyệt v2 → sửa từ v1 thành v3 → so sánh v1/v3 → nhân bản v2 sang B → archive A → render B/v1 → restore A → render A/v2. Ghi ID giả, head, published, parent, lock và số bản ghi asset trước/sau. Không đính kèm video cá nhân.

**Prompt giao việc:** Implement PJ01 trong plan/03-project-management.md khi PM04 đã merge. Chỉ đọc hợp đồng chung và PJ01. Chạy bash scripts/check.sh và test DB hai backend. Mở PR riêng, nêu migration, rollback và kết quả thực tế. Không tự merge.
