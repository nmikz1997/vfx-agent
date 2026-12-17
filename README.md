# VFX Agent • Codex MCP

Server Python stdio chạy trên máy cá nhân. Codex đọc yêu cầu, chọn mục tiêu và gọi tool. OpenCV vẽ hiệu ứng, FFmpeg xuất MP4. Không có web server hay lời gọi OpenAI API trong repo. Codex dùng tài khoản của bạn và có hạn mức riêng. Khi gọi extract_frames, ảnh mẫu được trả về cho client và có thể gửi tới model.

## Cài trên Ubuntu / WSL2

Dùng Ubuntu 24.04, Python 3.11 hoặc 3.12, Docker Compose v2 và Codex CLI trong cùng môi trường. Với WSL2 bật Docker Desktop WSL Integration và clone trong thư mục Linux. Xem [phạm vi bản thử](DELIVERY.md).

```bash
git clone --branch feature/local-video-studio https://github.com/nmikz1997/vfx-agent.git
cd vfx-agent
sudo apt update
sudo apt install -y python3-venv ffmpeg curl libgl1 libglib2.0-0 libportaudio2
bash scripts/quickstart.sh
codex login
codex mcp list
codex
```

Chọn Sign in with ChatGPT nếu workspace cho phép. Dùng `bash scripts/quickstart.sh --core` để cài nhẹ khi chỉ dùng mặt, vùng vật thể và keyframe thủ công. Có thể chạy lại với `--hands` để tải MediaPipe và model Google đã kiểm SHA-256. Không cần CUDA. Nếu đã có cấu hình vfx ở đường dẫn cũ, dùng codex mcp remove vfx rồi thêm lại. Khởi động lại phiên Codex sau khi sửa plugin.

Quickstart chạy migration, test trong database tạm, tạo demo 4 giây trong output/, kiểm tra encoder và đăng ký vfx nếu tìm thấy Codex CLI và chưa có server cùng tên. Dùng `bash install.sh --hands` nếu chỉ muốn cài runtime. Xem [cách dùng worker, mask, GPU, Blender và khôi phục](OPERATIONS.md) trước khi nâng cấp.

## Dùng thử

Chép video vào input/ rồi nhắn Codex:

> Dùng MCP vfx kiểm tra clip.mp4. Từ giây 1 đến 5, bám lòng bàn tay đang giơ lên và thêm magic_circle màu tím, size 0.4. Render preview, kiểm tra ba frame rồi xuất bản final nếu đúng vị trí.

> Từ giây 2 đến 4, đặt orange phía trên mặt, offset_y -0.18. Nếu bị mất dấu hãy dùng keyframe.

> Bám chiếc cốc từ giây 1. Xem frame đầu để chọn box quanh cốc rồi tạo vòng phép xanh. Chỉ xuất preview.

## Giao diện

- list_videos, inspect_video và extract_frames (tối đa 8 mốc giây) dùng tên file, không nhận đường dẫn ngoài input/ và output/.
- track_target(name, target, start, side, box) lưu tọa độ vào output/ và trả track_id. palm/index dùng MediaPipe 15 Hz. Any chọn tay có kích thước lòng bàn tay lớn nhất ban đầu rồi giữ nhãn bên tay. Nếu ảnh selfie bị lật, thử đổi Left và Right. face/forehead dùng Haar 5 Hz trên gương mặt chính diện lớn nhất, trán là điểm ước lượng. object dùng CSRT 15 Hz theo box [trái, trên, rộng, cao] tại start. Chọn box bằng ảnh mẫu, chưa nhận dạng tên vật thể tự động. Mất dấu thì chọn lại start và box. Xóa file JSON để bỏ cache.
- list_effects và render_video. Chọn track_id hoặc points thủ công, ví dụ:
```json
{"name":"clip.mp4","effect":"magic_circle","start":1,"end":3,"points":[[1,0.3,0.5],[2,0.5,0.4],[3,0.7,0.5]],"color":"purple","size":0.35,"preview":true}
```
- Mọi tọa độ là tỉ lệ 0–1 trên ảnh đã xoay đúng chiều, gốc trên trái. Points là [giây,x,y], nội suy tuyến tính, giữ điểm biên. offset_x/y cộng vào từng điểm. size là đường kính chia cạnh ngắn. Màu vòng phép amber, blue hoặc purple. sound thêm âm ngắn vào tiếng gốc. Mỗi lần render dùng video nguồn để tránh chồng hiệu ứng.
- Preview 15 fps cạnh ngắn tối đa 480 px. Final preview=false 30 fps kích thước gốc làm tròn chẵn. CPU libx264 mặc định. Chỉ thử encoder=h264_nvenc nếu FFmpeg và driver hỗ trợ, nếu lỗi chọn lại libx264. NVENC chỉ tăng tốc mã hóa. File mới luôn nằm trong output/. Clip dài có thể cần tăng tool_timeout_sec trong mục mcp_servers.vfx của cấu hình Codex.
- Thêm hiệu ứng bằng hàm Python trong effects.py và đăng ký EFFECTS. Tham số gồm frame BGR, tâm pixel, bán kính pixel, thời gian đã qua và còn lại theo giây, màu. Chỉ chạy mã do bạn tin cậy. Hai mẫu đi kèm là phiên bản gọn có thể tái sử dụng, không khớp từng frame với bản dựng thủ công.

## Kiểm thử

test_smoke.py tạo video giả trong thư mục tạm, kết nối MCP stdio thực, kiểm tra giới hạn file, trích ảnh, render cả hai plugin và xác nhận audio, thời lượng. Không cần GPU, key hoặc clip riêng.

## Preset 1.0 — ghép lớp và lưu phiên bản

Nếu đã cài bản đầu, chạy lại `bash install.sh` và mở phiên Codex mới. Lần đầu, nhắn Codex từ thư mục repo:

> Đọc fireball.json, gọi validate_preset rồi save_preset với expected_revision=0 nếu chưa tồn tại. Dùng render_preset trên clip.mp4 từ giây 1, preview trước.

Preset mẫu nằm trên đĩa, không tự ghi vào DB. Tên là slug chữ thường. Mỗi lần lưu tạo một revision mới, không sửa lịch sử. Dùng list_presets để lấy revision hiện tại, get_preset để đọc bản cụ thể. Để phục hồi, đọc bản cũ rồi gọi save_preset với config đó và expected_revision bằng số mới nhất. Nếu xung đột, đọc lại trước khi quyết định. schema_version là định dạng dữ liệu, khác revision. preset_schema trả về JSON Schema, validate_preset kiểm tra thêm các ràng buộc giữa trường.

Ví dụ đối số render_preset sau khi lưu mẫu và cài --hands:

```json
{
  "name":"clip.mp4",
  "preset":"fireball",
  "revision":1,
  "start":1,
  "preview":true,
  "overrides":{
    "anchor.type":"hand",
    "anchor.side":"right",
    "anchor.offset_y":-0.18,
    "components.core.color":"#0088FF",
    "components.halo.color":"#1166FF",
    "components.core.intensity":1.2,
    "components.bolt.opacity":0.45
  }
}
```

- Overrides chỉ tồn tại cho lần gọi. Muốn lưu, chạy validate_preset với config và overrides rồi lưu kết quả. Chỉ dùng đường dẫn components.ID.thuộc_tính (không thêm params). Đổi loại, thêm hoặc xóa lớp bằng cách chỉnh config đầy đủ. Cố định revision khi render final.
- Mỗi preset có 1–16 lớp theo thứ tự từ dưới lên, dùng chung anchor và seed. Năm loại là fire, smoke, lightning, sparks và glow. Thuật toán Python nằm trong composite.py, DB chỉ lưu JSON. Cùng seed, thứ tự và thời điểm cho cùng chuyển động. Blend hỗ trợ normal, screen và add. Các hiệu ứng là mô phỏng 2D cách điệu.
- duration và delay tính bằng giây. animation là dãy [tỉ lệ thời gian sau delay, hệ số opacity] từ 0 đến 1 theo thứ tự tăng dần. size tính theo cạnh ngắn, scale nhân kích thước lớp. offset_x/y là tỉ lệ chiều rộng/cao. Mốc fixed dùng x/y, hand dùng landmark palm hoặc index, face và forehead tự theo dõi. Với object, gọi track_target trước và truyền track_id. Track chỉ định có ưu tiên cao hơn anchor. Hiệu ứng chỉ áp dụng trong đoạn đã chọn, video xuất vẫn giữ toàn bộ clip.
## Dự án và âm thanh

> Dùng vfx-director. Tạo project Demo cho clip.mp4 dài ít nhất 5 giây. Giây 1–4 đặt magic_circle tím và particles seed 42 bám cùng một bàn tay. Lưu revision, render preview, kiểm tra vị trí đầu, giữa và cuối. Chờ tôi duyệt.

> Mở lại project Demo, dùng remix_project thêm tiếng từ zap.wav ở giây 1.2, dài 0.8 giây, gain_db -6. So sánh hai revision và xuất preview đoạn 1–4.

Đặt cả video và âm thanh trong input/. Dùng create_project rồi save_project_version với expected_revision=0 khi tạo bản đầu. Các bản sau dùng số revision hiện hành. Đọc lại khi có xung đột. Các lớp xếp theo z rồi id. Ví dụ một phần tử của layers

```json
{"id":"dust","effect":"particles","seed":42,"start":1,"end":4,"points":[[1,0.4,0.6],[4,0.5,0.45]],"size":0.35,"color":"amber","z":2}
```

Dùng render_project_version với revision cụ thể, profile preview hoặc final. Mốc start/end cắt theo giây của nguồn. publish_project_version chỉ đánh dấu duyệt nội bộ. Giữ tên và nội dung nguồn ổn định để mở lại. Thay đổi file khiến render bị từ chối. File xuất và cache ở output/. Dùng `.venv/bin/python scripts/benchmark.py` đo mã hóa 120 frame giả lập 1080p trên máy hiện tại. Số đo này không phản ánh tốc độ tracking hay vẽ hiệu ứng.

## PostgreSQL 16

install.sh tạo mật khẩu riêng trong .env.vfx, khởi động dịch vụ tại 127.0.0.1 cổng 55432, chạy migration và doctor. Khi khởi động lại máy, chạy `docker compose --env-file .env.vfx up -d --wait db`. Dừng bằng `docker compose --env-file .env.vfx stop db`. Giữ cả volume và .env.vfx. Sao lưu DB bằng `bash scripts/backup.sh` vào data/backups/ và sao lưu input/, output/ riêng. Khôi phục thử vào một database trống mới bằng pg_restore trước khi thay cấu hình.

Nếu dùng PostgreSQL có sẵn, đặt VFX_DATABASE_URL trước khi chạy install.sh và trong môi trường MCP. Dùng database riêng có quyền migration. Ví dụ trong ~/.codex/config.toml khi mật khẩu nằm ở ~/.pgpass

```toml
[mcp_servers.vfx.env]
VFX_DATABASE_URL = "postgresql://vfx@localhost:5432/vfx"
```

Với SQLite cũ, sao lưu data/presets.sqlite3 và DB đích. Chạy `.venv/bin/python manage.py import` để xem trước rồi thêm `--apply` để nhập. Có thể chỉ định `--source`. File SQLite chỉ được đọc. Chạy lại không có --apply để kiểm tra new bằng 0.

## Phát triển

Xem [roadmap](plan/README.md) và [quy tắc](plan/quality.md). Cài dev bằng `.venv/bin/python -m pip install -r requirements-dev.txt -c requirements-dev.lock`. Chạy `bash scripts/check.sh lint` và `bash scripts/selftest.sh` cho Compose. Với PostgreSQL ngoài, đặt VFX_TEST_DATABASE_URL trỏ tới database test trống riêng, rồi chạy `bash scripts/check.sh`. Không dùng DB cá nhân làm DB test.
