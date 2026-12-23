# Source Intake (Phase 1)

The source intake foundation is deliberately local-first.

## Supported inputs

- Text: `.txt`, `.md`, `.markdown`
- HTML exports: `.html`, `.htm` (scripts, styles, and SVG content are discarded)
- Subtitles: `.srt`, `.vtt` (sequence numbers and timestamps are removed)
- Audio/video: common local formats are recognized and registered as media references; this layer does not claim to transcribe them yet.
- URLs: HTTP(S) references can be validated and recorded as source references. The app does not fetch arbitrary URLs in this phase.

## Safety and limits

- Text/media file size is limited to 5 MiB by default.
- URL schemes other than HTTP(S), and URLs containing embedded credentials, are rejected.
- SHA-256 is calculated from the original file bytes or URL string for duplicate tracking.
- Unsupported formats fail with a clear message; PDF/DOCX extraction and audio transcription are future adapters.

## API

Use `inspect_source_file(filename, bytes)` for uploaded/local files and
`create_url_reference(url)` for URL metadata. A media result has an empty
`text` field until a dedicated transcription engine is connected.


## Provenance and usage rights

Each source can record its origin, author/rightsholder, rights status, supporting notes, and an explicit user confirmation with timestamp. Existing source records migrate safely to `unknown` and are never treated as authorized by default.

For an **Adaptation** project, attaching a source transcript/text to the manuscript is disabled until the user records one of: owned, licensed, or verified public domain, and explicitly confirms the permission statement. Pending, unknown, or prohibited sources remain available for reference/review but cannot be attached through the source manager. This is a user attestation and recordkeeping aid, not legal advice or independent verification of copyright status. Inspired Creation continues to allow high-level analysis while prohibiting reproduction of distinctive source expression.
