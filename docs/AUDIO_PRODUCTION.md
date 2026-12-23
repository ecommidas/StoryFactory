# Audio Production · TTS-Story integration

Story Factory integrates with TTS-Story through its local HTTP API. TTS-Story is a separate optional application; it is not copied into the Story Factory EXE and its large inference dependencies do not affect the portable writer/transcription runtime.

## 1. Install TTS-Story on Windows

1. Install Git for Windows if it is not already available.
2. Run `setup_tts_story.bat` from the Story Factory portable folder. It clones the upstream repository into `engines/tts-story` (ignored by Story Factory Git) and calls the upstream `setup.bat`.
3. The upstream setup uses Python 3.11 and creates its own `venv`; it does not use Story Factory's Python environment. Initial installation can take a long time and download large dependencies.
4. Start the service with `start_tts_story.bat`. Keep its default local service at `http://127.0.0.1:5000`.
5. In TTS-Story, open Settings → Engines and install/configure one TTS engine. Choose a CPU-capable engine if this computer has no supported NVIDIA GPU. Kokoro and Pocket-TTS are examples documented by the upstream project; model downloads and their licenses are separate.
6. Confirm that TTS-Story's local interface opens before connecting Story Factory.

TTS-Story upstream application code is Apache-2.0. This does not grant blanket commercial rights to third-party models, model weights, voice samples, cloned voices, or provider outputs. Review the exact engine/model card and service terms before use, especially for commercial publishing.

## 2. Connect Story Factory

Open the **Audio Production** tab:

- URL: `http://127.0.0.1:5000` for the default local Windows installation.
- If Network API access is enabled in TTS-Story, paste its API key. Story Factory can save it in Windows Credential Manager; it is never stored in the SQLite database or backup.
- Remote connections require HTTPS. Plain HTTP is allowed only for loopback addresses.
- Click **Kiểm tra kết nối**.

The adapter uses TTS-Story's documented API for generation, job status, library chunk metadata, restoring completed jobs to review, per-chunk and speaker-wide regeneration, FX preview/apply, chapter/Full Story rebuild, and audio downloads. The review flow uses `/api/library/<id>/chunks`, `/api/library/<id>/restore-review`, `/api/jobs/<id>/chunks`, `/api/jobs/<id>/review/regen`, `/api/jobs/<id>/review/preview-fx`, `/api/jobs/<id>/review/apply-fx`, and `/api/library/<id>/rebuild/chapter` or `/rebuild/full-story`. Speaker-wide regeneration is deliberately queued as sequential per-chunk requests so each chunk keeps its own text and delivery direction. The client stops on the first failed request and reports already queued chunks; it never retries automatically.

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
5. Choose MP3/WAV/OGG, chapter splitting and optional Full Story output. Start with one representative chapter before generating a full book.

Story Factory submits a job once and stores the returned job ID. Use **Cập nhật trạng thái** to poll; do not press Generate again just because a job is still running. Once complete, download the full audio file and (when chapter splitting is enabled) a ZIP of chapter files into `data/audio_productions/`. For M4B, request packaging, refresh its progress, then download the completed file.

## 4. Audio Quality Control

The base Portable build uses Python's standard library only. WAV files receive PCM header and digital-silence checks. Compressed MP3/M4A/OGG files receive metadata and decoded waveform analysis when FFmpeg is installed separately and available on PATH:

- Install a trusted FFmpeg build and ensure both `ffprobe.exe` and `ffmpeg.exe` are on PATH.
- Reopen Story Factory after changing PATH.
- QC then reports codec, duration, sample rate, channels, decode failures, digital silence, long silence (2 seconds or more), mean level and peak/clipping risk.
- Without FFmpeg, QC clearly reports that compressed waveform analysis was skipped; the Portable EXE does not bundle FFmpeg or add its size/license obligations.
- QC never edits or normalizes source audio. A warning is a review prompt, not an automatic failure. It does not assess pronunciation, emotion, voice naturalness or story performance.

## 5. Optional real-engine E2E test

This test is deliberately opt-in: normal CI does not need a running TTS server, model weights, API key or paid provider. Configure the following environment variables in a machine with a working TTS-Story service and a test engine:

- `STORYFACTORY_TTS_E2E=1`
- `STORYFACTORY_TTS_E2E_URL=http://127.0.0.1:5000`
- `STORYFACTORY_TTS_E2E_ENGINE=<installed-engine-id>`
- `STORYFACTORY_TTS_E2E_VOICES={"narrator":{"voice":"<installed-voice-id>"}}`
- Optional: `STORYFACTORY_TTS_E2E_API_KEY`, `STORYFACTORY_TTS_E2E_TIMEOUT=300`

Run `pytest -q tests/test_tts_story_e2e.py -s`. It submits one short original passage, polls the returned job, downloads the MP3 and runs the available QC. It never resubmits automatically. Keep API keys out of command history and source control. Live synthesis is not part of the standard GitHub Actions build unless the owner deliberately configures a dedicated service and secrets.

## Privacy and cost

- Local TTS keeps synthesis on the TTS-Story host after the required model download.
- Cloud engines receive the text sent for synthesis and may charge per character, token, or audio duration.
- Voice cloning/reference samples require appropriate consent and rights.
- Story Factory's backup includes locally downloaded production audio and job metadata, but not TTS-Story's model cache, provider keys, voice library or separate project database.

## Current integration scope

- Story Factory → TTS-Story job submission and status polling.
- Multi-speaker voice assignments, chapter splitting and Full Story output.
- Full audio, chapter ZIP and M4B download workflows.
- Per-chunk FX preview/apply and speaker-wide regeneration/FX.
- Deterministic WAV QC plus optional FFmpeg-based compressed-audio metadata and waveform QC.
- Live-engine E2E test harness (opt-in; must be run against an actually configured engine).
