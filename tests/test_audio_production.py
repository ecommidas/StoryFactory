import json
import types

import pytest
import requests

from storyfactory import core
from storyfactory.audio_production import (
    AudioProductionError, TTSStoryClient, format_manuscript, validate_tts_url,
)


def test_tts_url_requires_https_for_remote_hosts():
    assert validate_tts_url("http://127.0.0.1:5000/") == "http://127.0.0.1:5000"
    assert validate_tts_url("http://localhost:5000") == "http://localhost:5000"
    assert validate_tts_url("https://tts.example.com/") == "https://tts.example.com"
    with pytest.raises(ValueError, match="HTTPS"):
        validate_tts_url("http://tts.example.com")
    with pytest.raises(ValueError, match="đăng nhập"):
        validate_tts_url("https://user:pass@tts.example.com")


def test_format_manuscript_keeps_chapter_boundaries_and_skips_empty():
    result = format_manuscript([
        {"chapter_number": 1, "title": "Mở đầu", "content": "Nội dung chương một."},
        {"chapter_number": 2, "title": "Tiếp nối", "content": ""},
        {"chapter_number": 3, "title": "Cao trào", "content": "Nội dung chương ba."},
    ], "Truyện thử")
    assert result.startswith("Truyện thử")
    assert "Chapter 1: Mở đầu" in result
    assert "Chapter 3: Cao trào" in result
    assert "Nội dung chương ba." in result
    assert "Chapter 2" not in result


def test_tts_client_adds_api_key_and_queues_multispeaker_job(monkeypatch):
    captured = {}

    class Response:
        status_code = 200
        def raise_for_status(self):
            return None

        def json(self):
            return {"job_id": "job_123", "status": "queued"}

    class Session:
        def __init__(self):
            self.headers = {}

        def request(self, method, url, **kwargs):
            captured.update({"method": method, "url": url, "kwargs": kwargs, "headers": self.headers})
            return Response()

    client = TTSStoryClient("http://127.0.0.1:5000", "secret")
    session_headers = dict(client.session.headers)
    client.session = Session()
    client.session.headers.update(session_headers)
    result = client.generate(
        "[narrator]Hello[/narrator][alice]Hi[/alice]",
        "kokoro",
        {
            "narrator": {"voice": "af_bella", "lang_code": "a"},
            "alice": {"voice": "af_sarah", "lang_code": "a"},
        },
        output_format="mp3",
    )
    assert result["job_id"] == "job_123"
    assert captured["method"] == "POST"
    assert captured["url"].endswith("/api/generate")
    assert captured["headers"]["X-TTS-Story-API-Key"] == "secret"
    payload = captured["kwargs"]["json"]
    assert payload["tts_engine"] == "kokoro"
    assert payload["voice_assignments"]["alice"]["voice"] == "af_sarah"
    assert payload["split_by_chapter"] is True
    assert payload["generate_full_story"] is True


def test_tts_client_rejects_missing_job_id_without_retry(monkeypatch):
    class Response:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return {"success": True}
    class Session:
        headers = {}
        def request(self, *args, **kwargs):
            return Response()
    client = TTSStoryClient()
    client.session = Session()
    with pytest.raises(AudioProductionError, match="job_id"):
        client.generate("Hello", "kokoro", {"default": {"voice": "af_bella"}})


def test_tts_client_rejects_unsafe_job_ids():
    client = TTSStoryClient()
    with pytest.raises(ValueError, match="job ID"):
        client.job_details("../secret")
    with pytest.raises(ValueError, match="job ID"):
        client.download("a/b", "audio.mp3")


def test_tts_client_download_is_atomic_and_rejects_empty_payload(tmp_path):
    class Response:
        def __init__(self, chunks):
            self.chunks = chunks
            self.closed = False
            self.headers = {"Content-Type": "audio/mpeg"}
        def raise_for_status(self):
            return None
        def iter_content(self, chunk_size):
            return iter(self.chunks)
        def close(self):
            self.closed = True
    client = TTSStoryClient()
    good = Response([b"audio", b"bytes"])
    client._request = lambda *args, **kwargs: good
    target = tmp_path / "book.mp3"
    assert client.download("job-1", target) == target
    assert target.read_bytes() == b"audiobytes"
    assert good.closed
    empty = Response([b""])
    client._request = lambda *args, **kwargs: empty
    with pytest.raises(AudioProductionError, match="rỗng"):
        client.download("job-2", target)
    assert target.read_bytes() == b"audiobytes"
    assert not target.with_name(target.name + ".download-tmp").exists()


def test_audio_production_records_are_project_scoped_and_updateable(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "data" / "storyfactory.sqlite3")
    monkeypatch.setattr(core, "STYLE_PATH", tmp_path / "style.md")
    core.STYLE_PATH.write_text("Style", encoding="utf-8")
    project_id = core.create_project("Audio", "Fantasy", "Premise")
    story_id = core.create_story(project_id, "Book", "inspired")
    record_id = core.create_audio_production(
        story_id, "tts-story", "http://127.0.0.1:5000", "job-1",
        metadata={"voice_count": 2})
    assert core.update_audio_production(
        record_id, status="completed", output_path="audio_productions/book.mp3")
    rows = core.list_audio_productions(story_id)
    assert rows[0]["status"] == "completed"
    assert rows[0]["job_id"] == "job-1"
    assert rows[0]["output_path"].endswith(".mp3")
    assert json.loads(rows[0]["metadata_json"])["voice_count"] == 2
    with pytest.raises(ValueError, match="Trạng thái"):
        core.update_audio_production(record_id, status="unknown")



def test_tts_client_blocks_redirects_to_protect_api_key():
    class Response:
        status_code = 302
        def raise_for_status(self):
            return None
    class Session:
        headers = {"X-TTS-Story-API-Key": "secret"}
        def request(self, *args, **kwargs):
            assert kwargs["allow_redirects"] is False
            return Response()
    client = TTSStoryClient()
    client.session = Session()
    with pytest.raises(AudioProductionError, match="redirect"):
        client.status()


@pytest.mark.parametrize(
    ("method_name", "endpoint", "content_type", "filename"),
    [
        ("download_chapters_zip", "/api/download/job-zip/zip", "application/zip", "chapters.zip"),
        ("download_m4b", "/api/download/job-m4b/m4b", "audio/mp4", "book.m4b"),
    ],
)
def test_chapter_zip_and_m4b_downloads_are_atomic(
    tmp_path, method_name, endpoint, content_type, filename
):
    captured = {}

    class Response:
        status_code = 200
        headers = {"Content-Type": content_type}

        def raise_for_status(self):
            return None

        def iter_content(self, chunk_size):
            return iter([b"audio-", b"payload"])

        def close(self):
            captured["closed"] = True

    client = TTSStoryClient()
    def fake_request(method, path, **kwargs):
        captured.update({"method": method, "path": path, "kwargs": kwargs})
        return Response()

    client._request = fake_request
    destination = tmp_path / filename
    result = getattr(client, method_name)(
        "job-zip" if method_name == "download_chapters_zip" else "job-m4b",
        destination,
    )
    assert result == destination
    assert destination.read_bytes() == b"audio-payload"
    assert captured["method"] == "GET"
    assert captured["path"] == endpoint
    assert captured["kwargs"]["stream"] is True
    assert captured["closed"] is True


def test_binary_download_rejects_wrong_content_type_and_preserves_existing_file(tmp_path):
    class Response:
        status_code = 200
        headers = {"Content-Type": "text/html"}
        closed = False

        def close(self):
            self.closed = True

    response = Response()
    client = TTSStoryClient()
    client._request = lambda *args, **kwargs: response
    target = tmp_path / "book.m4b"
    target.write_bytes(b"existing")
    with pytest.raises(AudioProductionError, match="định dạng"):
        client.download_m4b("job-1", target)
    assert target.read_bytes() == b"existing"
    assert response.closed


def test_chunk_review_client_uses_documented_endpoints_and_payloads():
    client = TTSStoryClient()
    calls = []

    class Response:
        def __init__(self, payload):
            self.payload = payload
        def json(self):
            return self.payload

    def fake_request(method, path, **kwargs):
        calls.append((method, path, kwargs))
        if path.endswith("/review/regen"):
            return Response({"success": True})
        if path.endswith("/restore-review"):
            return Response({"success": True, "chunk_count": 2})
        if path.endswith("/rebuild/chapter"):
            return Response({"success": True, "chapter": {"relative_path": "chapter-1.mp3"}})
        if path.endswith("/rebuild/full-story"):
            return Response({"success": True, "full_story": {"relative_path": "full_story.mp3"}})
        return Response({"success": True, "chunks": [{"id": "1-0-0"}], "regen_tasks": {}})

    client._request = fake_request
    assert client.library_chunks("job-1")["success"]
    assert client.restore_library_review("job-1")["chunk_count"] == 2
    assert client.review_chunks("job-1")["chunks"][0]["id"] == "1-0-0"
    assert client.regenerate_chunk(
        "job-1", "1-0-0", "Corrected line",
        delivery_instruction="Speak softly")["success"]
    assert client.rebuild_chapter("job-1", 1)["success"]
    assert client.rebuild_full_story("job-1")["success"]
    regen_call = next(call for call in calls if call[1].endswith("/review/regen"))
    assert regen_call[0] == "POST"
    assert regen_call[2]["json"] == {
        "chunk_id": "1-0-0",
        "text": "Corrected line",
        "delivery_instruction": "Speak softly",
    }


def test_chunk_review_rejects_invalid_chunk_ids_and_empty_text():
    client = TTSStoryClient()
    with pytest.raises(ValueError, match="Chunk ID"):
        client.regenerate_chunk("job-1", "../chunk", "Text")
    with pytest.raises(ValueError, match="không được để trống"):
        client.regenerate_chunk("job-1", "chunk-1", "  ")


def test_chunk_audio_fetch_requires_same_job_static_audio_path():
    client = TTSStoryClient()
    captured = {}

    class Response:
        headers = {"Content-Type": "audio/mpeg"}
        content = b"mp3-data"
        closed = False
        def close(self):
            self.closed = True

    response = Response()
    def fake_static(path, *, stream=False):
        captured["path"] = path
        captured["stream"] = stream
        return response
    client._request_static = fake_static
    assert client.fetch_chunk_audio("job-1", "/static/audio/job-1/chunks/1.mp3") == b"mp3-data"
    assert captured["path"] == "/static/audio/job-1/chunks/1.mp3"
    assert captured["stream"] is False
    assert response.closed
    with pytest.raises(ValueError, match="[Đđ]ường dẫn"):
        client.fetch_chunk_audio("job-1", "/static/audio/job-2/chunks/1.mp3")
    with pytest.raises(ValueError, match="[Đđ]ường dẫn"):
        client.fetch_chunk_audio("job-1", "/static/audio/job-1/../secret.mp3")
    with pytest.raises(ValueError, match="[Đđ]ường dẫn"):
        client.fetch_chunk_audio("job-1", "/static/audio/job-1/%2e%2e/secret.mp3")
    with pytest.raises(ValueError, match="[Đđ]ường dẫn"):
        client.fetch_chunk_audio("job-1", "https://evil.example/audio.mp3")


def test_rebuilt_audio_asset_download_is_atomic(tmp_path):
    client = TTSStoryClient()
    captured = {}

    class Response:
        headers = {"Content-Type": "audio/mpeg"}
        def iter_content(self, chunk_size):
            return iter([b"rebuilt-", b"audio"])
        def close(self):
            captured["closed"] = True

    response = Response()
    def fake_static(path, *, stream=False):
        captured.update({"path": path, "stream": stream})
        return response

    client._request_static = fake_static
    target = tmp_path / "rebuilt.mp3"
    result = client.download_static_audio(
        "job-1", "/static/audio/job-1/chapters/chapter-1.mp3", target)
    assert result == target
    assert target.read_bytes() == b"rebuilt-audio"
    assert captured["path"] == "/static/audio/job-1/chapters/chapter-1.mp3"
    assert captured["stream"] is True
    assert captured["closed"] is True


def test_regenerate_speaker_queues_only_matching_chunks_and_preserves_direction():
    client = TTSStoryClient()
    calls = []
    class Response:
        def json(self):
            return {"success": True}
    def fake_request(method, path, **kwargs):
        calls.append((method, path, kwargs["json"]))
        return Response()
    client._request = fake_request
    chunks = [
        {"id": "c1", "speaker": "narrator", "text": "First line", "delivery_instruction": "soft"},
        {"id": "c2", "speaker": "alice", "text": "Other line"},
        {"id": "c3", "speaker": "narrator", "text": "Second line", "emotion": "angry"},
    ]
    result = client.regenerate_speaker(
        "job-1", "narrator", chunks,
        voice_payload={"voice": "af_bella"}, engine="kokoro")
    assert [item["chunk_id"] for item in result["queued"]] == ["c1", "c3"]
    assert result["failed"] == []
    assert len(calls) == 2
    assert calls[0][2]["delivery_instruction"] == "soft"
    assert calls[0][2]["voice"] == {"voice": "af_bella"}
    assert calls[0][2]["engine"] == "kokoro"
    assert calls[1][2]["delivery_instruction"] == "angry"


def test_regenerate_speaker_reports_partial_queue_without_retry():
    client = TTSStoryClient()
    calls = []
    class Response:
        def __init__(self, success):
            self.success = success
        def json(self):
            return {"success": self.success, "error": "busy"}
    def fake_request(method, path, **kwargs):
        calls.append(kwargs["json"]["chunk_id"])
        return Response(len(calls) == 1)
    client._request = fake_request
    result = client.regenerate_speaker(
        "job-1", "narrator",
        [{"id": "c1", "speaker": "narrator", "text": "one"},
         {"id": "c2", "speaker": "narrator", "text": "two"},
         {"id": "c3", "speaker": "narrator", "text": "three"}],
        voice_payload={"voice": "af_bella"})
    assert [item["chunk_id"] for item in result["queued"]] == ["c1"]
    assert result["failed"][0]["chunk_id"] == "c2"
    assert calls == ["c1", "c2"]


def test_preview_chunk_fx_uses_upstream_endpoint_and_checks_audio_mime():
    client = TTSStoryClient()
    captured = {}
    class Response:
        headers = {"Content-Type": "audio/wav"}
        content = b"wav-data"
    def fake_request(method, path, **kwargs):
        captured.update(method=method, path=path, json=kwargs["json"])
        return Response()
    client._request = fake_request
    assert client.preview_chunk_fx("job-1", "chunk-1", speed=1.25, pitch=-2) == b"wav-data"
    assert captured == {
        "method": "POST",
        "path": "/api/jobs/job-1/review/preview-fx",
        "json": {"chunk_id": "chunk-1", "speed": 1.25, "pitch": -2.0},
    }


def test_apply_speaker_fx_targets_only_speaker_chunks():
    client = TTSStoryClient()
    captured = {}
    def fake_request(method, path, **kwargs):
        captured.update(method=method, path=path, json=kwargs["json"])
        class Response:
            def json(self):
                return {"success": True, "processed": 2, "errors": None}
        return Response()
    client._request = fake_request
    result = client.apply_speaker_fx(
        "job-1", "narrator",
        [{"id": "c1", "speaker": "narrator"}, {"id": "c2", "speaker": "alice"},
         {"id": "c3", "speaker": "narrator"}],
        speed=1.1, pitch=1.5)
    assert result["processed"] == 2
    assert result["selected_chunks"] == 2
    assert [x["chunk_id"] for x in captured["json"]["chunks"]] == ["c1", "c3"]
    assert captured["path"] == "/api/jobs/job-1/review/apply-fx"


@pytest.mark.parametrize(("speed", "pitch"), [(0.4, 0), (2.1, 0), (1, 13), (True, 0)])
def test_fx_values_are_validated(speed, pitch):
    client = TTSStoryClient()
    with pytest.raises(ValueError):
        client.preview_chunk_fx("job-1", "chunk-1", speed=speed, pitch=pitch)

