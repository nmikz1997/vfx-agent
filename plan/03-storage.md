# 0.3a • Lưu trữ | ưu tiên cao nhất

Nguồn hiện tại: store.py mở kết nối và CREATE TABLE mỗi lần dùng. SQLite nằm ở data/presets.sqlite3. VFX_DATABASE_URL chọn PostgreSQL. Bảng vfx_effect_versions có khóa (name, revision), config TEXT/JSONB và created_at. Không đổi hợp đồng sáu tool preset, schema 1.0 hoặc khóa hiện có.

- [ ] **DB01 — Đóng băng hành vi bằng test** · Sau F06. Không đổi DB production. Dùng contract E cho lỗi mới, giữ hành vi cũ cho baseline.

  Thêm test_store.py với thư mục tạm và cùng bộ tình huống cho PostgreSQL khi có VFX_TEST_DATABASE_URL. Dùng DB riêng cho test, không đọc URL production, không xóa bảng dùng chung. Nếu thiếu URL thì skip có lý do. Tạo fixture SQL theo DDL cũ, chèn hai revision của cùng preset. Test get bản cụ thể/latest, catalog, ghi mới với expected_revision=0, từ chối stale write và rollback khi lỗi. Dùng hai kết nối tranh ghi cùng revision, xác nhận đúng một thành công, không mất lịch sử. Trong CI thêm job PostgreSQL riêng với service tạm và bắt buộc thực thi test PG, không skip. Không cần tải MediaPipe.

  **Đạt:** SQLite và PostgreSQL đều ghi đọc lại được sau khi đóng kết nối. Số bản sau race tăng đúng một. Ghi bằng chứng CI và cách chạy local trong README. Nếu cần thay đổi logic để sửa lỗi vừa phát hiện, tách PR sửa lỗi trước DB02.

- [ ] **DB02 — Migration nền** · Sau DB01.

  Một migration cho mỗi thay đổi logic, một head, không sửa migration đã merge. Ghi lệnh kiểm tra current/heads, backup, upgrade và rollback cho cả hai backend. Test khóa ngoại SQLite trên mọi connection ngay từ đây. Cập nhật lock của F06. Dùng SQLAlchemy Core + Alembic. Tạo revision nền tương thích DDL cũ, mapping JSONB ở PG, TEXT ở SQLite. Phân biệt ba trường hợp: DB trống → tạo mới, DB cũ đúng cấu trúc → xác minh khóa/cột/kiểu rồi tiếp nhận, cấu trúc khác → dừng kèm lỗi. Không stamp mù. Thêm lệnh kiểm tra version, upgrade và backup vào tài liệu. Không yêu cầu ORM hay viết lại model Pydantic. Bảo toàn cách serialize config và timezone dữ liệu cũ.

  **Đạt:** upgrade hai lần không thay dữ liệu. So sánh khóa, created_at và config sau khi parse trước/sau nâng cấp trên cả hai DB. Fixture hỏng phải dừng trước thay đổi. Test phục hồi bản sao DB vào đường dẫn hoặc schema riêng. Không downgrade bằng DROP bảng preset cũ.

- [ ] **DB03 — Repository và transaction** · Sau DB02.

  Tách kết nối, transaction và truy vấn khỏi handler. Giữ save/get/catalog cho caller hiện tại, loại bỏ CREATE TABLE lặp trong đường đọc. DB local mới khởi tạo một lần, DB có dữ liệu cần upgrade có hướng dẫn rõ. Giữ khóa ghi PG/SQLite hoặc thay bằng cơ chế tương đương qua test race. Phân biệt lỗi not-found, conflict, validation và DB unavailable. Không fallback sang SQLite khi đã đặt URL mà kết nối PG lỗi. Không đưa DSN vào phản hồi/log.

  **Đạt:** DB01 vẫn xanh, smoke từ checkout sạch chạy được. MCP đọc preset revision cũ khi latest đã đổi. Test DSN sai không tạo bản ghi local, lỗi không lộ password. Gỡ phiên bản ứng dụng mới bằng restore đã thử ở DB02.
