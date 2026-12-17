# VFX Agent • Kế hoạch triển khai

Mục tiêu cho máy cá nhân WSL2: từ một yêu cầu tiếng Việt, Codex chọn nguồn, dựng thử, xem lại rồi xuất bản đã duyệt. Máy xử lý media cục bộ. Không cần web server hay API key riêng cho engine.

**Bắt đầu với DB01.** Mỗi hàng trỏ tới một file độc lập. Dùng mã task để giao từng PR. Chỉ đọc mục cần làm và code liên quan. Khi merge, đánh dấu checkbox của task đã có test và ghi số PR bên cạnh.

| Mốc | Việc | Phụ thuộc | Điều kiện chuyển mốc |
|---|---|---|---|
| [0.3a](03-storage.md) | DB01–03 | v0.2 | Nâng DB cũ không mất preset, test cả hai backend |
| [0.3b](03-project.md) | PM01–04 | DB03 | Mở lại project sau khi tắt Codex, không track lại vô ích |
| [0.3c](03-project-management.md) | PJ01–05 | PM04 | CRUD, lịch sử, diff, nhân bản, duyệt và render đúng revision |
| [0.4](04-timeline.md) | TL01–04 | PJ05 | Đổi audio không tính lại hình, preview đoạn khớp final |
| [0.5](05-agent.md) | AI01–04 | TL03 | Dựng, kiểm tra, sửa có giới hạn, plugin được cách ly |
| [0.6](06-gpu.md) | GPU01–03 | TL04 | Đo trên RTX 2070, luôn còn đường CPU |
| [0.7](07-vision.md) | CV01–03 | PM04, TL02 | Hiệu ứng bị che đúng lớp, không bắt buộc tải model |
| [0.8](08-graph.md) | NG01–03 | TL02 | Dựng lại preset 1.0 qua graph không đổi hình |
| [0.9](09-3d.md) | FX01–02 | NG03, AI03 | Nhập lớp 3D đã render từ tiến trình riêng |
| [1.0](10-release.md) | REL01–03 | Các mốc đã chọn | Cài sạch, khôi phục dự án, chạy các kịch bản chuẩn |

**Hiện trạng ở 90ea369:** 12 tool MCP stdio, 2 hiệu ứng trực tiếp, schema preset 1.0 với 5 loại layer. SQLite mặc định, PostgreSQL JSONB tùy chọn. Chưa có migration có lịch sử, project nhiều phiên hay timeline thực. Mốc trên là kế hoạch, không phải tag đã phát hành. Hoãn GPU, 3D hoặc model bổ sung nếu thử nghiệm không có lợi cho laptop.

## Giao việc

> Implement DB01 trong plan/03-storage.md. Chỉ làm DB01, giữ API cũ. Đọc code liên quan, thêm test, chạy bash scripts/check.sh. Mở PR riêng và ghi kết quả thực tế, chỗ chưa test, cách rollback. Không tự merge.

## Gửi review

> Review PR #… theo DB01 trong plan/03-storage.md. Kiểm tra diff, regression, dữ liệu cũ và kết quả CI. Nêu lỗi kèm file:dòng, cách tái hiện và test còn thiếu. Không sửa code.

[Quy tắc và lệnh CI](quality.md) • [Mẫu PR](../.github/pull_request_template.md). PR rủi ro cao cần thêm bằng chứng riêng cho DB, GPU hoặc sandbox. CI mặc định chưa kiểm tra các môi trường đó.
