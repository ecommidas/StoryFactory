import sys
import types

import pytest

from storyfactory import core
from storyfactory.media_storage import store_audio_file, resolve_media_path, delete_media_file
from storyfactory.transcription import FasterWhisperAdapter, OpenAIWhisperAdapter, TranscriptionError


def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "data" / "storyfactory.sqlite3")
    monkeypatch.setattr(core, "STYLE_PATH", tmp_path / "style.md")
    core.STYLE_PATH.write_text("Style", encoding="utf-8")
    project = core.create_project("Audio", "Drama", "Premise")
    return project


def test_audio_storage_is_content_addressed_and_path_safe(tmp_path):
    payload = b"fake audio payload"
    relative = store_audio_file(tmp_path / "data", 1, r"C:\\uploads\\voice.mp3", payload)
    assert relative.startswith("sources/1/")
    assert resolve_media_path(tmp_path / "data", relative).read_bytes() == payload
    assert store_audio_file(tmp_path / "data", 1, "voice.mp3", payload) == relative
    with pytest.raises(ValueError, match="không hợp lệ"):
        resolve_media_path(tmp_path / "data", "../outside.mp3")
    assert delete_media_file(tmp_path / "data", relative) is True
    assert not resolve_media_path(tmp_path / "data", relative).exists()


def test_audio_storage_rejects_unsupported_or_oversized_files(tmp_path):
    with pytest.raises(ValueError, match="định dạng"):
        store_audio_file(tmp_path, 1, "story.txt", b"abc")
    with pytest.raises(ValueError, match="vượt giới hạn"):
        store_audio_file(tmp_path, 1, "voice.mp3", b"12345", max_bytes=4)


def test_transcription_records_keep_success_and_error_history(tmp_path, monkeypatch):
    project = _db(tmp_path, monkeypatch)
    source_id, created = core.add_source_document(project, {
        "name": "voice.mp3", "kind": "audio", "sha256": "a" * 64,
        "byte_size": 12, "media_path": "sources/1/voice.mp3",
    })
    assert created
    record_id = core.create_transcription_record(source_id, "faster-whisper", "small", "vi")

    class Result:
        def to_dict(self):
            return {
                "text": "Xin chào thế giới", "language": "vi", "duration_seconds": 4.2,
                "segments": [{"start": 0, "end": 4.2, "text": "Xin chào thế giới"}],
                "engine_version": "test",
            }

    saved = core.finish_transcription_record(record_id, Result(), 900)
    assert saved["status"] == "success"
    assert saved["transcript_text"] == "Xin chào thế giới"
    assert saved["language"] == "vi"
    assert saved["processing_ms"] == 900

    failed_id = core.create_transcription_record(source_id, "faster-whisper", "medium", "vi")
    failed = core.fail_transcription_record(failed_id, "model unavailable", 50)
    assert failed["status"] == "error"
    assert failed["error_message"] == "model unavailable"
    assert [r["id"] for r in core.list_transcription_records(source_id)] == [failed_id, record_id]


def test_faster_whisper_adapter_uses_cpu_int8_and_returns_segments(monkeypatch, tmp_path):
    captured = {}

    class Segment:
        start, end, text = 0.0, 1.5, "Xin chào"

    class Info:
        language, duration = "vi", 1.5

    class Model:
        def __init__(self, model_id, **kwargs):
            captured["model"] = model_id
            captured.update(kwargs)

        def transcribe(self, path, **kwargs):
            captured["transcribe"] = kwargs
            return iter([Segment()]), Info()

    fake = types.ModuleType("faster_whisper")
    fake.WhisperModel = Model
    fake.__version__ = "test-version"
    monkeypatch.setitem(sys.modules, "faster_whisper", fake)
    audio = tmp_path / "voice.mp3"
    audio.write_bytes(b"audio")
    result = FasterWhisperAdapter("small", device="cpu", compute_type="int8").transcribe(audio, "vi")
    assert captured["model"] == "small"
    assert captured["device"] == "cpu" and captured["compute_type"] == "int8"
    assert captured["transcribe"]["vad_filter"] is True
    assert result.text == "Xin chào"
    assert result.segments[0]["start"] == 0.0
    assert result.engine_version == "test-version"


def test_openai_adapter_uses_whisper_verbose_json(monkeypatch, tmp_path):
    captured = {}

    class Response:
        text = "Hello world"
        language = "en"
        duration = 2.0
        segments = [{"start": 0, "end": 2, "text": "Hello world"}]

    class Transcriptions:
        def create(self, **kwargs):
            captured.update(kwargs)
            assert kwargs["file"].read() == b"audio"
            return Response()

    class Client:
        def __init__(self, api_key):
            captured["api_key"] = api_key
            self.audio = types.SimpleNamespace(transcriptions=Transcriptions())

    fake = types.ModuleType("openai")
    fake.OpenAI = Client
    monkeypatch.setitem(sys.modules, "openai", fake)
    audio = tmp_path / "voice.mp3"
    audio.write_bytes(b"audio")
    result = OpenAIWhisperAdapter("secret").transcribe(audio, "en")
    assert captured["model"] == "whisper-1"
    assert captured["response_format"] == "verbose_json"
    assert captured["api_key"] == "secret"
    assert result.text == "Hello world"
    assert result.segments[0]["end"] == 2.0


def test_local_adapter_reports_missing_optional_dependency(monkeypatch, tmp_path):
    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)
    # Force the import to fail even if the test environment happens to have the package.
    import builtins
    original_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name == "faster_whisper":
            raise ImportError("not installed")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    audio = tmp_path / "voice.mp3"
    audio.write_bytes(b"audio")
    with pytest.raises(TranscriptionError, match="Chưa cài faster-whisper"):
        FasterWhisperAdapter().transcribe(audio)
