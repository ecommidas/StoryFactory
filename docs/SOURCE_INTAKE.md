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
