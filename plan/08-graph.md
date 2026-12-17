# 0.8 • Node graph khai báo

Điều kiện: TL02. Giữ schema preset 1.0 làm giao diện đơn giản, không buộc người dùng chuyển đổi DB.

- [ ] **NG01 — Kiểu dữ liệu.** Định nghĩa graph_version, node ID, kind, node_version, ports, edges, params, output. Tách tín hiệu thời gian, vị trí, mask và lớp RGBA. Chỉ allowlist node đăng ký. Cấm Python, biểu thức eval, SQL và đường dẫn từ JSON. Giới hạn ban đầu 64 node, 128 cạnh. Pin node_version trong snapshot và cache. Khi thiếu phiên bản cũ, từ chối rõ ràng hoặc dùng adapter có fixture, không tự đổi sang latest. Test cycle, trùng ID, sai kiểu, thiếu output, kết nối mồ côi và graph quá lớn.
- [ ] **NG02 — Biên dịch.** Sau NG01, chuyển preset 1.0 thành chuỗi layer/blend đúng thứ tự. Sort topo ổn định, cấp seed như renderer cũ và dùng lại kết quả node chung trong một frame. Cache theo graph hash và phiên bản node. Test từng layer, preset fireball và overrides cũ bằng so sánh frame trước encode với CPU 1.0. Không tự ghi đè revision cũ.
- [ ] **NG03 — Công cụ.** Sau NG02, expose validate_graph, explain_graph và render_graph. Lỗi phải trỏ đúng node/port. Lưu graph theo revision bất biến, sửa một node không đổi nhánh độc lập. Test qua MCP stdio: graph không hợp lệ không tạo file, graph hợp lệ render được và mở lại được. Hoãn UI kéo thả cho tới khi có nhu cầu.
