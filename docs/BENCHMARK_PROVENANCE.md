# Benchmark provenance and telemetry

Each benchmark run keeps the original premise and complete result JSON, plus one normalized row per provider request.

## Per-request fields

- Stage: shared outline, independent outline, chapter writing, or AI Judge.
- Provider, requested model identifier, and the model identifier as the available version label.
- SHA-256 of the exact prompt and generated output. Raw prompts, story text, and API keys are not copied into the telemetry table.
- Global Style snapshot SHA-256.
- Success/failure status, elapsed milliseconds, and a bounded error message.
- Input/output/total token counts when the provider response exposes usage metadata.

The provider adapters do not currently expose a reliable, normalized monetary charge for every service. Cost is therefore stored as unavailable (null) rather than estimated from stale price tables. Older benchmark runs remain readable; their detail table explains that per-request telemetry was not recorded at the time.

## Privacy and limitations

- The premise remains in the existing benchmark history table because it is the user's benchmark input; the telemetry table stores hashes, not raw prompts.
- Output hashes verify identity but cannot reconstruct the generated content. The result JSON continues to hold outputs for comparison and export.
- Model version is the requested model identifier because provider APIs do not consistently return an immutable build/version identifier.
- Usage may be unavailable for local providers, proxies, or providers that omit usage in their response.
- All records are local in the SQLite database and included in normal database backups.
