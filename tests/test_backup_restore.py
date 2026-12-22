import sqlite3, zipfile
import pytest
from storyfactory import backup, core

def setup_data(tmp_path, monkeypatch):
    db = tmp_path / "data" / "storyfactory.sqlite3"
    style = tmp_path / "config" / "global_style" / "style_bible.md"
    monkeypatch.setattr(core, "DB_PATH", db)
    monkeypatch.setattr(core, "STYLE_PATH", style)
    style.parent.mkdir(parents=True)
    style.write_text("Original global style", encoding="utf-8")
    project = core.create_project("Project A", "Fantasy", "Premise A")
    story = core.create_story(project, "Story A", "inspired")
    core.save_chapter(story, 1, "Chapter 1", "Summary", "Chapter body")
    core.record_generation(task_type="test", provider_id="gemini", model_id="model-x",
        prompt_hash="a" * 64, status="success", story_id=story)
    core.add_source_document(project, {
        "name": "source.txt", "kind": "text", "text": "Source content",
        "sha256": "c" * 64, "byte_size": 14,
    })
    core.save_story_blueprint(story, {
        "title": "Blueprint", "logline": "Logline", "core_premise": "Premise",
        "synopsis": "Synopsis", "chapter_beats": [{"number": 1, "title": "Start"}],
    }, "source-hash", "style-hash", "gemini", "model-x", "approved")
    media_rel = f"sources/{project}/audio-source.mp3"
    media_file = db.parent / media_rel
    media_file.parent.mkdir(parents=True, exist_ok=True)
    media_file.write_bytes(b"source audio bytes")
    core.add_source_document(project, {
        "name": "audio-source.mp3", "kind": "audio", "text": "",
        "sha256": "d" * 64, "byte_size": 18, "media_path": media_rel,
    })
    return db, style, project, story, media_file

def test_backup_restore_round_trip_includes_generation_history_and_style(tmp_path, monkeypatch):
    db, style, project, story, media_file = setup_data(tmp_path, monkeypatch)
    archive = backup.create_backup(db, style, tmp_path / "backups")
    with zipfile.ZipFile(archive) as z:
        assert {backup.DB_ARCHIVE_PATH, backup.STYLE_ARCHIVE_PATH, backup.MANIFEST_PATH}.issubset(set(z.namelist()))
        assert any(n.startswith("media/sources/") for n in z.namelist())
        assert not any("key" in n.lower() or "provider_keys" in n for n in z.namelist())
    core.save_chapter(story, 1, "Changed", "Changed", "Changed body")
    style.write_text("Changed style", encoding="utf-8")
    media_file.unlink()
    safety = backup.restore_backup(archive, db, style, tmp_path / "backups")
    assert safety.exists()
    assert core.list_chapters(story)[0]["content"] == "Chapter body"
    assert len(core.list_generation_records(story)) == 1
    source_docs = core.list_source_documents(project)
    assert any(d["text_content"] == "Source content" for d in source_docs)
    assert any(d["media_path"] for d in source_docs if d["kind"] == "audio")
    assert media_file.read_bytes() == b"source audio bytes"
    assert core.get_story_blueprint(story)["status"] == "approved"
    assert style.read_text(encoding="utf-8") == "Original global style"
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

def test_invalid_archive_does_not_modify_data_or_create_safety_backup(tmp_path, monkeypatch):
    db, style, project, story, media_file = setup_data(tmp_path, monkeypatch)
    bad = tmp_path / "bad.zip"; bad.write_bytes(b"not a zip")
    with pytest.raises(ValueError):
        backup.restore_backup(bad, db, style, tmp_path / "backups")
    assert core.get_project(project)["name"] == "Project A"
    assert core.list_chapters(story)[0]["content"] == "Chapter body"
    assert style.read_text(encoding="utf-8") == "Original global style"
    assert not (tmp_path / "backups").exists()

def test_tampered_backup_rejected_before_active_files_change(tmp_path, monkeypatch):
    db, style, project, story, media_file = setup_data(tmp_path, monkeypatch)
    good = backup.create_backup(db, style, tmp_path / "backups")
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(tampered, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name == backup.STYLE_ARCHIVE_PATH: data += b"tampered"
            dst.writestr(name, data)
    with pytest.raises(ValueError, match="checksum"):
        backup.restore_backup(tampered, db, style, tmp_path / "backups")
    assert core.get_project(project)["name"] == "Project A"
    assert style.read_text(encoding="utf-8") == "Original global style"



def test_tampered_audio_media_rejected_before_restore(tmp_path, monkeypatch):
    db, style, project, story, media_file = setup_data(tmp_path, monkeypatch)
    good = backup.create_backup(db, style, tmp_path / "backups")
    tampered = tmp_path / "tampered-media.zip"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(tampered, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name.startswith("media/sources/"):
                data += b"tampered"
            dst.writestr(name, data)
    with pytest.raises(ValueError, match="Media trong backup không khớp checksum"):
        backup.restore_backup(tampered, db, style, tmp_path / "backups")
    assert core.get_project(project)["name"] == "Project A"
    assert media_file.read_bytes() == b"source audio bytes"
    assert style.read_text(encoding="utf-8") == "Original global style"



def test_backup_restore_round_trip_includes_generated_audiobook(tmp_path, monkeypatch):
    db, style, project, story, media_file = setup_data(tmp_path, monkeypatch)
    audio_dir = db.parent / "audio_productions" / f"story_{story}"
    audio_dir.mkdir(parents=True)
    audio_file = audio_dir / "production_1.mp3"
    audio_file.write_bytes(b"generated audiobook bytes")
    production_id = core.create_audio_production(
        story, "kokoro", "http://127.0.0.1:5000", "job-1", status="completed",
        output_path=f"audio_productions/story_{story}/production_1.mp3")
    archive = backup.create_backup(db, style, tmp_path / "backups")
    with zipfile.ZipFile(archive) as z:
        assert any(n.startswith(backup.AUDIO_ARCHIVE_PREFIX) for n in z.namelist())
    audio_file.unlink()
    backup.restore_backup(archive, db, style, tmp_path / "backups")
    assert audio_file.read_bytes() == b"generated audiobook bytes"
    assert core.list_audio_productions(story)[0]["id"] == production_id



def test_tampered_generated_audio_rejected_before_restore(tmp_path, monkeypatch):
    db, style, project, story, media_file = setup_data(tmp_path, monkeypatch)
    audio_dir = db.parent / "audio_productions" / f"story_{story}"
    audio_dir.mkdir(parents=True)
    audio_file = audio_dir / "book.mp3"
    audio_file.write_bytes(b"valid generated audio")
    good = backup.create_backup(db, style, tmp_path / "backups")
    tampered = tmp_path / "tampered-audio.zip"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(tampered, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name.startswith(backup.AUDIO_ARCHIVE_PREFIX):
                data += b"tampered"
            dst.writestr(name, data)
    with pytest.raises(ValueError, match="Audio trong backup không khớp checksum"):
        backup.restore_backup(tampered, db, style, tmp_path / "backups")
    assert audio_file.read_bytes() == b"valid generated audio"



def test_restore_rolls_back_overwritten_audio_if_database_restore_fails(tmp_path, monkeypatch):
    db, style, project, story, media_file = setup_data(tmp_path, monkeypatch)
    audio_dir = db.parent / "audio_productions" / f"story_{story}"
    audio_dir.mkdir(parents=True)
    audio_file = audio_dir / "book.mp3"
    audio_file.write_bytes(b"backup version")
    archive = backup.create_backup(db, style, tmp_path / "backups")
    audio_file.write_bytes(b"active version")
    original_restore = backup._restore_database_snapshot
    calls = {"count": 0}

    def fail_once(source, destination):
        if calls["count"] == 0:
            calls["count"] += 1
            raise RuntimeError("simulated database restore failure")
        return original_restore(source, destination)

    monkeypatch.setattr(backup, "_restore_database_snapshot", fail_once)
    with pytest.raises(RuntimeError, match="simulated database restore failure"):
        backup.restore_backup(archive, db, style, tmp_path / "backups")
    assert audio_file.read_bytes() == b"active version"
    assert core.get_project(project)["name"] == "Project A"
