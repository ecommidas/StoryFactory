# Audio Production · TTS-Story integration

Story Factory integrates with TTS-Story through its local HTTP API. TTS-Story is a separate optional application; it is not copied into the Story Factory EXE and its large inference dependencies do not affect the portable writer/transcription runtime.

## 1. Install TTS-Story on Windows

1. Install Git for Windows if it is not already available.
2. Run `setup_tts_story.bat` from the Story Factory portable folder. It clones the upstream repository into `engines/tts-story` (ignored by Story Factory Git) and calls the upstream `setup.bat`.
3. The upstream setup uses Python 3.11 and creates its own `venv`; it does not use Story Factory's Python environment. Initial installation can take a long time and download large dependencies.
4. Start the service with `start_tts_story.bat`. Keep its default local service at `http://127.0.0.1:5000`.
4. In TTS-Story, open Settings → Engines and install/configure one TTS engine. Choose a CPU-capable engine if this computer has no supported NVIDIA GPU. Kokoro and Pocket-TTS are examples documented by the upstream project; model downloads and their licenses are separate.
5. Confirm that TTS-Story's local interface opens before connecting Story Factory.

TTS-Story upstream application code is Apache-2.0. This does not grant blanket commercial rights to third-party models, model weights, voice samples, cloned voices, or provider outputs. Review the exact engine/model card and service terms before use, especially for commercial publishing.

## 2. Connect Story Factory

Open the **Audio Production** tab:

- URL: `http://127.0.0.1:5000` for the default local Windows installation.
- If Network API access is enabled in TTS-Story, paste its API key. Story Factory can save it in Windows Credential Manager; it is never stored in the SQLite database or backup.
- Remote connections require HTTPS. Plain HTTP is allowed only for loopback addresses.
- Click **Kiểm tra kết nối**.

The adapter uses TTS-Story's documented API for generation, job status, library chunk metadata, restoring completed jobs to review, per-chunk and speaker-wide regeneration, FX preview/apply, chapter/Full Story rebuild, and audio downloads. The review flow uses `/api/library/<id>/chunks`, `/api/library/<id>/restore-review`, `/api/jobs/<id>/chunks`, `/api/jobs/<id>/review/regen`, `/api/jobs/<id>/review/preview-fx`, `/api/jobs/<id>/review/apply-fx`, and `/api/library/<id>/rebuild/chapter` or `/rebuild/full-story`. Speaker-wide regeneration is deliberately queued as sequential per-chunk requests so each chunk keeps its own text and delivery direction. The client stops on the first failed request and reports already queued chunks; it never retries automatically. TTS-Story's `/api/endpoints` and API reference are authoritative for the deployed version; update TTS-Story if an endpoint is unavailable.

## 3. Create an audiobook

1. Select a manuscript that has saved chapter content.
2. Review the combined script. Chapter headings are plain text so TTS-Story can detect sections; they are not speaker tags.
3. Add paired speaker tags where needed, for example:
   `[narrator]The road was empty.[/narrator]`
   `[alice]Are you sure?[/alice]`
4. Set the engine ID and voice assignment JSON. Example for one narrator:
   ```json
   {
     "default": {
       "voice": "af_bella",
       "lang_code": "a"
     }
   }
   ```
   For multiple speakers, add one assignment per exact tag name. Voice IDs and language codes depend on the selected engine; use the voices available in your TTS-Story installation.
5. Choose MP3/WAV/OGG, chapter splitting and optional Full Story output. Start with one representative chapter before generating a full book.

Story Factory submits a job once and stores the returned job ID. Use **Cập nhật trạng thái** to poll; do not press Generate again just because a job is still running. Once complete, download the full audio file and (when chapter splitting is enabled) a ZIP of chapter files into `data/audio_productions/`. For M4B, request packaging, refresh its progress, then download the completed `.m4b` file into the same local production folder.

## Privacy and cost

- Local TTS keeps synthesis on the TTS-Story host after the required model download.
- Cloud engines receive the text sent for synthesis and may charge per character, token, or audio duration.
- Voice cloning/reference samples require appropriate consent and rights.
- Story Factory's backup includes locally downloaded production audio and the job metadata, but not TTS-Story's own model cache, provider keys, voice library, or its separate project database. Back up TTS-Story's own data using its documented procedure as well.

## Current integration scope

- Story Factory → TTS-Story job submission and status polling.
- One or multiple speaker assignments via editable JSON.
- Chapter split / Full Story options.
- Download and playback of the returned full audio file.
- Request M4B packaging through the TTS-Story API.
- Per-chunk FX preview (non-destructive) and Apply FX (overwrites saved chunk audio) for Speed/Pitch.
- Speaker-wide regeneration with editable engine/voice assignment; each chunk's text and saved delivery direction are preserved.
- Speaker-wide Speed/Pitch FX application with explicit overwrite confirmation.
- Regeneration and FX are blocked while another regeneration is active; rebuild remains a separate step after repair.
- The upstream app remains responsible for voice auditions and voice libraries.


The setup/launcher scripts are copied into the Windows Portable artifact. The TTS-Story source checkout, Python virtual environment, model files and caches remain outside the Story Factory EXE and are not uploaded as part of the Story Factory artifact.
