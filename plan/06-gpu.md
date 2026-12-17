# 0.6 • Hiệu năng RTX 2070 trên WSL2

Điều kiện: TL04. CPU là mốc đối chiếu. Không giả định máy có NVIDIA hoặc tăng tốc chỉ vì có tên encoder.

- [ ] **GPU01 — Đo trước.** Tool check_hardware báo OS, CPU, RAM, driver, GPU/VRAM nếu có, bản FFmpeg và kết quả encode thử 1 giây. Ẩn hostname/serial. Fixture 10 giây 1080p30 cố định seed. Đo decode, tracking, compose, encode riêng, lấy trung vị 3 lần, ghi FPS và peak RAM/VRAM nếu đo được. Test cả khi thiếu nvidia-smi.
- [ ] **GPU02 — Encode.** Sau GPU01, thêm chế độ auto ưu tiên h264_nvenc khi probe thực thành công. Khi lỗi phần cứng, xóa file tạm và thử libx264 một lần, ghi lý do. Nếu user ép encoder thì báo lỗi thay vì đổi ngầm. Không retry lỗi input/disk. Test bằng mock OOM và trên laptop thật. Đối chiếu duration, audio, chất lượng và kích thước. Phân biệt tăng tốc encode với render.
- [ ] **GPU03 — GPU compositing thử nghiệm.** Sau GPU02, prototype ModernGL cho glow và blend. Tạo context một lần, tái dùng buffer và đo cả chi phí truyền dữ liệu. So sánh sai số ở vùng có hiệu ứng với CPU trên 3 màu, alpha 0/1 và rìa ảnh. Báo p95 sai số kênh, VRAM, FPS. Chỉ chọn mặc định khi nhanh hơn end-to-end và hình được duyệt. Giữ extras GPU tùy chọn.
