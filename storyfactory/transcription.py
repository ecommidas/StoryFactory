"""Transcription adapters. Local inference runs in an isolated optional Python environment."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class TranscriptionResult:
    text: str
    language: str = ""
    duration_seconds: float = 0.0
    segments: list[dict[str, Any]] | None = None
    engine_id: str = ""
    model_id: str = ""
    engine_version: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TranscriptionError(RuntimeError):
    pass


class FasterWhisperAdapter:
    engine_id = "faster-whisper"

    def __init__(self, model_id: str = "small", device: str = "cpu",
                 compute_type: str = "int8", cpu_threads: int | None = None,
                 python_executable: str | Path | None = None,
                 runner_path: str | Path | None = None, timeout_seconds: int = 21600):
        self.model_id = model_id
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        app_root = Path(os.environ.get("STORY_FACTORY_HOME", Path(__file__).resolve().parents[1]))
        engine_root = app_root / "engines" / "transcription"
        if python_executable is None:
            python_executable = engine_root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        self.python_executable = Path(python_executable)
        self.runner_path = Path(runner_path) if runner_path else engine_root / "runner.py"
        self.timeout_seconds = int(timeout_seconds)

    def transcribe(self, audio_path: str | Path, language: str | None = None) -> TranscriptionResult:
        if not self.python_executable.is_file():
            raise TranscriptionError(
                "Chưa cài Local Transcription Engine. Chạy file setup_transcription_local.bat "
                "trong thư mục StoryFactory để cài engine riêng; ứng dụng chính không bị thay đổi."
            )
        if not self.runner_path.is_file():
            raise TranscriptionError("Không tìm thấy runner của Local Transcription Engine.")
        payload = {
            "audio_path": str(Path(audio_path).resolve()),
            "model_id": self.model_id,
            "language": language or "",
            "device": self.device,
            "compute_type": self.compute_type,
            "cpu_threads": self.cpu_threads or max(1, (os.cpu_count() or 2) - 1),
        }
        try:
            completed = subprocess.run(
                [str(self.python_executable), str(self.runner_path)],
                input=json.dumps(payload, ensure_ascii=False),
                capture_output=True, text=True, encoding="utf-8",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                timeout=self.timeout_seconds, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise TranscriptionError("Local transcription vượt quá thời gian chờ; có thể thử model nhỏ hơn.") from exc
        except OSError as exc:
            raise TranscriptionError(f"Không chạy được Local Transcription Engine: {exc}") from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "Engine process failed").strip()[-1500:]
            raise TranscriptionError(f"Local transcription thất bại: {detail}")
        try:
            envelope = json.loads(completed.stdout)
            if not envelope.get("ok"):
                raise TranscriptionError(str(envelope.get("error") or "Local transcription thất bại."))
            result = envelope["result"]
            if not isinstance(result, dict) or not str(result.get("text", "")).strip():
                raise TranscriptionError("Không nhận diện được lời nói trong file audio.")
            return TranscriptionResult(
                text=str(result["text"]).strip(),
                language=str(result.get("language", "")),
                duration_seconds=float(result.get("duration_seconds", 0) or 0),
                segments=result.get("segments") or [],
                engine_id=self.engine_id,
                model_id=self.model_id,
                engine_version=str(result.get("engine_version", "")),
            )
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise TranscriptionError("Local engine trả về dữ liệu không hợp lệ.") from exc


class OpenAIWhisperAdapter:
    engine_id = "openai"
    model_id = "whisper-1"
    max_upload_bytes = 25 * 1024 * 1024

    def __init__(self, api_key: str):
        if not api_key or not api_key.strip():
            raise ValueError("Cần OpenAI API key để dùng cloud transcription.")
        self.api_key = api_key.strip()

    def transcribe(self, audio_path: str | Path, language: str | None = None) -> TranscriptionResult:
        path = Path(audio_path)
        if path.stat().st_size > self.max_upload_bytes:
            raise TranscriptionError("OpenAI Whisper giới hạn file audio 25 MB. Hãy dùng Local CPU hoặc tách file.")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise TranscriptionError("Chưa cài OpenAI SDK.") from exc
        try:
            client = OpenAI(api_key=self.api_key)
            with path.open("rb") as audio_file:
                kwargs = {"model": self.model_id, "file": audio_file, "response_format": "verbose_json"}
                if language:
                    kwargs["language"] = language
                response = client.audio.transcriptions.create(**kwargs)
            raw_segments = getattr(response, "segments", None) or []
            segments = []
            for item in raw_segments:
                if isinstance(item, dict):
                    segments.append({
                        "start": float(item.get("start", 0.0)),
                        "end": float(item.get("end", 0.0)),
                        "text": str(item.get("text", "")).strip(),
                    })
                elif hasattr(item, "text"):
                    segments.append({
                        "start": float(getattr(item, "start", 0.0)),
                        "end": float(getattr(item, "end", 0.0)),
                        "text": str(getattr(item, "text", "")).strip(),
                    })
            text = str(getattr(response, "text", "") or "").strip()
            if not text:
                raise TranscriptionError("Cloud transcription không trả về nội dung.")
            return TranscriptionResult(
                text=text,
                language=str(getattr(response, "language", "") or language or ""),
                duration_seconds=float(getattr(response, "duration", 0.0) or 0.0),
                segments=segments,
                engine_id=self.engine_id,
                model_id=self.model_id,
                engine_version="openai-python",
            )
        except TranscriptionError:
            raise
        except Exception as exc:
            raise TranscriptionError(f"OpenAI transcription thất bại: {exc}") from exc
