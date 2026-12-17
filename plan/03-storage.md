# 0.3a • Chuyển sang PostgreSQL duy nhất

**Quyết định:** sau DB03, PostgreSQL là backend duy nhất cho preset, project, lịch sử và job. Video, asset lớn và cache vẫn trên filesystem. SQLite chỉ được đọc bởi công cụ import ngoại tuyến và fixture migration. Không ghi kép, không fallback. Không cần đổi 12 tool MCP, schema preset 1.0 hay định danh (name, revision).

Hiện trạng trước chuyển đổi: store.py chọn data/presets.sqlite3 khi thiếu VFX_DATABASE_URL và tạo bảng lúc chạy. Bảng vfx_effect_versions có khóa (name, revision), config TEXT hoặc JSONB, created_at. Người đã dùng PostgreSQL chỉ cần nâng schema. Người cài mới không cần bước import.

- [ ] **DB01 — PostgreSQL local, CI và test hành vi** · Sau F06.

  Hỗ trợ PostgreSQL sẵn có hoặc Docker Compose tùy chọn cho WSL2. Chốt cùng major version trong local và CI. Compose dùng named volume, cổng chỉ bind loopback, healthcheck pg_isready, mật khẩu do người dùng cấp ngoài Git. Ghi rõ cách khởi động, dừng giữ volume và kết nối từ Codex MCP. Không tự thay đổi instance đang dùng.

  Thêm test_store.py và service PostgreSQL tạm trong GitHub Actions. VFX_TEST_DATABASE_URL chỉ trỏ DB test cô lập. scripts/check.sh vẫn bỏ URL runtime kế thừa. Truyền URL test đã kiểm tra thành VFX_DATABASE_URL riêng cho tiến trình con MCP stdio, không dựa vào tự động kế thừa env. Mỗi lượt dùng DB/schema riêng, không xóa dữ liệu ngoài fixture. CI phải lỗi nếu thiếu service hoặc skip integration. Lint và unit thuần không cần DB. Giữ smoke cũ trong giai đoạn chuyển tiếp đến DB03.

  **Đạt:** test get revision/latest, catalog, expected_revision=0, stale write, rollback và mở lại kết nối. Hai transaction độc lập cùng ghi một revision, chỉ một thành công kể cả lần tạo đầu. Không tải MediaPipe. Ghi lệnh local và kiểm tra CI thật.

- [ ] **DB02 — Alembic và import một lần** · Sau DB01.

  Dùng SQLAlchemy Core + Alembic, cập nhật lock. Một head, không sửa migration đã merge. Giữ config JSONB, khóa ghép và lịch sử. DB trống → tạo bảng. PostgreSQL cũ → kiểm tra khóa, kiểu, cột và dữ liệu trước khi tiếp nhận. Sai cấu trúc → dừng, không stamp mù. Không cast timestamp thiếu timezone theo múi giờ máy. Ghi rõ giả định UTC của SQLite và giữ nguyên thời điểm PG cũ. Dùng role migration riêng, runtime chỉ cần quyền thao tác dữ liệu.

  CLI import riêng, mặc định dry-run, chỉ ghi khi có --apply. Mở bản sao SQLite ở mode=ro, không tạo file nếu thiếu. Kiểm tra cấu trúc, đọc đủ mọi revision, validate preset 1.0, giữ JSON gốc đã parse, tên, revision và created_at. Khóa trùng có nội dung và thời điểm tương đương thì bỏ qua. Khác nhau hoặc có dữ liệu lỗi thì báo khóa vi phạm và hủy toàn bộ, không tự đánh số lại. Một transaction cho cả lần import. Báo số đọc, thêm, bỏ qua, lỗi. Sau ghi, đối chiếu từng khóa nguồn với đích bằng JSON chuẩn hóa và timestamp. Giữ nguyên mọi hàng PG không liên quan.

  **Đạt:** nâng schema hai lần không đổi dữ liệu. Test fixture trống, Unicode, nhiều revision, chạy import hai lần, xung đột giữa chừng, config hỏng, thiếu file và restore vào DB tạm. Dry-run không ghi. Hash bản sao nguồn không đổi. Không DROP bảng cũ để rollback.

- [ ] **DB03 — Cắt chuyển runtime** · Sau DB02.

  Bỏ nhánh SQLite, DDL trong store.database và các khóa dành cho SQLite khỏi runtime. Giữ save/get/catalog, dùng transaction và khóa PostgreSQL đã kiểm chứng ở DB01. Bootstrap yêu cầu VFX_DATABASE_URL hợp lệ, kiểm tra kết nối và version schema trước khi nhận request. Thiếu URL, DB lỗi hoặc schema cũ phải dừng với hướng dẫn an toàn qua stderr, không lộ DSN. Không tự migrate khi mở kết nối. Chuyển toàn bộ smoke lưu trữ sang PG, chỉ giữ fixture SQLite cho importer. Cập nhật setup, README, CI và tài liệu cấu hình MCP trong cùng PR.

  **Đạt:** checkout sạch → khởi tạo PG → upgrade → chạy 12 tool. Tài khoản runtime không có quyền CREATE vẫn chạy. Thử thiếu URL, sai mật khẩu, DB offline và schema cũ đều không tạo file SQLite. Test cấm import sqlite3 trong đường runtime, trừ CLI chuyển đổi độc lập. Kiểm tra đọc lại revision cũ và ghi tiếp revision kế sau import.

## Runbook cần bàn giao ở DB03

1. Dừng writer và MCP. Ghi revision ứng dụng, backup SQLite bằng API backup nhất quán nếu có, pg_dump đích và thử pg_restore sang DB tạm. Giữ bản gốc.
2. Kiểm tra Alembic current/heads, upgrade head. Nếu từng dùng SQLite, chạy dry-run rồi --apply trên bản sao. Đối chiếu số lượng, checksum và mở thử preset cũ.
3. Cấp URL PostgreSQL cho tiến trình MCP, khởi động lại, smoke và render thử trước khi mở ghi. Không đưa credential vào repo hoặc log.
4. Nếu lỗi trước khi mở ghi, quay về phiên bản ứng dụng và cấu hình cũ với bản sao đã kiểm tra. Nếu đã có ghi mới, dừng ghi và backup phần mới để đối soát trước khi phục hồi. Không ghi đè DB đang dùng hay tự động quay lại SQLite.
