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
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM projects WHERE id=?", (project_id,)).fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM stories WHERE id=?", (story_id,)).fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM generation_records").fetchone()[0] == 1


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


def test_writer_logs_success_and_failure_without_prompt_storage(tmp_path, monkeypatch):
    _isolated_db(tmp_path, monkeypatch)
    monkeypatch.setattr("storyfactory.providers.generate", lambda *a, **k: "generated story")
    assert writer._generate("private prompt", "key", "model-x", provider_id="gemini",
                            task_type="test_task", generation_context={"story_id": 1, "style_hash": "style"}) == "generated story"
    success = core.list_generation_records()[0]
    assert success["status"] == "success"
    assert success["task_type"] == "test_task"
    assert success["prompt_hash"]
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
