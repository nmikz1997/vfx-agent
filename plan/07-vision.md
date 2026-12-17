# 0.7 • Hiểu bối cảnh và che khuất

Điều kiện: PM04 + TL02. Không bắt buộc cài model lớn. Trước mỗi model, ghi nguồn, license code/weights, checksum, kích thước, RAM/VRAM đo thực và cách gỡ. Chỉ tải khi người dùng chọn.

- [ ] **CV01 — Tracking nhiều đối tượng.** Chuẩn hóa sample gồm timestamp, target_id, tọa độ, confidence nếu có, trạng thái detected/interpolated/lost. Xác định lại đối tượng bằng box hoặc keyframe. Không nhảy sang tay khác khi mất dấu. Bổ sung track_camera với transform nền, reset khi cắt cảnh. Test hai tay giao nhau, tay bị che, camera rung và cut. Đo sai số pixel trên clip giả có quỹ đạo biết trước.
- [ ] **CV02 — Mask.** Sau CV01, thêm adapter segment_person hoặc segment_object nhận box/điểm. Đánh giá SAM 2 Tiny và phương án nhẹ, chỉ giữ backend đạt benchmark. Cache mask theo hash model, asset và prompt hình học. Dùng mask để hiệu ứng đi sau tay. Test biên tóc, tay chuyển động và mask mất giữa đoạn. So sánh IoU trên hình tổng hợp, lưu ảnh review không có dữ liệu cá nhân.
- [ ] **CV03 — Độ sâu tương đối.** Sau CV02, thử Depth Anything V2 Small. Làm mượt qua thời gian, reset theo cut, khai báo rõ không phải mét. Hỗ trợ ghi đè thứ tự trước/sau và tắt khi thiếu model. So sánh rung biên, frame time và VRAM với mask-only trước khi quyết định giữ.
