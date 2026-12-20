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
