# AI Usage Dashboard

The **AI Usage** tab aggregates local telemetry from story-generation records and benchmark attempts.

## Metrics
- Calls, successful calls, failed calls, and processing time.
- Provider-reported input, output, and total tokens.
- Usage-unavailable count, so missing provider metadata is visible rather than silently treated as zero.
- Breakdown by provider, model, and task/stage.

## Cost accuracy
The dashboard deliberately does not estimate monetary cost. Providers expose different usage and billing fields, and the current records do not provide a reliable, normalized billing amount for every provider. A missing cost is not a zero-cost request.

## Privacy
The dashboard reads local SQLite records only. Generation records retain hashes and telemetry, not raw prompts or generated story content. No analytics service is contacted.

## Scope and limitations
The first version is an all-history summary. Provider token metadata may be unavailable for some endpoints/models. Benchmark and story-generation calls are included; audio/TTS usage is not included because the TTS service does not currently provide normalized billing telemetry.
