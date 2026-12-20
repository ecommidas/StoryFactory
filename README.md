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
3. The key is stored locally as plaintext in `data/gemini_api_key.txt`. Keep the data folder private.
4. Default model: `gemini-3.8-flash`. Override with `GEMINI_MODEL` if needed.

Gemini usage is subject to current quotas, pricing and Google terms. Check AI Studio usage before extended generation.

## Core Writer workflow
1. Create a project and describe the story premise.
2. Choose Inspired Creation or Adaptation.
3. Paste transcript / authorized source text in **Nguồn & phân tích**.
4. Analyze the source and generate a structured outline.
5. Write chapters one at a time. Chapters and continuity summaries are saved locally.
6. Export Full and generate a Short version (<10-minute target) from Full.

Inspired Creation extracts high-level craft principles only; it must not reproduce source-specific characters, scenes, dialogue or plot sequences. Adaptation requires the user to confirm ownership, permission, or verified public-domain status. A public audiobook URL is not automatically permission to reuse its transcript.

## Current limitations
Source ingestion currently accepts pasted text. URL fetching, audiobook transcription, TTS, video rendering and automated publishing are future modules. Short is currently text only; actual duration depends on TTS voice and speed.
