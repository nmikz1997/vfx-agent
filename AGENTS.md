# VFX Agent
- Implement only the requested task. Read its plan file and relevant code, not the whole roadmap. One task per PR. No unrelated refactor, lint bypass or untrusted scripts.
- Before handoff: stage intended files, run `bash scripts/check.sh`, report tests, gaps and task ID. Never commit private media, models, caches or secrets.
- Video edits: use vfx MCP. Inspect source, sample only permitted frames, check tracking and preview at start/middle/end. Correct drift. Final from original with reviewed settings.
- Presets: prefer overrides by ID. Validate, pin revision, save with expected_revision. Never retry conflicts blindly.
