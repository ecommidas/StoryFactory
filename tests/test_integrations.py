import json

from storyfactory.integrations import EngineRegistry


def test_registry_reports_optional_engines_not_installed(tmp_path):
    registry = EngineRegistry(tmp_path / "engines")
    statuses = registry.all_health()
    assert {item["engine_id"] for item in statuses} == {
        "storyforge", "storyteller", "tts_story"
    }
    assert all(item["installed"] is False for item in statuses)


def test_registry_reads_engine_metadata(tmp_path):
    root = tmp_path / "engines" / "storyforge"
    root.mkdir(parents=True)
    (root / ".storyfactory-engine.json").write_text(
        json.dumps({"version": "0.10"}), encoding="utf-8"
    )
    status = EngineRegistry(tmp_path / "engines").health("storyforge")
    assert status["installed"] if isinstance(status, dict) else status.installed
