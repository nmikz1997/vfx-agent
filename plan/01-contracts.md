# Hợp đồng mục tiêu • tham chiếu theo mục

F02 định nghĩa model và fixture. Các task ghi dưới đây triển khai nghiệp vụ. Tên trường là đề xuất nội bộ, giữ tương thích cho MCP hiện hữu. Mỗi tài liệu gốc có schema_version riêng, khởi đầu "1.0". ID là chuỗi opaque, revision là số nguyên dương. Dữ liệu lưu UTC, số hữu hạn, cấm trường dư. Đổi kiểu hoặc ý nghĩa cần version mới, adapter đọc bản cũ, fixture migration và test rollback. Không ghi đè snapshot cũ khi đọc.

## A • ProjectManifest (PM02, PJ03)

- project_id, revision, parent_revision nullable cùng project và nhỏ hơn revision, assets chứa asset_id + sha256 + role, renderer_version, seed, effects chứa id + preset_name + preset_revision + resolved_config + overrides. Ghi phiên bản plugin và hash nếu có. Không đưa path tuyệt đối hay credential vào manifest.
- Trước TL01 dùng một nguồn và khoảng start_us/end_us mỗi hiệu ứng. Sau TL01 thêm timeline_ref theo version, có chuyển đổi từ bản cũ. Không cho phép hai nguồn sự thật mâu thuẫn. Track tham chiếu immutable snapshot hoặc dữ liệu đủ để khôi phục kèm chỉnh tay. Không coi cache có thể xóa là nguồn duy nhất.
- PM02 kiểm tra tồn tại và quyền tham chiếu ở service. Test sửa preset latest không đổi bản đã lưu, hai project không tham chiếu nhầm revision.

## B • Timeline (TL01)

- timeline_id, revision, project_id, layers theo id ổn định. Layer: kind video/effect/audio, z_index, start_us, end_us, source_in_us và đúng một ref theo kind. Hình/tiếng trỏ asset, hiệu ứng trỏ effect ID của snapshot. Có thể kèm track_ref.
- Khoảng [start_us,end_us), start_us không âm, end_us lớn hơn start_us. Đổi giây tại biên MCP một lần, làm tròn đến microsecond gần nhất, điểm giữa làm tròn lên. Sử dụng PTS thật. Giữ animation của preset theo tỉ lệ 0–1 trong lớp. Test hai đoạn sát biên không nhân đôi frame.

## C • TrackingSnapshot (PM03, CV01)

- track_id, source_sha256, orientation, tracker_version, model_hash nullable, sampling_hz, target_id, samples. Mỗi sample có t_us tăng nghiêm ngặt, state detected/interpolated/lost, x/y theo ảnh hiển thị trong [0,1], confidence nullable. Khi lost, x/y phải null. Không suy diễn qua đoạn mất dấu dài.
- Cho phép thay samples bằng artifact_ref + checksum, đúng một trong hai. Dữ liệu sửa tay là delta có version. Adapter giữ mảng [sec,x,y] cho client cũ. Test clip xoay 90 độ và nguồn đổi bytes nhưng giữ tên.

## D • RenderRequest và RenderResult (PM04, PJ05)

- Request: project_id, revision cụ thể, profile preview/final, encoder, manifest_hash và range_us tùy chọn. Resolve latest một lần trước khi tạo job. Tách request_id để truy vết khỏi request_hash để cache. Hash JSON chuẩn hóa, gồm version engine, seed, hash nguồn và profile, loại thời gian tạo và ID log.
- Result: job_id, revision, status, actual_backend, outputs gồm asset_id + checksum + duration_us + frame_count, error nullable. Succeeded cần output đã probe, failed cần lỗi. Không báo thành công từ mã thoát encoder đơn thuần. Render theo project mới yêu cầu revision, render_video cũ vẫn độc lập.

## E • Error (F03)

- Các trường code, message, retryable, request_id, details đã lọc. Bổ sung INVALID_ARGUMENT, NOT_FOUND, CONFLICT, ARCHIVED, ASSET_CHANGED, DEPENDENCY_MISSING, DB_UNAVAILABLE, RESOURCE_LIMIT, RENDER_FAILED, UNSUPPORTED_VERSION. Code ổn định, không parse message để điều khiển workflow. CONFLICT trả current_revision hoặc current_lock_version, không tự ghi lại.
- Ví dụ: {"code":"CONFLICT","message":"Revision changed","retryable":false,"request_id":"req-7","details":{"current_revision":4}}. Với MCP cũ giữ kênh lỗi hiện có, lỗi nội bộ không gửi traceback.

## F • PluginManifest (AI03–04, NG01)

- plugin_id, plugin_version, engine_api_version, artifact_sha256, params_schema, inputs, outputs, capabilities. Chỉ dùng kiểu dữ liệu allowlist. Không thực thi chuỗi lệnh từ JSON. Registry khóa theo ID + version, không thay artifact cùng version. Mỗi hash mới cần duyệt riêng.
- Phân biệt schema hợp lệ với plugin được phép chạy. Thiếu runner cách ly thì từ chối. F02 chỉ kiểm tra dữ liệu. Test plugin sai API, checksum sai, cổng không biết và params vượt giới hạn.
