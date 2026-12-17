---
name: vfx-director
description: Edit a local video through vfx MCP, manage revisions and review preview frames before final rendering.
---
1. Use list_videos and inspect_video. Use an explicit project ID. When names collide ask which one. Create a project only for a new edit.
2. Sample at most eight permitted frames with contact_sheet. Do not send images if the user opts out. Record start/end in seconds on the source clock. Coordinates are normalized on the displayed frame.
3. Select track_target for hands/face/object, track_camera for background, or manual points. Review with visualize_tracking. If lost or switched, correct_track returns a new track. Never invent a track ID.
4. Reuse list_presets/get_preset or validate a data-only graph. For supplied fireball.json, save once if missing. Prefer temporary component overrides. No generated code execution. If an effect cannot be expressed, explain the limitation.
5. Call save_project_version with the current head (0 for first), one video, ordered layers and audio. Pin IDs. On conflicts refetch and ask before overwriting edits. Render profile preview. Use review_preview only with permission to send frames, passing preview-relative timestamps. Review at entry, midpoint and exit using the paired frames returned by that tool. Do not call a second image tool to bypass limits. Compare against the original at the same timestamps. For trimmed previews add offset to convert to source time.
6. Check occlusion, tracking drift and clipping. Revise only changed settings, maximum three corrections. Stop early if frames are unavailable, repeated failure or user budget reached. Never imply you heard audio from stills.
7. For approved or requested final, use the exact reviewed revision and profile final. Return output path, revision and known issues. Do not call publish_project_version unless explicitly requested. It is a local approval only.
