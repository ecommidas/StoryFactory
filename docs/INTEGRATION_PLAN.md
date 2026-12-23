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
- [x] Integrate TTS-Story through its documented HTTP API; keep upstream app code in a separate installation (Apache-2.0).
- [x] Keep TTS engines/model weights outside the base EXE; connect to separately installed TTS-Story.
- [x] Add multi-speaker voice assignment, chapter splitting, job tracking, full audio download and M4B request controls.
- [ ] Add CPU-friendly defaults and optional cloud TTS.
- [x] Add chapter ZIP download and M4B request/progress/download controls.
- [x] Add per-chunk preview, text/voice-direction edits, targeted regeneration, and chapter/Full Story rebuild controls.
- [x] Add chunk-level FX preview/editing and speaker-wide bulk regeneration.
- [x] Add deterministic audio QC for missing/empty files, WAV digital silence, and chunk-duration outliers.
- [ ] Add decoded waveform analysis for compressed formats and real-engine end-to-end synthesis checks.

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


## Audio Production implementation notes

- Story Factory submits and tracks TTS-Story jobs through its documented local HTTP API; the upstream application is not vendored or embedded.
- The TTS-Story network API key is stored through the OS credential manager; remote non-loopback HTTP is rejected in favor of HTTPS.
- Manuscript chapters are converted to plain chapter headings. Multi-speaker tags and voice assignments remain editable before submission.
- Generated audio is stored under `data/audio_productions/` and included in checksum-validated Story Factory backups.
- Upstream TTS-Story code is Apache-2.0, while TTS models, weights, voices, and provider services retain separate licenses/terms.
- Setup and use: `docs/AUDIO_PRODUCTION.md`.
- Completed in the audio chapter-export increment: chapter ZIP download plus M4B request, progress refresh and local download.
- Completed in the chunk-review increment: completed-job review restore, chunk list/preview, targeted chunk regeneration, and chapter/Full Story rebuild.
- Added lightweight Audio Quality Control: file presence/size checks, WAV PCM header and digital-silence checks, and chunk duration metadata outlier detection.
- Added speaker-wide bulk regeneration using sequential per-chunk API calls, chunk-level FX preview/apply, and speaker-wide FX apply. Compressed-audio waveform analysis and a full end-to-end synthesis test with a configured real TTS engine remain.