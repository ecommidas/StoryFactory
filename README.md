# Story Factory

Local-first Vietnamese AI story production app. The first milestone is Core Writer: source analysis, outline generation, chapter-by-chapter writing, and a condensed Short version from the Full story.

## Download and run
1. Open Actions and select the latest successful Build Windows Portable run.
2. Download `StoryFactory-Windows-Portable` and extract the ZIP.
3. Run `StoryFactory.exe`. It opens the local app in your browser.
4. Keep the extracted folder together. Data is stored in `data/storyfactory.sqlite3`.

## Gemini setup
1. Create an API key at https://aistudio.google.com/apikey
2. Paste it into **Gemini API Key** in the app sidebar and click **Lưu API Key**.
3. The key is stored in the Windows OS credential store. Existing plaintext keys from older versions remain readable for migration; save the key again in the app to move it to protected storage.
4. Default model: `gemini-3.8-flash`. Override with `GEMINI_MODEL` if needed.

Gemini usage is subject to current quotas, pricing and Google terms. Check AI Studio usage before extended generation.

## Core Writer workflow
1. Create a project and describe the story premise.
2. Choose Inspired Creation or Adaptation.
3. Import TXT, Markdown, HTML, subtitle, DOCX, EPUB or PDF sources in **Nguồn & phân tích**, or add a URL as a reference.
4. Review extraction warnings, analyze the source and generate a structured outline.
5. Write chapters one at a time. Chapters and continuity summaries are saved locally.
6. Export Full and generate a Short version (<10-minute target) from Full.

Inspired Creation extracts high-level craft principles only; it must not reproduce source-specific characters, scenes, dialogue or plot sequences. Adaptation requires the user to confirm ownership, permission, or verified public-domain status. A public audiobook URL is not automatically permission to reuse its transcript.

## Current limitations
PDFs must contain a text layer; scanned PDFs need OCR before import. DOCX/EPUB/PDF extraction preserves text, not original layout, images, or all tables. URL entries are references only and are not fetched automatically. Audio/video transcription requires the optional transcription engine. TTS audio production is integrated through a separately installed TTS-Story service; video rendering and automated publishing remain future modules. Short is currently a text version; actual duration depends on TTS voice and speed.

## AI usage
The **AI Usage** tab summarizes locally stored generation and benchmark calls by provider/model/task, including provider-reported tokens, success/errors and processing time. It does not invent cost estimates when billing metadata is unavailable. See [AI Usage Dashboard](docs/AI_USAGE_DASHBOARD.md).

## Integration foundation (in progress)
The development branch adds isolated optional engine install locations. StoryForge and StoryCraft Agent are not bundled into the base portable EXE; TTS-Story is integrated through its separate installation. This avoids Python dependency conflicts and keeps large TTS model weights out of the download.

See:
- [Repository audit](docs/AUDIT_2026-12-22.md)
- [Target architecture](docs/ARCHITECTURE.md)
- [Integration plan](docs/INTEGRATION_PLAN.md)
- [Source intake and extraction](docs/SOURCE_INTAKE.md)
- [Benchmark provenance and telemetry](docs/BENCHMARK_PROVENANCE.md)

The development branch is `feat/modular-integration-foundation`. Windows Actions builds are triggered for feature branches so integration work can be tested before merging to `main`.
