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
- [x] Persist model/provider/version, prompt/style/output hashes, duration, status and provider-reported token usage for story-generation calls.
- [x] Lock provider/model per project; require explicit confirmation and retain model-change history.
- [x] Persist benchmark inputs, outputs, model identifiers, prompt/style/output hashes, latency, and provider-reported token usage; monetary cost remains unavailable when providers do not report it.
- [x] Add local AI Usage dashboard for generation and benchmark token/latency/error aggregation without fabricating monetary cost.

## Phase 2 — Source intake
- [x] Import TXT, Markdown, DOCX, EPUB and PDF with extraction warnings.
- [x] Add URL metadata intake; do not bypass access controls or DRM.
- [x] Add optional local CPU / cloud audio transcription adapter and transcript review.
- [x] Add source provenance and rights/permission record.

## Phase 3 — Audio production
- [x] Integrate TTS-Story through its documented HTTP API; keep upstream app code in a separate installation.
- [x] Keep TTS engines/model weights outside the base EXE.
- [x] Add multi-speaker voice assignment, chapter splitting, job tracking, full audio download and M4B controls.
- [ ] Add CPU-friendly defaults and optional cloud TTS.
- [x] Add chapter ZIP download and M4B request/progress/download controls.
- [x] Add per-chunk preview, targeted regeneration, chapter/Full Story rebuild.
- [x] Add chunk-level FX preview/editing and speaker-wide bulk regeneration.
- [x] Add deterministic audio QC for missing/empty files, WAV silence and chunk-duration outliers.
- [x] Add optional FFmpeg-based compressed-audio metadata and waveform QC.
- [x] Add an opt-in real-engine E2E test harness; actual synthesis validation remains environment-dependent.

## Phase 4 — Release
- [ ] Windows 10/11 clean-machine test.
- [ ] Portable folder persistence and backup/restore test.
- [ ] GitHub Actions build, smoke test, artifact upload and tagged release.
- [ ] Verify third-party code/model licenses and attribution notices.

## Audio production implementation notes

- TTS-Story remains a separate optional service; its source, virtual environment, model files and caches are not bundled into Story Factory Portable.
- The TTS-Story API key is stored through the OS credential manager; remote non-loopback HTTP is rejected in favor of HTTPS.
- Generated audio is stored under `data/audio_productions/` and included in validated backups.
- Compressed waveform analysis requires separately installed FFmpeg; absence of FFmpeg does not break normal Portable operation.
- The live E2E test submits one short job only when explicitly enabled. Standard CI uses mocked adapter tests and does not contact external services.


## Benchmark provenance notes

- Each benchmark provider request is persisted as a child record with stage, provider/model identifier, prompt/output/style hashes, status, elapsed time, and bounded error details.
- Token usage is normalized from Gemini, Anthropic, and OpenAI-compatible response metadata when present. No monetary cost is fabricated; unsupported provider billing data remains unavailable.
- Existing benchmark result JSON and prior history remain backward-compatible.
- See `docs/BENCHMARK_PROVENANCE.md` for field definitions and privacy limitations.
