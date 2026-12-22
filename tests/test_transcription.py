import json
import types

import pytest

from storyfactory import core
from storyfactory.media_storage import store_audio_file, resolve_media_path, delete_media_file
from storyfactory.transcription import FasterWhisperAdapter, OpenAIWhisperAdapter, TranscriptionError


def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "data" / "storyfactory.sqlite3")
    monkeypatch.setattr(core, "STYLE_PATH", tmp_path / "style.md")
    core.STYLE_PATH.write_text("Style", encoding="utf-8")
    return core.create_project("Audio", "Drama", "Premise")


def test_audio_storage_is_content_addressed_and_path_safe(tmp_path):
    payload = b"fake audio payload"
    relative = store_audio_file(tmp_path / "data", 1, r"C:\\uploads\\voice.mp3", payload)
    assert relative.startswith("sources/1/")
    assert resolve_media_path(tmp_path / "data", relative).read_bytes() == payload
    assert store_audio_file(tmp_path / "data", 1, "voice.mp3", payload) == relative
    with pytest.raises(ValueError, match="không hợp lệ"):
        resolve_media_path(tmp_path / "data", "../outside.mp3")
    assert delete_media_file(tmp_path / "data", relative) is True
    with pytest.raises(FileNotFoundError):
        resolve_media_path(tmp_path / "data", relative)


def test_audio_storage_rejects_unsupported_or_oversized_files(tmp_path):
    with pytest.raises(ValueError, match="Định dạng"):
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
    assert core.delete_source_document(source_id) is True
    assert core.list_transcription_records(source_id) == []


def test_faster_whisper_adapter_invokes_isolated_runner(tmp_path, monkeypatch):
    python_exe = tmp_path / ".venv" / "Scripts" / "python.exe"
    python_exe.parent.mkdir(parents=True)
    python_exe.write_bytes(b"test executable marker")
    runner = tmp_path / "runner.py"
    runner.write_text("# runner", encoding="utf-8")
    audio = tmp_path / "voice.mp3"
    audio.write_bytes(b"audio")
    payload = {
        "text": "Xin chào", "language": "vi", "duration_seconds": 1.5,
        "segments": [{"start": 0, "end": 1.5, "text": "Xin chào"}],
        "engine_version": "test-version",
    }
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["input"] = json.loads(kwargs["input"])
        return types.SimpleNamespace(
            returncode=0, stdout=json.dumps({"ok": True, "result": payload}), stderr="")

    monkeypatch.setattr("storyfactory.transcription.subprocess.run", fake_run)
    result = FasterWhisperAdapter(
        "small", python_executable=python_exe, runner_path=runner).transcribe(audio, "vi")
    assert captured["input"]["model_id"] == "small"
    assert captured["input"]["device"] == "cpu"
    assert captured["input"]["compute_type"] == "int8"
    assert captured["input"]["language"] == "vi"
    assert result.text == "Xin chào"
    assert result.engine_version == "test-version"


def test_faster_whisper_adapter_reports_missing_optional_environment(tmp_path):
    runner = tmp_path / "runner.py"
    runner.write_text("# runner", encoding="utf-8")
    with pytest.raises(TranscriptionError, match="Chưa cài Local Transcription Engine"):
        FasterWhisperAdapter(
            python_executable=tmp_path / "missing-python.exe", runner_path=runner
        ).transcribe(tmp_path / "voice.mp3")


def test_faster_whisper_adapter_reports_child_process_error(tmp_path, monkeypatch):
    python_exe = tmp_path / "python.exe"
    python_exe.write_bytes(b"python")
    runner = tmp_path / "runner.py"
    runner.write_text("# runner", encoding="utf-8")
    monkeypatch.setattr(
        "storyfactory.transcription.subprocess.run",
        lambda *a, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="model download failed"))
    with pytest.raises(TranscriptionError, match="model download failed"):
        FasterWhisperAdapter(
            python_executable=python_exe, runner_path=runner
        ).transcribe(tmp_path / "voice.mp3")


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
    monkeypatch.setitem(__import__("sys").modules, "openai", fake)
    audio = tmp_path / "voice.mp3"
    audio.write_bytes(b"audio")
    result = OpenAIWhisperAdapter("secret").transcribe(audio, "en")
    assert captured["model"] == "whisper-1"
    assert captured["response_format"] == "verbose_json"
    assert captured["api_key"] == "secret"
    assert result.text == "Hello world"
    assert result.segments[0]["end"] == 2.0


def test_openai_adapter_rejects_files_over_api_limit(tmp_path):
    audio = tmp_path / "large.mp3"
    with audio.open("wb") as handle:
        handle.truncate(OpenAIWhisperAdapter.max_upload_bytes + 1)
    with pytest.raises(TranscriptionError, match="25 MB"):
        OpenAIWhisperAdapter("secret").transcribe(audio)



def test_openai_adapter_enforces_25mb_limit_before_network_call(tmp_path, monkeypatch):
    audio = tmp_path / "large.mp3"
    with audio.open("wb") as handle:
        handle.truncate(OpenAIWhisperAdapter.max_upload_bytes + 1)
    def should_not_import(name, *args, **kwargs):
        if name == "openai":
            raise AssertionError("API should not be called for oversized file")
        return __import__(name, *args, **kwargs)
    import builtins
    monkeypatch.setattr(builtins, "__import__", should_not_import)
    with pytest.raises(TranscriptionError, match="25 MB"):
        OpenAIWhisperAdapter("secret").transcribe(audio)
