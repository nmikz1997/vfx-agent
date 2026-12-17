# Bản thử VFX Agent cá nhân

Phạm vi PR #1 là dựng video cục bộ qua Codex MCP, một nguồn video mỗi revision. Các nhóm dưới đây mô tả code có thể thử và các điều kiện còn thiếu của [40 task](plan/README.md). Chưa đánh dấu hoàn tất các mốc phát hành.

| Nhóm | Có thể thử | Còn thiếu hoặc cần xác nhận |
|---|---|---|
| F01–06 | Domain preset, shim tương thích, lock thư viện lõi, Ruff, kiểm tra file riêng tư, CI 3.11/3.12 | Phân lớp toàn bộ module, contract lỗi, cấu hình, telemetry, type check, coverage và khóa toàn bộ phụ thuộc tùy chọn |
| DB01–03 | Compose PostgreSQL 16, migration Alembic, doctor, import SQLite có dry run, kiểm tra ghi đồng thời | Diễn tập phục hồi với bản sao DB hiện hữu của người dùng |
| PM01–04 | Liên kết nguồn, hash, snapshot kèm track, job đồng bộ và lịch sử | Hàng đợi bền vững, thu hồi job treo, hủy, dọn cache theo quota |
| PJ01–05 | CRUD với archive/restore, khóa phiên bản, diff, duplicate, khôi phục revision, duyệt nội bộ | Kiểm tra đầy đủ các cuộc đua cập nhật, phân trang và vòng đời artifact |
| TL01–04 | 16 lớp, 8 file âm, cue, remix dùng cache hình, cắt đoạn khi xuất | Cache theo đoạn, nhiều nguồn, độ chính xác PTS với VFR và đồng bộ clip dài |
| AI01–04 | Hướng dẫn vfx-director, contact sheet, xem và sửa track | Giới hạn lượt sửa dựa vào hướng dẫn. Chưa có sandbox plugin hay kiểm duyệt tự động bắt buộc. Không chạy script lạ |
| GPU01–03 | Probe, benchmark, auto chọn NVENC nếu probe qua, libx264 | Đo trên RTX 2070, GPU compositing, fallback khi encoder hỏng giữa chừng |
| CV01–03 | Bàn tay, mặt, CSRT, chuyển động nền, đa giác che tĩnh | Phân đoạn theo thời gian, độ sâu, camera 3D và kiểm chứng với video thực |
| NG01–03 | Chuyển preset sang graph, kiểm tra DAG, giải thích thứ tự, render qua preset | Node nâng cao, cache từng node, kiểm tra tương đương hình toàn bộ thư viện |
| FX01–02 | Hạt NumPy với trọng lực, seed và nghiệm theo thời gian cho phép tua trực tiếp | Worker Blender cách ly, nhập RGBA, so sánh Taichi và đo tài nguyên |
| REL01–03 | Installer, demo, selftest, backup, workflow kiểm tra cài mới | WSL2 thật, khôi phục đầy đủ cả media, benchmark và ma trận nghiệm thu phát hành |

## Review nhanh sau cài đặt

1. Làm theo [README](README.md). Demo phải tạo MP4 dọc 4 giây có tiếng, quả cam, vòng phép và hạt. Selftest cần Docker đang chạy và sử dụng DB tạm riêng.
2. Đặt clip thử trong input/. Chạy yêu cầu mẫu, đối chiếu preview ở ba mốc, kiểm tra che khuất và mất dấu. Ảnh trả qua MCP có thể đến model.
3. Mở phiên Codex mới, mở lại project và đổi riêng âm lượng. Với cùng profile, encoder và cache còn nguyên, kiểm tra visual_cache_hit. So sánh revision trước khi xuất final.
4. Sao lưu DB và media riêng. Không xóa volume, nguồn hoặc .env.vfx khi cập nhật. Khi test xung đột, không ghi đè tự động.
