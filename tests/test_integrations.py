import json

from storyfactory.integrations import EngineRegistry


def test_registry_reports_optional_engines_not_installed(tmp_path):
    registry = EngineRegistry(tmp_path / "engines")
    statuses = registry.all_health()
    assert {item["engine_id"] for item in statuses} == {
        "storyforge", "storyteller", "tts_story", "transcription"
    }
    assert all(item["installed"] is False for item in statuses)


def test_registry_reads_engine_metadata(tmp_path):
    root = tmp_path / "engines" / "storyforge"
    root.mkdir(parents=True)
    (root / ".storyfactory-engine.json").write_text(
        json.dumps({"version": "0.10"}), encoding="utf-8"
    )
    status = EngineRegistry(tmp_path / "engines").health("storyforge")
    assert status.installed is True
    assert status.version == "0.10"



def test_registry_reports_local_transcription_install_marker(tmp_path):
    root = tmp_path / "engines" / "transcription"
    root.mkdir(parents=True)
    (root / ".storyfactory-engine.json").write_text(
        json.dumps({"version": "1.0", "engine": "faster-whisper"}), encoding="utf-8"
    )
    status = EngineRegistry(tmp_path / "engines").health("transcription")
    assert status.installed is True
    assert status.version == "1.0"
    assert "audio_transcription" in status.capabilities



def test_tts_story_registry_marks_external_service(tmp_path):
    status = EngineRegistry(tmp_path / "engines").health("tts_story")
    assert status.installed is False
    assert "External service" in status.message
    assert "multi_voice_tts" in status.capabilities
