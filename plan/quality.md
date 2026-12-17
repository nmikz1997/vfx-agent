# Clean code và review

## Chạy kiểm tra

Từ thư mục gốc đã chạy bash setup.sh, dùng Python 3.11 hoặc 3.12.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
bash scripts/check.sh lint
bash scripts/check.sh test
# Hoặc chạy cả hai
bash scripts/check.sh
```

Ruff chạy trực tiếp trên working tree. Guard đọc danh sách file Git đã theo dõi và nội dung trên đĩa. Thêm đúng file mới vào index trước khi kiểm tra. Xem git diff --cached trước khi commit. Sửa định dạng bằng .venv/bin/ruff format <file>. Không hạ ngưỡng, vô hiệu hóa test hoặc thêm noqa để làm xanh PR.

F05 mô tả các check dự kiến. Chỉ coi một check là bắt buộc khi đã có trong workflow và chạy được.

## Máy kiểm tra

- pyproject.toml là nguồn cấu hình duy nhất cho Ruff. Format 88 cột là mục tiêu của formatter, không phải giới hạn độ dài mọi dòng. Kiểm tra import, biến không dùng, debugger, print trong code ứng dụng, một số cách dùng eval/exec và shell nguy hiểm. Giới hạn McCabe 13, 15 nhánh, 50 câu lệnh mỗi hàm.
- scripts/guard.py chặn các import trực tiếp đã liệt kê, thư mục runtime, file .env và một số định dạng media/model. Không quét nội dung secret, không bảo đảm phát hiện import động. Không lưu token kể cả trong fixture hoặc log.
- CI chạy lint và unit + MCP smoke trên video giả. Không dùng tài khoản Codex, video cá nhân, GPU hay DB người dùng. Từ DB01, integration dùng PostgreSQL tạm bắt buộc. Từ DB03, MCP smoke chỉ chạy trên PostgreSQL test và phải thất bại rõ ràng nếu thiếu cấu hình. SQLite chỉ phục vụ fixture import. Test mới đặt tên test_*.py để discovery tìm được. Nếu thêm module runtime, cập nhật fixture sao chép module của test_smoke.py.
- Để buộc chặn merge, chủ repo cấu hình ruleset cho main yêu cầu PR và các check lint, test (3.11), test (3.12) sau khi chúng xuất hiện trong Actions. Workflow không tự bật branch protection.

## Người review kiểm tra

1. Một PR giải quyết một task. Không đổi schema, giao diện hoặc thư viện ngoài phạm vi. API public mới có type hint, tài liệu đơn vị và test. Tách hàm theo trách nhiệm thay vì chia nhỏ chỉ để qua ngưỡng.
2. server.py chỉ chuyển yêu cầu MCP thành lệnh nghiệp vụ. schema.py xác thực dữ liệu. store.py chịu trách nhiệm transaction. Renderer nhận dữ liệu đã resolve, không đọc DB, file hay mạng trong vòng lặp frame. Ví dụ đúng: resolve một lần trước khi gọi compose. Sai: get_preset trong draw.
3. Đặt tên theo đơn vị như start_us, frame_index, width_px. Tách rõ tọa độ 0–1 và pixel. Không suy thời gian bằng FPS cố định của video nguồn. Truyền seed tường minh. Không dùng biến toàn cục có thể sửa để giữ trạng thái project.
4. Validate ở biên, truyền argv cho subprocess, bind tham số SQL. Chặn đường dẫn thoát root/symlink. Không nuốt lỗi, không ghi stdout ngoài giao thức MCP. Đóng pipe, dọn file tạm khi thất bại. Không sửa media gốc.
5. Lỗi phải có test tái hiện. Với thay đổi hình, ghi frame mẫu, sai số và lý do chấp nhận. Với DB, kèm test nâng cấp từ bản cũ và phương án phục hồi. Với dependency nặng, ghi lý do, giấy phép, chi phí và đường chạy khi thiếu.
