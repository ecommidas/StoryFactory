"""Optional audio transcription adapters; heavy local dependencies stay out of the base app."""
from __future__ import annotations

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
                 compute_type: str = "int8", cpu_threads: int | None = None):
        self.model_id = model_id
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads

    def transcribe(self, audio_path: str | Path, language: str | None = None) -> TranscriptionResult:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionError(
                "Chưa cài faster-whisper. Đây là engine tùy chọn; hãy cài trong môi trường riêng."
            ) from exc
        try:
            import faster_whisper
            kwargs = {"device": self.device, "compute_type": self.compute_type}
            if self.cpu_threads:
                kwargs["cpu_threads"] = int(self.cpu_threads)
            model = WhisperModel(self.model_id, **kwargs)
            segments_iter, info = model.transcribe(
                str(audio_path), language=language or None, beam_size=5,
                vad_filter=True, condition_on_previous_text=True
            )
            segments = []
            texts = []
            for segment in segments_iter:
                value = (segment.text or "").strip()
                if value:
                    texts.append(value)
                    segments.append({
                        "start": round(float(segment.start), 3),
                        "end": round(float(segment.end), 3),
                        "text": value,
                    })
            transcript = "\n".join(texts).strip()
            if not transcript:
                raise TranscriptionError("Không nhận diện được lời nói trong file audio.")
            return TranscriptionResult(
                text=transcript,
                language=str(getattr(info, "language", "") or ""),
                duration_seconds=float(getattr(info, "duration", 0.0) or 0.0),
                segments=segments,
                engine_id=self.engine_id,
                model_id=self.model_id,
                engine_version=str(getattr(faster_whisper, "__version__", "") or ""),
            )
        except TranscriptionError:
            raise
        except Exception as exc:
            raise TranscriptionError(f"Local transcription thất bại: {exc}") from exc


class OpenAIWhisperAdapter:
    engine_id = "openai"
    model_id = "whisper-1"

    def __init__(self, api_key: str):
        if not api_key or not api_key.strip():
            raise ValueError("Cần OpenAI API key để dùng cloud transcription.")
        self.api_key = api_key.strip()

    def transcribe(self, audio_path: str | Path, language: str | None = None) -> TranscriptionResult:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise TranscriptionError("Chưa cài OpenAI SDK.") from exc
        try:
            client = OpenAI(api_key=self.api_key)
            with Path(audio_path).open("rb") as audio_file:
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
