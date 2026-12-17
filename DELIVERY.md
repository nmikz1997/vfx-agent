# Bàn giao bản thử VFX Agent

PR #1 tích hợp các nhóm việc của [roadmap](plan/README.md) để cài và review cá nhân. Chưa phát hành phiên bản 1.0. Không tự đánh dấu checkbox trước khi nghiệm thu. [Cài nhanh](README.md) • [Vận hành và phục hồi](OPERATIONS.md)

## Phạm vi theo task

| ID | Chức năng kiểm tra được | Giới hạn nghiệm thu |
|---|---|---|
| F01 | Preset trong src/vfx_agent/domain, shim schema.py, guard import, smoke từ thư mục khác | Chưa đối chiếu snapshot schema gốc cả 12 tool |
| F02 | Contract Pydantic, sinh JSON Schema và kiểm tra fingerprint | Chưa bao phủ toàn bộ manifest và kết quả cũ |
| F03 | Settings, lỗi cấu trúc cho conflict, archive và giới hạn | Các API cũ còn trả lỗi dạng text |
| F04 | Giới hạn nguồn, dung lượng, timeout, log worker theo UUID | Chưa thống nhất telemetry mọi tool |
| F05 | Ruff, guard, dependency roadmap, mypy, branch coverage, workflow audit riêng | Type check và ngưỡng coverage áp dụng cho module chọn lọc. Audit chạy riêng |
| F06 | Lock core, dev, hands, GPU bằng uv, kiểm tra pip và checksum tay | Gói hệ thống và Docker base còn phụ thuộc nền tảng |
| DB01 | Compose PostgreSQL 16, CI DB tạm, cạnh tranh ghi preset | PostgreSQL ngoài do người dùng quản trị |
| DB02 | Alembic 0001–0004, nhập SQLite chỉ đọc, dry run, kiểm tra xung đột | Cần sao lưu trước khi nâng cấp DB thật |
| DB03 | Runtime PostgreSQL, doctor, hướng dẫn phục hồi | Chưa thử quyền tối thiểu trên mọi cấu hình DB ngoài |
| PM01 | Project và liên kết video bằng hash | File media vẫn trên đĩa |
| PM02 | Snapshot giữ preset, graph, seed, track và cấu hình | Phụ thuộc nguồn, weights, plugin còn đúng hash |
| PM03 | Cache tracking gắn nguồn, phiên bản, model và tham số | Chưa có cache riêng cho mọi loại mask |
| PM04 | Queue, heartbeat, cancel, thu hồi lease, render_outputs, dọn cache có dry run | Một worker khuyến nghị. Chưa diễn tập mọi thời điểm crash giữa file và DB |
| PJ01 | Tạo, tìm, phân trang, sửa metadata, khóa lạc quan | Dùng ID khi trùng tên |
| PJ02 | Archive và restore | Không xóa vật lý media |
| PJ03 | Lịch sử, diff, rollback bằng revision mới | Chưa có giao diện so sánh trực quan ngoài MCP |
| PJ04 | Nhân bản snapshot sang ID mới | Dùng chung nguồn |
| PJ05 | Duyệt nội bộ, render bản chỉ định, mở lại sau restart | Không phát hành ra dịch vụ ngoài |
| TL01 | Timeline microsecond, khoảng nửa mở, z rồi ID | Một nguồn video mỗi revision, giờ nội bộ renderer vẫn dùng giây |
| TL02 | Cắt trước compositor, thời gian tuyệt đối, test 30000/1001 | Chuẩn hóa FPS bằng FFmpeg. Chưa xác minh hết VFR, xoay và warm-up mask |
| TL03 | File âm, cue, gain, fade, 48 kHz, limiter, test xung 1,5 giây | Chưa có mixer tương tác |
| TL04 | Cache độc lập hình, tiếng, mux theo khoảng yêu cầu | Không ghép lại các khối con của khoảng giao nhau |
| AI01 | Sheet có timestamp, overlay, chỉnh track không ghi đè | Cần kiểm tra lệch vị trí trên clip thực |
| AI02 | Skill và review_preview, cấp quyền ảnh, ngân sách theo revision | Quy tắc tổng số vòng sửa qua nhiều revision vẫn do Codex thực hiện |
| AI03 | Docker cô lập template tin cậy, giới hạn mạng, CPU, RAM và timeout | Chưa kiểm thử tấn công thoát sandbox. Không hỗ trợ mã lạ |
| AI04 | Stage, xem trước, duyệt hash ngoài MCP, kiểm checksum mỗi lần nạp | Registry nhận chuỗi pixel đã duyệt |
| GPU01 | Probe phần cứng, benchmark 3 lượt 1080p | Chưa đo peak VRAM trên NVIDIA |
| GPU02 | NVENC tùy chọn và fallback tự động, test lỗi giả lập | Chưa đo chất lượng và tốc độ trên RTX 2070 |
| GPU03 | Shader ModernGL blend qua EGL, so sai số với CPU | Đã thử llvmpipe. Chưa đạt bằng chứng nhanh hơn 15% trên GPU thật |
| CV01 | Theo dõi nhiều mục tiêu độc lập, đánh dấu mất dấu, registry model, theo dõi nền | Chưa có re-identification và kiểm định hai tay giao nhau |
| CV02 | GrabCut, MediaPipe Selfie Segmentation, polygon, kiểm IoU tổng hợp | Chưa benchmark SAM 2 Tiny, tóc và tay bị che trong cảnh thực |
| CV03 | Adapter ONNX nghịch độ sâu tương đối, lọc thời gian và reset khi đổi cảnh | Chưa xác minh với weights Depth Anything V2 Small trên máy đích |
| NG01 | DAG versioned, giới hạn 64 node và 128 cạnh | Hiện dùng component và blend, chưa có port tín hiệu tùy ý |
| NG02 | Compile topo, so pixel fireball với preset | Chưa có cache trung gian từng node |
| NG03 | Validate, explain, render, save và get graph version qua MCP | Không có UI kéo thả |
| FX01 | Blender headless, crystal 30 frame có alpha, layer plugin | Camera và mẫu cố định |
| FX02 | Hạt trọng lực NumPy theo seed, tua trực tiếp, test kết quả lặp | Chưa so sánh Taichi |
| REL01 | CI Linux 3.11/3.12, core, hands, DB sạch và nâng cấp | Chưa chạy trực tiếp trên WSL2 và Codex CLI của người dùng |
| REL02 | Fixture tổng hợp cho cam, vòng phép, đổi màu, phối âm, restart MCP | Điểm tay tổng hợp. Chưa kiểm tra người thật |
| REL03 | Backup DB và media, verify trên DB và thư mục tạm, render lại | Chưa diễn tập mất điện giữa migration hoặc hoàn tất rà soát license phân phối |

## Đọc kết quả

Máy Linux chạy thử với FFmpeg và CPU, median ba lần trên fixture 10 giây 1080p30. Ghép preset fireball khoảng 27,4 fps, chuyển mã libx264 khoảng 100,8 fps. Đo riêng từng khâu. Tốc độ trên laptop có thể khác. Kiểm tra lịch sử chạy CI tại tab Checks của PR. Các mục cần footage thật, model tùy chọn và phần cứng chỉ có thể nghiệm thu trong môi trường phù hợp.
