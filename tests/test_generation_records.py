import json

from storyfactory import core, writer


def _isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "storyfactory.sqlite3")
    monkeypatch.setattr(core, "STYLE_PATH", tmp_path / "style_bible.md")
    core.STYLE_PATH.write_text("Style test", encoding="utf-8")
    project_id = core.create_project("Project", "Fantasy", "Premise")
    story_id = core.create_story(project_id, "Story", "inspired")
    return project_id, story_id


def test_schema_migration_is_idempotent_and_preserves_old_data(tmp_path, monkeypatch):
    project_id, story_id = _isolated_db(tmp_path, monkeypatch)
    with core.connect() as conn:
        conn.execute("INSERT INTO generation_records (task_type,provider_id,model_id,prompt_hash,status,created_at) VALUES ('old','x','m','h','success','now')")
    with core.connect() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 10
        assert conn.execute("SELECT COUNT(*) FROM projects WHERE id=?", (project_id,)).fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM stories WHERE id=?", (story_id,)).fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM generation_records").fetchone()[0] == 1
        source_columns = {row[1] for row in conn.execute("PRAGMA table_info(source_documents)")}
        assert {"media_path", "source_origin", "author_name", "rights_status",
                "rights_notes", "rights_confirmed", "rights_confirmed_at"} <= source_columns
        assert conn.execute("SELECT COUNT(*) FROM transcription_records").fetchone()[0] == 0


def test_generation_record_persists_hashes_context_and_safe_error(tmp_path, monkeypatch):
    project_id, story_id = _isolated_db(tmp_path, monkeypatch)
    record_id = core.record_generation(
        task_type="chapter_writing", provider_id="gemini", model_id="gemini-flash",
        prompt_hash="a" * 64, style_hash="b" * 64, status="error", duration_ms=123,
        project_id=project_id, story_id=story_id, chapter_number=2,
        error_message="temporary provider failure", metadata={"max_output_tokens": 8000})
    row = core.list_generation_records(story_id)[0]
    assert row["id"] == record_id
    assert row["project_id"] == project_id and row["chapter_number"] == 2
    assert row["prompt_hash"] == "a" * 64 and row["style_hash"] == "b" * 64
    assert row["status"] == "error" and row["duration_ms"] == 123
    assert row["error_message"] == "temporary provider failure"
    assert "8000" in row["metadata_json"]
    assert row["output_hash"] == ""
    assert row["usage_json"] == "null" and row["cost_json"] == "null"


def test_writer_logs_success_and_failure_without_prompt_storage(tmp_path, monkeypatch):
    _isolated_db(tmp_path, monkeypatch)
    monkeypatch.setattr("storyfactory.providers.generate",
                        lambda *a, **k: ("generated story", {
                            "usage": {"input_tokens": 12, "output_tokens": 7, "total_tokens": 19},
                            "cost": None, "model_version": "model-x-build-42"}))
    assert writer._generate("private prompt", "key", "model-x", provider_id="gemini",
                            task_type="test_task", generation_context={"story_id": 1, "style_hash": "style"}) == "generated story"
    success = core.list_generation_records()[0]
    assert success["status"] == "success"
    assert success["task_type"] == "test_task"
    assert success["prompt_hash"]
    assert success["output_hash"]
    assert success["model_version"] == "model-x-build-42"
    assert json.loads(success["usage_json"]) == {
        "input_tokens": 12, "output_tokens": 7, "total_tokens": 19}
    assert success["cost_json"] == "null"
    assert "private prompt" not in str(success)

    def fail(*args, **kwargs):
        raise RuntimeError("provider offline")
    monkeypatch.setattr("storyfactory.providers.generate", fail)
    try:
        writer._generate("another private prompt", "key", "model-x", provider_id="gemini")
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected provider exception")
    failure = core.list_generation_records()[0]
    assert failure["status"] == "error"
    assert "provider offline" in failure["error_message"]
    assert failure["output_hash"] == ""
    assert "another private prompt" not in str(failure)


def test_source_library_is_project_scoped_deduplicated_and_editable(tmp_path, monkeypatch):
    project_id, _ = _isolated_db(tmp_path, monkeypatch)
    other_project = core.create_project("Other", "Mystery", "Other premise")
    document = {
        "name": "chapter.txt", "kind": "text", "text": "Chapter text",
        "sha256": "a" * 64, "byte_size": 12,
    }
    source_id, created = core.add_source_document(project_id, document)
    assert created is True
    duplicate_id, duplicate_created = core.add_source_document(project_id, document)
    assert duplicate_id == source_id and duplicate_created is False
    other_id, other_created = core.add_source_document(other_project, document)
    assert other_created is True and other_id != source_id
    assert len(core.list_source_documents(project_id)) == 1
    assert core.get_source_document(source_id)["text_content"] == "Chapter text"
    assert core.update_source_document_text(source_id, "Edited text") is True
    assert core.get_source_document(source_id)["text_content"] == "Edited text"
    assert core.delete_source_document(source_id) is True
    assert core.get_source_document(source_id) is None


def test_source_library_rejects_unknown_project(tmp_path, monkeypatch):
    _isolated_db(tmp_path, monkeypatch)
    document = {
        "name": "orphan.txt", "kind": "text", "text": "orphan",
        "sha256": "d" * 64, "byte_size": 6,
    }
    import pytest
    with pytest.raises(ValueError, match="Không tìm thấy dự án"):
        core.add_source_document(999999, document)


def test_story_blueprint_persists_and_requires_explicit_approval(tmp_path, monkeypatch):
    _, story_id = _isolated_db(tmp_path, monkeypatch)
    blueprint = {
        "title": "The Glass Harbor", "logline": "A keeper uncovers a secret.",
        "core_premise": "A lighthouse keeper investigates a signal.",
        "synopsis": "A complete story synopsis.",
        "characters": [{"name": "Mira", "arc": "Learns to trust"}],
        "chapter_beats": [{"number": 1, "title": "Signal", "purpose": "Inciting event"}],
    }
    draft = core.save_story_blueprint(
        story_id, blueprint, "source-hash", "style-hash", "gemini", "model-x", "draft")
    assert draft["status"] == "draft"
    assert json.loads(draft["content_json"])["title"] == "The Glass Harbor"
    approved = core.save_story_blueprint(
        story_id, blueprint, "source-hash", "style-hash", "gemini", "model-x", "approved")
    assert approved["status"] == "approved"
    assert core.get_story_blueprint(story_id)["source_hash"] == "source-hash"


def test_story_blueprint_rejects_invalid_json_and_status(tmp_path, monkeypatch):
    import pytest
    _, story_id = _isolated_db(tmp_path, monkeypatch)
    with pytest.raises(json.JSONDecodeError):
        core.save_story_blueprint(story_id, "{broken", "source")
    with pytest.raises(ValueError, match="Trạng thái"):
        core.save_story_blueprint(story_id, {"title": "X"}, "source", status="published")


def test_story_blueprint_analyzer_validates_schema_and_chapter_count(monkeypatch):
    blueprint = {
        "title": "The Glass Harbor", "logline": "A keeper uncovers a secret.",
        "core_premise": "A lighthouse keeper investigates a signal.",
        "synopsis": "A complete synopsis.",
        "characters": [{"name": "Mira"}], "plot_structure": [{"act": "I"}],
        "chapter_beats": [
            {"number": 1, "title": "Signal", "purpose": "Begin", "conflict": "Doubt",
             "turning_point": "A light appears", "hook": "Who sent it?"},
            {"number": 2, "title": "Fog", "purpose": "Investigate", "conflict": "Danger",
             "turning_point": "The map changes", "hook": "A door opens"},
            {"number": 3, "title": "The Keeper", "purpose": "Reveal", "conflict": "Distrust",
             "turning_point": "The sender is found", "hook": "A second signal begins"},
        ],
    }
    monkeypatch.setattr("storyfactory.providers.generate", lambda *a, **k: json.dumps(blueprint))
    result = writer.analyze_story_blueprint(
        "A lighthouse keeper hears a signal.", "Mystery", "inspired", "Style",
        "key", chapter_count=3)
    assert len(result["chapter_beats"]) == 3
    assert result["chapter_beats"][1]["number"] == 2

    blueprint["chapter_beats"] = blueprint["chapter_beats"][:2]
    monkeypatch.setattr("storyfactory.providers.generate", lambda *a, **k: json.dumps(blueprint))
    import pytest
    with pytest.raises(RuntimeError, match="thay vì 3"):
        writer.analyze_story_blueprint(
            "A lighthouse keeper hears a signal.", "Mystery", "inspired", "Style",
            "key", chapter_count=3)



def test_project_model_is_locked_and_changes_require_explicit_confirmation(tmp_path, monkeypatch):
    import pytest
    _isolated_db(tmp_path, monkeypatch)
    project_id = core.create_project(
        "Locked project", "Fantasy", "Premise",
        provider_id="gemini", model_id="gemini-3.8-flash")
    project = core.get_project(project_id)
    assert project["ai_provider_id"] == "gemini"
    assert project["ai_model_id"] == "gemini-3.8-flash"
    history = core.list_project_model_history(project_id)
    assert len(history) == 1
    assert history[0]["previous_provider_id"] == ""

    with pytest.raises(ValueError, match="đã khóa model"):
        core.set_project_ai_model(project_id, "groq", "openai/gpt-oss-20b")
    unchanged = core.get_project(project_id)
    assert unchanged["ai_provider_id"] == "gemini"
    assert unchanged["ai_model_id"] == "gemini-3.8-flash"

    changed = core.set_project_ai_model(
        project_id, "groq", "openai/gpt-oss-20b", allow_change=True)
    assert changed["ai_provider_id"] == "groq"
    assert changed["ai_model_id"] == "openai/gpt-oss-20b"
    history = core.list_project_model_history(project_id)
    assert len(history) == 2
    assert history[0]["previous_provider_id"] == "gemini"
    assert history[0]["previous_model_id"] == "gemini-3.8-flash"


def test_legacy_project_can_be_locked_without_inferred_model(tmp_path, monkeypatch):
    _isolated_db(tmp_path, monkeypatch)
    project_id = core.create_project("Legacy", "Fantasy", "Premise")
    project = core.get_project(project_id)
    assert project["ai_provider_id"] == ""
    assert project["ai_model_id"] == ""
    locked = core.set_project_ai_model(project_id, "ollama", "qwen3.5:9b")
    assert locked["ai_provider_id"] == "ollama"
    assert locked["ai_model_id"] == "qwen3.5:9b"
    assert len(core.list_project_model_history(project_id)) == 1
