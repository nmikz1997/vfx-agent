# Vận hành VFX Agent

## Làm việc hằng ngày

Mở WSL tại thư mục repo, chạy `docker compose --env-file .env.vfx up -d --wait db` và `codex`. Nếu dùng render đồng bộ, server tự xử lý. Với hàng đợi, mở thêm một terminal và chạy `.venv/bin/python jobs.py worker`. Mỗi máy cá nhân chỉ cần một worker. Dùng `jobs.py once` để lấy tối đa một job rồi thoát.

> Tạo project từ clip.mp4. Bám hai bàn tay bằng track_targets với side riêng, thêm vòng phép ở tay trái và hạt màu xanh ở tay phải. Lưu bản đầu, xuất preview từ giây 1 đến 4. Tôi đồng ý gửi ba cặp ảnh mẫu cho model để kiểm tra. Dừng sau preview.

1. Xác định ID bằng list_projects. Dùng get_project lấy head_revision và lock_version. Khi trùng tên, chọn ID trước khi sửa. Nội dung dùng expected_revision, metadata và duyệt dùng expected_lock_version. Mở lại khi gặp CONFLICT.
2. Dùng inspect_timeline đọc mốc microsecond. Khi gọi save_project_version hoặc render_project_version, truyền giây tính từ đầu video. Với graph, dùng preset_to_graph, validate_graph, save_graph rồi lưu layer effect preset với graph_name và revision thay cho preset. get_graph mở đúng phiên bản.
3. Với hàng đợi, dùng enqueue_render kèm project_id, revision và profile. Gọi list_render_jobs để xem kết quả hoặc cancel_render bằng job_id. Worker kiểm tra hủy khoảng mỗi giây. Sau 90 giây không có heartbeat, lần lấy việc kế tiếp đánh dấu thất bại. Không tự retry. Render đồng bộ không hỗ trợ cancel_render.
4. Với preview thành công, review_preview dùng giây tương đối của bản cắt. Cần allow_frames=true sau khi được phép. Mỗi lượt tối đa bốn cặp ảnh, ba lượt cho một revision. Đây là giới hạn của tool này. Các tool cũ vẫn có thể trả ảnh. Không dùng khi chưa có quyền gửi ảnh. Kiểm tra tiếng trực tiếp ở file MP4.
5. Khi thay tiếng, remix_project tạo revision mới. Kiểm tra visual_cache_hit, audio_cache_hit và mux_cache_hit. Cache nằm trong output/. Dùng prune_cache với keep_mb, xem trước số byte rồi mới dùng apply=true. Dừng renderer trước khi dọn. Giữ nguyên file nguồn và tên file.
6. Dùng render_project_version trên revision đã xem, profile final. publish_project_version chỉ ghi nhận duyệt nội bộ và cần yêu cầu rõ ràng.

## Che khuất và model

Trường holdout nằm trên từng layer. Mặc định tắt. Dùng một trong các cấu hình sau.

```json
{"mode":"box","box":[0.25,0.15,0.5,0.7],"threshold":0.5}
```

```json
{"mode":"person","threshold":0.55,"invert":false}
```

Box dùng GrabCut với hình chữ nhật cố định trên từng frame. Person dùng MediaPipe Selfie Segmentation từ gói cài bằng --hands. Dùng occlude cho đa giác thủ công. Khi thiếu model, gỡ holdout khỏi revision mới hoặc cài đúng model. Không tự thay model trong bản cũ.

Depth là thử nghiệm cho ONNX tương thích OpenCV DNN, RGB NCHW 518 × 518 chuẩn hóa ImageNet, output một bản đồ nghịch độ sâu tương đối, giá trị lớn ở gần. Không có đơn vị mét. Tự chọn bản export tin cậy và xác nhận nguồn, quyền sử dụng, checksum trước khi nạp. Server không tải weights từ project. Dùng cùng SHA-256 đã xác minh ở model_sha256, mode depth, threshold từ 0 đến 1. Không có cam kết mọi bản export đều chạy.

```bash
.venv/bin/python model_registry.py list
.venv/bin/python model_registry.py enroll --id depth --source "$ONNX_PATH" --sha256 "$APPROVED_SHA256"
.venv/bin/python model_registry.py remove --id depth
```

Remove chỉ xem trước. Dừng worker và MCP trước khi thêm --apply. Cất bản sao weights nếu cần mở lại project cũ. Model tay lấy từ Google Hand Landmarker float16/1, hash trong setup.sh. MediaPipe và các weights có thể có điều khoản khác nhau, cần rà soát trước khi phân phối.

## GPU

CPU chạy mặc định. Dùng check_hardware hoặc `.venv/bin/python scripts/benchmark.py` để kiểm tra FFmpeg. encoder auto thử NVENC rồi mới dùng CPU. Khi ép h264_nvenc lỗi sẽ trả về cho người gọi. Chạy `.venv/bin/python scripts/bench_stages.py` để đo ba lượt 300 frame 1080p. Decode có thể chạy gối với vẽ. Các FPS từng bước không cộng lại thành tốc độ toàn video.

```bash
.venv/bin/python -m pip install -r requirements-gpu.txt -c requirements-gpu.lock
VFX_TEST_EGL=1 .venv/bin/python -m unittest test_gpu
VFX_BLEND=egl .venv/bin/python jobs.py worker
```

EGL chỉ xử lý phép blend trên vùng ảnh, tạo tile vẫn ở CPU. Driver có thể chọn llvmpipe. Tắt VFX_BLEND và khởi động lại nếu không có EGL hoặc không nhanh hơn. Cấu hình mặc định vẫn dùng CPU cho compositing.

## Blender và phê duyệt

Chỉ dùng template crystal đi kèm từ checkout tin cậy. Chạy các lệnh sau ở terminal cá nhân. MCP không nhận script, Docker socket, scene hay tên image tùy ý.

```bash
docker build -t vfx-crystal:local sandbox/
.venv/bin/python plugins.py stage --version 1
```

Xem ảnh PNG theo digest trong data/plugins/. Khi đã xem và chấp nhận, dùng `.venv/bin/python plugins.py approve --version 1 --sha256 "$APPROVED_SHA256"` với hash pixel do stage trả về. list_plugins trả metadata để đưa nguyên vào trường plugin của layer effect plugin. Chọn phiên bản mới khi đổi artifact. Quay lại bằng revision trỏ tới hash cũ. Chuỗi 30 frame RGBA 128 × 128, sRGB straight alpha, lặp 1 giây. Áp dụng transform của layer 2D.

Giới hạn an toàn gồm container không mạng, non-root, filesystem chỉ đọc, tmpfs 128 MiB, 2 CPU, 2 GiB RAM, 128 PID, timeout 180 giây, không mount host. Docker daemon và image local thuộc miền tin cậy. Không chạy scene hoặc plugin Python bên ngoài. Nếu Docker không hoạt động, bước stage dừng. Khi render video engine chỉ đọc pixel đã duyệt. Không cấp quyền Docker cho dữ liệu đầu vào.

## Nâng cấp, backup và gỡ

Dừng các phiên ghi. Với bản Compose đã cài, chạy trong checkout hiện tại trước khi đổi code.

```bash
backup=$(.venv/bin/python recovery.py)
.venv/bin/python recovery.py --verify "$backup"
```

Backup đặt trong data/backups/. Bao gồm pg_dump, manifest SHA-256, mã commit, file trực tiếp trong input/, output/ trừ cache, models/ và data/plugins/. Sao lưu riêng .env.vfx và mã nguồn. Chỉ khôi phục bản do bạn tạo và tin cậy. Dữ liệu riêng tư chưa mã hóa. Bản verify dùng thư mục và database ngẫu nhiên, kiểm hash và render tối đa hai giây từ revision mới nhất nếu có. Không tự chuyển DB đang dùng.

Để cập nhật, giữ checkout cũ, dùng đúng nhánh và chạy bash install.sh --hands. Doctor kiểm tra Alembic 0004. Nếu gặp lỗi, dừng ghi, giữ nguyên DB lỗi, dùng checkout và dependency lock ở commit cũ, chép lại media đã xác minh và pg_restore --exit-on-error --no-owner vào database mới trống. Chỉ chuyển VFX_DATABASE_URL sau khi doctor và preview thành công. Không thử downgrade trực tiếp. Với SQLite, xem README về import. Với DB ngoài, dùng công cụ backup và restore của máy chủ đó.

Nếu kết nối lỗi, kiểm tra Docker Desktop, tích hợp WSL và cổng 55432. Không tạo lại mật khẩu khi volume còn tồn tại. Nếu thiếu dung lượng, kiểm tra quota trước khi dọn. Các biến VFX_MAX_PIXELS, VFX_MAX_BYTES, VFX_MAX_SECONDS, VFX_MIN_FREE_MB và VFX_TIMEOUT điều chỉnh giới hạn khi khởi động. Timeout áp dụng cho worker. Gỡ bằng codex mcp remove vfx rồi docker compose --env-file .env.vfx down. Giữ volume và bản sao lưu cho đến khi xác minh phục hồi.

## Phát triển

Chạy bash scripts/lock.sh với uv để tái tạo dependency lock, kiểm diff rồi thử trên môi trường sạch. Dùng python scripts/contracts.py để đọc schema và --update để ghi fingerprint sau khi review thay đổi. CI kiểm tra lint, đồ thị phụ thuộc 40 task, smoke stdio, restart, PostgreSQL, MediaPipe, EGL, Docker và khôi phục. Workflow audit riêng có thể chạy thủ công và theo lịch trên nhánh mặc định.
