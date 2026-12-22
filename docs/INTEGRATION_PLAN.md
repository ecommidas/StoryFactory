# Integration Plan

## Phase 0 — Audit and foundation
- [x] Audit existing repository and current Windows build workflow.
- [x] Identify engine runtime separation requirement.
- [x] Record license blockers and current feature gaps.
- [ ] Add adapter contracts, engine status UI, and integration tests.
- [ ] Protect API credentials and add database backup/migration checks.

## Phase 1 — Writing engines
- [ ] Confirm StoryForge license with maintainer; integrate as isolated optional engine.
- [ ] Confirm StoryCraft license with maintainer; integrate as isolated optional engine.
- [ ] Normalize both engines to a shared job request/result schema.
- [ ] Add provider/model routing per task and immutable project style snapshots.
- [ ] Persist benchmark inputs, outputs, versions, latency and cost when available.

## Phase 2 — Source intake
- [ ] Import TXT, Markdown, DOCX, EPUB and PDF with extraction warnings.
- [ ] Add URL metadata intake; do not bypass access controls or DRM.
- [ ] Add audio transcription adapter and transcript review.
- [ ] Add source provenance and rights/permission record.

## Phase 3 — Audio production
- [ ] Integrate TTS-Story using its Apache-2.0 project license, preserving upstream notices.
- [ ] Install local TTS engines only when requested; keep model weights out of the base EXE.
- [ ] Add CPU-friendly defaults and optional cloud TTS.
- [ ] Add per-chunk retry, preview, chapter stitching, MP3/M4B export and duration checks.

## Phase 4 — Release
- [ ] Windows 10/11 clean-machine test.
- [ ] Portable folder persistence and backup/restore test.
- [ ] GitHub Actions build, smoke test, artifact upload and tagged release.
- [ ] Verify third-party code/model licenses and attribution notices.
