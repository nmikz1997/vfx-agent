# Foundation • 6 PR trước DB01

Đây là đặc tả công việc, chưa phải chức năng hiện có. Giữ 12 tool MCP, preset 1.0, đường dẫn dữ liệu, lệnh setup và CPU smoke hoạt động sau từng PR. Mỗi lần chỉ đọc task được giao. Mọi PR chạy bash scripts/check.sh. Không kéo dependency nặng vào đường chạy cơ bản.

- [ ] **F01 — Ranh giới module và entrypoint** · Bắt đầu từ main hiện tại.

  Chốt sơ đồ đích dưới src/vfx_agent: domain (kiểu dữ liệu, quy tắc), application (use case, port), infrastructure (DB/cache/filesystem), engine (tracking/render/audio), adapters (MCP, GPU, Vision), plugins (hiệu ứng). Application chỉ phụ thuộc domain và port. Engine không import MCP hay DB. Adapter và infrastructure triển khai port. Chỉ bootstrap nối implementation với use case. Không thêm thư mục trống, không di chuyển toàn repo trong một PR.

  Lập bảng ánh xạ module cũ → đích. Di chuyển thử một module thuần như schema.py, giữ shim import cũ. Cập nhật setup, guard và test_smoke.py để server khởi động từ working directory bất kỳ, kể cả trong thư mục tạm. Không suy ra data root từ vị trí mới của module. Thêm test âm cho import tương đối và import qua tên package đầy đủ.

  **Đạt:** so sánh tên, input/output schema và loại nội dung trả về của 12 tool trước/sau bằng fixture chuẩn hóa. Preset cũ mở được. Test chạy từ ngoài repo không sinh thêm data/ sai chỗ. Nếu lỗi, revert PR không cần rollback dữ liệu.

- [ ] **F02 — Contract có phiên bản** · Sau F01.

  Theo [hợp đồng chung](01-contracts.md), thêm kiểu Pydantic thuần và fixture tối thiểu cho 6 nhóm, không tạo bảng, endpoint hoặc render mới. Dùng lại Preset/resolve, không sao chép validator sang adapter. Xuất JSON Schema tự động từ model. Một lệnh tái sinh có kết quả ổn định, CI báo drift. Mỗi task về sau chỉ mở mục contract liên quan.

  **Đạt:** round-trip JSON không đổi ý nghĩa. Test mỗi nhóm có ít nhất một input hợp lệ và một input hỏng. Từ chối version không hỗ trợ, NaN, trường lạ và tham chiếu sai kiểu. Không ép public API cũ chuyển từ giây sang microsecond.

- [ ] **F03 — Cấu hình và lỗi** · Sau F02.

  Một Settings có kiểu, khởi tạo tại bootstrap, truyền vào service. Ưu tiên override test/CLI → biến môi trường → mặc định. Tách VFX_DATABASE_URL và VFX_TEST_DATABASE_URL. Giữ tương thích đến DB02. DB03 bắt buộc URL PostgreSQL ở runtime, không đặt mặc định SQLite mới. Khai báo root, timeout, giới hạn pixel/byte, số worker mặc định 1. Chỉ thêm pydantic-settings khi cần. Không đọc .env ở thư mục làm việc bất kỳ. Map exception ở biên MCP theo mục E. Giữ isError và hành vi tool cũ.

  **Đạt:** test path traversal/symlink, cấu hình sai dừng sớm, DSN sai không fallback, không lộ secret trong repr/log/error. Không import GPU tại startup.

- [ ] **F04 — Quan sát và giới hạn tài nguyên** · Sau F03.

  Dùng logging chuẩn JSON trên stderr. Correlation ID theo request, job ID nếu có. Thu thập stage, elapsed_ms, cache_hit, error_code, backend. Chỉ cho phép trường đã duyệt. Không lưu prompt, path cá nhân, DSN, frame hoặc nội dung MCP. Kiểm tra dung lượng trước encode, timeout và dọn process/file tạm khi hủy. PM04 sẽ quản lý trạng thái bền vững.

  **Đạt:** chạy hai yêu cầu song song không lẫn ID. Giả lập timeout, đầy đĩa, tiến trình con lỗi. Không còn output dở, nguồn không đổi, stdout chỉ có MCP. Test chuỗi bí mật giả trong lỗi không xuất hiện ở log.

- [ ] **F05 — Mở rộng CI theo rủi ro** · Sau F04.

  Giữ Ruff, guard, unittest và smoke. Bổ sung mypy cho module mới, coverage nhánh bằng coverage.py hoặc pytest-cov, kiểm tra contract drift, rule import theo package. Dùng import-linter nếu guard hiện tại không đủ. Đo baseline rồi chặn giảm coverage ở domain/application, không bỏ qua file khó. Thêm kiểm tra link và ID/dependency roadmap bằng dữ liệu trong README. Tách scan Bandit và pip-audit thành job phù hợp, giới hạn thời gian, báo riêng lỗi mạng. Miễn trừ phải có lý do, ngày hết hạn và reviewer.

  **Đạt:** fixture lỗi kiểu, import ngược, contract drift, dependency vòng đều làm đúng job thất bại. Không dùng token trả phí hoặc clip riêng. Duy trì lệnh local tương đương. DB01 mới bổ sung service PG. Không bật branch protection thay chủ repo.

- [ ] **F06 — Dependency và cài đặt tái lập** · Sau F05.

  Tách core/dev/hands và extras tương lai. Chọn một công cụ lock, ghi lệnh tạo lại, runtime và nền tảng hỗ trợ. Khóa cả dependency gián tiếp, giữ đúng một bản phân phối cv2 trong mỗi môi trường. Kiểm tra pip check, phiên bản FFmpeg/ffprobe và checksum model. Setup, CI, audit dùng cùng nguồn lock. Không cài GPU/Blender mặc định. Ghi cách quay về lock cũ.

  **Đạt:** cài sạch trên Linux 3.11 và 3.12, chạy smoke không cần model. Kiểm thử --hands với cache hoặc job riêng có mạng. Cài hai lần không thay lock. Nêu rõ môi trường chưa thử. Khi DB02 thêm Alembic phải cập nhật lock cùng PR.
