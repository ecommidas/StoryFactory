import io
import zipfile

import pytest

from storyfactory.source_intake import (
    create_url_reference, inspect_source_file, normalize_text, validate_source_url,
)


def _zip_bytes(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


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


def test_docx_extracts_paragraphs_and_warns_about_formatting():
    document_xml = b'''<?xml version="1.0" encoding="UTF-8"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body><w:p><w:r><w:t>Chapter One</w:t></w:r></w:p>
      <w:p><w:r><w:t>Xin chao</w:t></w:r></w:p></w:body>
    </w:document>'''
    data = _zip_bytes({"word/document.xml": document_xml})
    item = inspect_source_file("story.docx", data)
    assert item.kind == "text"
    assert item.text == "Chapter One\nXin chao"
    assert item.warnings


def test_epub_extracts_spine_in_reading_order():
    container = b'''<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
      <rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>'''
    package = b'''<package xmlns="http://www.idpf.org/2007/opf">
      <manifest><item id="c2" href="ch2.xhtml" media-type="application/xhtml+xml"/>
      <item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>
      <spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>'''
    data = _zip_bytes({
        "META-INF/container.xml": container,
        "OPS/book.opf": package,
        "OPS/ch1.xhtml": b"<html><body><h1>First</h1><p>Chapter A</p></body></html>",
        "OPS/ch2.xhtml": b"<html><body><h1>Second</h1><p>Chapter B</p></body></html>",
    })
    item = inspect_source_file("novel.epub", data)
    assert item.text.index("First") < item.text.index("Second")
    assert "Chapter A" in item.text and "Chapter B" in item.text
    assert item.warnings


def test_pdf_blank_scan_is_rejected_with_ocr_guidance():
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(ValueError, match="PDF scan|OCR"):
        inspect_source_file("scan.pdf", buffer.getvalue())


def test_rejects_oversized_archive_expansion(monkeypatch):
    import storyfactory.source_intake as intake
    monkeypatch.setattr(intake, "MAX_ARCHIVE_UNPACKED_BYTES", 100)
    data = _zip_bytes({"large.txt": b"x" * 1024})
    with pytest.raises(ValueError, match="50 MB"):
        inspect_source_file("book.epub", data)


def test_audio_is_registered_without_fake_transcription():
    item = inspect_source_file("voice.mp3", b"fake audio bytes")
    assert item.kind == "audio"
    assert item.text == ""


def test_video_is_registered_without_fake_transcription():
    item = inspect_source_file("clip.mp4", b"fake video bytes")
    assert item.kind == "video"
    assert item.text == ""


def test_rejects_unsupported_and_oversized_files():
    with pytest.raises(ValueError, match="Định dạng"):
        inspect_source_file("story.xyz", b"not parsed")
    with pytest.raises(ValueError, match="vượt giới hạn"):
        inspect_source_file("story.txt", b"12345", max_bytes=4)


def test_url_reference_requires_http_and_rejects_credentials():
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
    item = inspect_source_file(r"C:\imports\chapter.txt", b"chapter")
    assert item.name == "chapter.txt"


def test_audio_uses_its_own_size_limit():
    item = inspect_source_file("voice.mp3", b"12345", max_bytes=4, max_audio_bytes=8)
    assert item.kind == "audio"
    with pytest.raises(ValueError, match="vượt giới hạn"):
        inspect_source_file("voice.mp3", b"123456789", max_bytes=4, max_audio_bytes=8)
