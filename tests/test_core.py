import json

from storyfactory.core import (
    create_project, create_story, diagnose, list_chapters, list_stories,
    save_chapter, update_story_analysis, update_story_outline, update_story_source,
)


def test_empty():
    result = diagnose("")
    assert result["word_count"] == 0 and result["sentence_count"] == 0 and result["notes"]


def test_sentence_count():
    result = diagnose("Xin chào. Đây là một câu chuyện.")
    assert result["sentence_count"] == 2


def test_story_persistence(tmp_path, monkeypatch):
    from storyfactory import core
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "storyfactory.sqlite3")
    monkeypatch.setattr(core, "STYLE_PATH", tmp_path / "style_bible.md")
    core.STYLE_PATH.write_text("Giọng kể nhất quán.", encoding="utf-8")
    project_id = create_project("Truyện thử", "Fantasy", "Một ý tưởng")
    story_id = create_story(project_id, "Bản thảo thử", "inspired")
    update_story_source(story_id, "Nguồn tham khảo")
    update_story_analysis(story_id, "Phân tích")
    update_story_outline(story_id, json.dumps({"title": "Hành trình", "chapters": []}), "Hành trình")
    save_chapter(story_id, 1, "Mở đầu", "Nhân vật rời nhà.", "Ngày ấy trời mưa.")
    assert len(list_stories(project_id)) == 1
    story = list_stories(project_id)[0]
    assert story["source_text"] == "Nguồn tham khảo"
    assert story["source_analysis"] == "Phân tích"
    assert story["title"] == "Hành trình"
    assert list_chapters(story_id)[0]["content"] == "Ngày ấy trời mưa."


def test_benchmark_score_is_bounded():
    from storyfactory.benchmark import score_story
    result = score_story(("Đây là một câu chuyện. " * 120), "style")
    assert 0 <= result["total"] <= 100
    assert result["word_count"] > 100


def test_source_provenance_and_rights_are_persisted_and_validated(tmp_path, monkeypatch):
    import pytest
    from storyfactory import core
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "storyfactory.sqlite3")
    monkeypatch.setattr(core, "STYLE_PATH", tmp_path / "style_bible.md")
    core.STYLE_PATH.write_text("Style", encoding="utf-8")
    project_id = core.create_project("Rights", "Fantasy", "")
    source_id, created = core.add_source_document(project_id, {
        "name": "novel.txt", "kind": "text", "sha256": "a" * 64,
        "text": "sample", "byte_size": 6,
    })
    assert created
    assert core.update_source_rights(
        source_id, source_origin="book", author_name="Author",
        rights_status="licensed", rights_notes="License contract",
        rights_confirmed=True,
    )
    saved = core.get_source_document(source_id)
    assert saved["source_origin"] == "book"
    assert saved["author_name"] == "Author"
    assert saved["rights_status"] == "licensed"
    assert saved["rights_confirmed"] == 1
    assert saved["rights_confirmed_at"]
    with pytest.raises(ValueError, match="Chỉ xác nhận quyền"):
        core.update_source_rights(source_id, rights_status="unknown", rights_confirmed=True)
    with pytest.raises(ValueError, match="không hợp lệ"):
        core.update_source_rights(source_id, source_origin="not-a-source")
    assert core.get_source_document(source_id)["rights_status"] == "licensed"


def test_existing_source_rows_receive_safe_rights_defaults(tmp_path, monkeypatch):
    from storyfactory import core
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "storyfactory.sqlite3")
    monkeypatch.setattr(core, "STYLE_PATH", tmp_path / "style_bible.md")
    core.STYLE_PATH.write_text("Style", encoding="utf-8")
    project_id = core.create_project("Migration", "Fantasy", "")
    source_id, _ = core.add_source_document(project_id, {
        "name": "old.txt", "kind": "text", "sha256": "b" * 64,
    })
    saved = core.get_source_document(source_id)
    assert saved["rights_status"] == "unknown"
    assert saved["rights_confirmed"] == 0
