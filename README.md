# VFX Agent • Codex MCP

Server Python stdio chạy trên máy cá nhân. Codex đọc yêu cầu, chọn mục tiêu và gọi tool. OpenCV vẽ hiệu ứng, FFmpeg xuất MP4. Không có web server hay lời gọi OpenAI API trong repo. Codex dùng tài khoản của bạn và có hạn mức riêng. Khi gọi extract_frames, ảnh mẫu được trả về cho client và có thể gửi tới model.

## Cài trên Ubuntu / WSL2

Dùng Python 3.11 hoặc 3.12, cài Codex CLI trong cùng môi trường WSL. Chạy từ thư mục repo trong filesystem Linux.

```bash
sudo apt update
sudo apt install -y python3-venv ffmpeg curl libgl1 libglib2.0-0 libportaudio2
bash setup.sh --hands
.venv/bin/python test_smoke.py
codex login
codex mcp add vfx -- "$PWD/.venv/bin/python" "$PWD/server.py"
codex mcp list
codex
```

Chọn Sign in with ChatGPT nếu workspace cho phép. Bỏ --hands để cài nhẹ khi chỉ dùng mặt, vùng vật thể và keyframe thủ công. Có thể chạy lại với --hands để tải MediaPipe và model Google đã kiểm SHA-256. Không cần CUDA. Nếu đã có cấu hình vfx ở đường dẫn cũ, dùng codex mcp remove vfx rồi thêm lại. Khởi động lại phiên Codex sau khi sửa plugin.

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
