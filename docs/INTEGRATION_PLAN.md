# Integration Plan

## Phase 0 — Audit and foundation
- [x] Audit existing repository and current Windows build workflow.
- [x] Identify engine runtime separation requirement.
- [x] Record license blockers and current feature gaps.
- [x] Add adapter contracts, engine status UI, and integration tests.
- [x] Route core writing operations through a user-selected provider/model.
- [x] Pin analysis, outline and chapter writing to the project's Global Style snapshot.
- [x] Move provider credentials to the OS credential store with legacy-key compatibility.
- [x] Add SQLite backup/restore and migration checks.
- [x] Protect API credentials and add database backup/migration checks.

## Phase 1 — Writing engines
- [ ] Confirm StoryForge license with maintainer; integrate as isolated optional engine.
- [ ] Confirm StoryCraft license with maintainer; integrate as isolated optional engine.
- [ ] Normalize both engines to a shared job request/result schema.
- [x] Add provider/model routing for writing tasks and immutable project style snapshots.
- [ ] Persist model/provider/version, prompt and style hashes on every generated artifact.
- [ ] Persist benchmark inputs, outputs, versions, latency and cost when available.

## Phase 2 — Source intake
- [ ] Import TXT, Markdown, DOCX, EPUB and PDF with extraction warnings.
- [ ] Add URL metadata intake; do not bypass access controls or DRM.
- [x] Add optional local CPU / cloud audio transcription adapter and transcript review.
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


## Transcription Engine implementation notes

- Audio originals are stored content-addressed under `data/sources/<project_id>/` and included in validated backups.
- Local Faster-Whisper runs in an isolated optional virtual environment; it is not bundled into the portable EXE.
- OpenAI Whisper API is an opt-in cloud path; the UI discloses upload and enforces the 25 MB API limit.
- Transcript edits are saved to the source library and can be attached to the manuscript. Video audio extraction remains future work.
- Setup guide: `docs/TRANSCRIPTION_ENGINE.md`.
