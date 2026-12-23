# Source Intake

The source intake foundation is local-first.

## Supported inputs

- Text: `.txt`, `.md`, `.markdown`
- HTML exports: `.html`, `.htm` (scripts, styles, and SVG content are discarded)
- Subtitles: `.srt`, `.vtt` (sequence numbers and timestamps are removed)
- Documents: `.docx`, `.epub`, `.pdf`. DOCX extracts paragraphs, EPUB follows its reading spine, and PDF uses pypdf text extraction.
- Audio/video: common local formats are recognized and registered as media references; this layer does not claim to transcribe them.
- URLs: HTTP(S) references can be validated and recorded. The app does not fetch arbitrary URLs in this phase.

## Extraction limitations and safety

- Input files are limited to 5 MiB by default (audio has a separate 250 MiB limit).
- DOCX/EPUB archives are inspected without extracting to disk, capped at 2,000 members and 50 MiB uncompressed.
- PDF is capped at 1,000 pages. Encrypted PDFs that cannot be opened are rejected; scanned PDFs without a text layer require OCR before import.
- Extraction warnings are shown when formatting, images, tables, or page reading order may be lost.
- URL schemes other than HTTP(S), and URLs containing embedded credentials, are rejected.
- SHA-256 is calculated from original file bytes or URL string for duplicate tracking.
- Unsupported formats fail with a clear message.

## API

Use `inspect_source_file(filename, bytes)` for uploaded/local files and
`create_url_reference(url)` for URL metadata. A media result has an empty
`text` field until a dedicated transcription engine is connected.

## Provenance and usage rights

Each source can record its origin, author/rightsholder, rights status, supporting notes, and an explicit user confirmation with timestamp. Existing source records migrate safely to `unknown` and are never treated as authorized by default.

For an **Adaptation** project, attaching a source transcript/text to the manuscript is disabled until the user records one of: owned, licensed, or verified public domain, and explicitly confirms the permission statement. Pending, unknown, or prohibited sources remain available for reference/review but cannot be attached through the source manager. This is a user attestation and recordkeeping aid, not legal advice or independent verification of copyright status. Inspired Creation continues to allow high-level analysis while prohibiting reproduction of distinctive source expression.
