# Story generation provenance and telemetry

Each AI request made by the Story Factory writing pipeline (source analysis, Story Blueprint, outline, chapter writing, chapter summary, and Short-version creation) creates a local generation record.

## Recorded fields
- Task type, provider ID, requested model ID, and provider-reported model identifier/version when available (otherwise the requested model ID is retained).
- SHA-256 hashes of the exact prompt and returned output; Global Style snapshot hash supplied by the project context.
- Success/failure, elapsed milliseconds, and bounded error details.
- Input/output/total token usage when exposed by the provider; monetary cost remains null unless a provider adapter can supply a reliable value.
- Project, story and chapter association where applicable.

## Privacy and compatibility
- Raw prompts, generated text, API keys and provider response bodies are not copied into generation telemetry.
- Story content remains in its existing story/chapter records; output hashes provide integrity/provenance, not reconstruction.
- Existing generation_records are upgraded additively (schema v9). Historical rows retain empty output hashes and null usage/cost.
- Telemetry is best-effort: a local database write failure must not interrupt generation.
- Requested model ID is used as a fallback version label when the provider does not return a distinct model identifier.
