from storyfactory.source_intake import (
    create_url_reference, inspect_source_file, normalize_text, validate_source_url,
)


def test_import_utf8_text_and_hash():
    item = inspect_source_file("chapter.txt", "Xin chào\n\nThế giới".encode())
    assert item.kind == "text"
    assert item.text == "Xin chào\n\nThế giới"
    assert len(item.sha256) == 64


def test_html_removes_scripts_and_extracts_paragraphs():
    item = inspect_source_file("source.html", b"<h1>Title</h1><script>bad()</script><p>Hello</p>")
    assert item.text == "Title\nHello"
    assert "bad" not in item.text


def test_subtitle_removes_timestamps_and_sequence_numbers():
    data = b"1\n00:00:01,000 --> 00:00:02,000\nXin chao\n\n2\n00:00:03,000 --> 00:00:04,000\nTam biet"
    item = inspect_source_file("captions.srt", data)
    assert item.kind == "subtitle"
    assert item.text == "Xin chao\nTam biet"


def test_audio_is_registered_without_fake_transcription():
    item = inspect_source_file("voice.mp3", b"fake audio bytes")
    assert item.kind == "audio"
    assert item.text == ""


def test_video_is_registered_without_fake_transcription():
    item = inspect_source_file("clip.mp4", b"fake video bytes")
    assert item.kind == "video"
    assert item.text == ""


def test_rejects_unsupported_and_oversized_files():
    import pytest
    with pytest.raises(ValueError, match="Định dạng"):
        inspect_source_file("story.pdf", b"not parsed")
    with pytest.raises(ValueError, match="vượt giới hạn"):
        inspect_source_file("story.txt", b"12345", max_bytes=4)


def test_url_reference_requires_http_and_rejects_credentials():
    import pytest
    ref = create_url_reference("https://example.com/story?id=1")
    assert ref.kind == "url"
    assert ref.source_url.startswith("https://")
    with pytest.raises(ValueError):
        validate_source_url("file:///etc/passwd")
    with pytest.raises(ValueError):
        validate_source_url("https://user:pass@example.com/story")


def test_normalize_text_removes_nulls_and_excess_spaces():
    assert normalize_text(" A   B\x00\n\n\n C ") == "A B\n\nC"


def test_windows_path_is_reduced_to_safe_filename():
    item = inspect_source_file(r"C:\\imports\\chapter.txt", b"chapter")
    assert item.name == "chapter.txt"



def test_audio_uses_its_own_size_limit():
    import pytest
    item = inspect_source_file("voice.mp3", b"12345", max_bytes=4, max_audio_bytes=8)
    assert item.kind == "audio"
    with pytest.raises(ValueError, match="vượt giới hạn"):
        inspect_source_file("voice.mp3", b"123456789", max_bytes=4, max_audio_bytes=8)
