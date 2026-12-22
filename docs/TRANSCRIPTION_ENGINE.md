# Audio Transcription Engine

Story Factory supports two optional transcription paths for audio sources.

## Local CPU — Faster-Whisper

- Runs in a separate Python virtual environment under `engines/transcription/.venv`.
- The portable Story Factory environment and EXE do not receive Faster-Whisper, CTranslate2, or model dependencies.
- CPU + INT8 is the default; no discrete GPU is required.
- Supported local model choices in the UI: `base`, `small`, and `medium`.
- The model is downloaded by Faster-Whisper on first use and cached by its runtime.
- Local transcription does not upload audio to an external transcription service.

To install on Windows, close Story Factory, run `setup_transcription_local.bat` from the portable folder, and wait for the isolated environment to finish. Python 3.11 or 3.12 and the Python Launcher (`py`) are required. Reopen Story Factory and choose **Local CPU · Faster-Whisper**.

Suggested starting point on CPU: `small`. Use `base` for lower memory/faster runs or `medium` for potentially better quality at a higher CPU/time cost.

## Cloud — OpenAI Whisper API

- Uses the OpenAI API key configured in Story Factory.
- Uses `whisper-1` with verbose JSON response where segment data is available.
- The audio is uploaded to OpenAI; do not use this path for private material unless you accept that transfer.
- API upload limit enforced by this app: 25 MB per file.

## Source handling

- Audio originals are stored under `data/sources/<project_id>/` using SHA-256 content-addressed filenames.
- Transcripts are saved to the source library and can be edited before being attached to a manuscript.
- Transcription attempts retain engine, model, language, duration, processing time, status and error history.
- Backup/restore includes stored audio files and verifies their SHA-256 checksums.
- API credentials are not included in backups.

## Current limitations

- Audio files up to 250 MB can be imported. Cloud Whisper is limited to 25 MB; use Local CPU for larger files.
- Video containers are recognized by Source Manager but this release does not extract their audio track.
- The app does not install local transcription dependencies automatically. This keeps the base portable EXE small and avoids changing the user's Python environment.
