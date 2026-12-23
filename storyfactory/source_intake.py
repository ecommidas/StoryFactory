from __future__ import annotations

import hashlib
import html
import io
import re
import zipfile
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from xml.etree import ElementTree

MAX_SOURCE_BYTES = 5 * 1024 * 1024
MAX_AUDIO_BYTES = 250 * 1024 * 1024
MAX_ARCHIVE_UNPACKED_BYTES = 50 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 2000
MAX_PDF_PAGES = 1000
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".html", ".htm", ".srt", ".vtt"}
DOCUMENT_EXTENSIONS = {".docx", ".epub", ".pdf"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


@dataclass(frozen=True)
class SourceDocument:
    name: str
    kind: str
    text: str
    sha256: str
    byte_size: int
    source_url: str = ""
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)


class _TextHTMLParser(HTMLParser):
    BLOCK_TAGS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def _append_boundary(self):
        if self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden_depth += 1
        elif not self.hidden_depth and tag in self.BLOCK_TAGS:
            self._append_boundary()

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self.hidden_depth:
            self.hidden_depth -= 1
        elif not self.hidden_depth and tag in self.BLOCK_TAGS:
            self._append_boundary()

    def handle_data(self, data):
        if not self.hidden_depth:
            self.parts.append(data)


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1258", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Không đọc được mã hóa văn bản. Hãy lưu file ở UTF-8.")


def _clean_subtitles(text: str) -> str:
    kept = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        value = line.strip()
        if not value or value == "WEBVTT" or value.isdigit():
            continue
        if "-->" in value or value.startswith(("NOTE ", "STYLE", "REGION")):
            continue
        kept.append(value)
    return "\n".join(kept)


def normalize_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[\t ]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _html_to_text(raw: str) -> str:
    parser = _TextHTMLParser()
    parser.feed(raw)
    parser.close()
    return normalize_text(html.unescape("".join(parser.parts)))


def _safe_zip_members(data: bytes) -> tuple[zipfile.ZipFile, list[str]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = archive.infolist()
        if len(infos) > MAX_ARCHIVE_MEMBERS:
            archive.close()
            raise ValueError("Gói tài liệu có quá nhiều thành phần.")
        total = sum(item.file_size for item in infos)
        if total > MAX_ARCHIVE_UNPACKED_BYTES:
            archive.close()
            raise ValueError("Kích thước giải nén tài liệu vượt giới hạn 50 MB.")
        if any(item.flag_bits & 0x1 for item in infos):
            archive.close()
            raise ValueError("Không hỗ trợ tài liệu ZIP được mã hóa/mật khẩu.")
        return archive, [item.filename for item in infos]
    except zipfile.BadZipFile as exc:
        raise ValueError("Tệp tài liệu không phải gói ZIP hợp lệ hoặc đã bị hỏng.") from exc


def _extract_docx(data: bytes) -> tuple[str, tuple[str, ...]]:
    archive, names = _safe_zip_members(data)
    try:
        if "word/document.xml" not in names:
            raise ValueError("DOCX thiếu nội dung word/document.xml.")
        root = ElementTree.fromstring(archive.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paragraphs = []
        for paragraph in root.findall(".//w:p", ns):
            value = "".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
            if value.strip():
                paragraphs.append(value)
        text = normalize_text("\n".join(paragraphs))
        warnings = ["Chỉ trích xuất văn bản; hình ảnh, biểu đồ, textbox và bố cục trang có thể không được giữ nguyên."]
        if not text:
            raise ValueError("Không tìm thấy văn bản trong DOCX (có thể nội dung nằm trong ảnh hoặc textbox).")
        return text, tuple(warnings)
    except ElementTree.ParseError as exc:
        raise ValueError("Cấu trúc XML trong DOCX bị lỗi.") from exc
    finally:
        archive.close()


def _extract_epub(data: bytes) -> tuple[str, tuple[str, ...]]:
    archive, names = _safe_zip_members(data)
    try:
        if "META-INF/container.xml" not in names:
            raise ValueError("EPUB thiếu META-INF/container.xml.")
        container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
        rootfile = next((node.attrib.get("full-path") for node in container.iter()
                         if node.tag.endswith("rootfile") and node.attrib.get("full-path")), None)
        if not rootfile or rootfile not in names:
            raise ValueError("Không tìm thấy package.opf trong EPUB.")
        package = ElementTree.fromstring(archive.read(rootfile))
        base = str(PurePosixPath(rootfile).parent)
        manifest = {}
        for node in package.iter():
            if node.tag.endswith("item") and node.attrib.get("id") and node.attrib.get("href"):
                href = node.attrib["href"].split("#", 1)[0]
                path = str(PurePosixPath(base, href)) if base != "." else href
                manifest[node.attrib["id"]] = path
        spine_ids = [node.attrib.get("idref") for node in package.iter()
                     if node.tag.endswith("itemref") and node.attrib.get("idref")]
        ordered = [manifest[item] for item in spine_ids if item in manifest]
        if not ordered:
            ordered = sorted(path for path in manifest.values()
                             if path.lower().endswith((".xhtml", ".html", ".htm")))
        chapters = []
        for path in ordered:
            if path not in names:
                continue
            try:
                chapter = _html_to_text(_decode(archive.read(path)))
            except (UnicodeDecodeError, ValueError):
                continue
            if chapter:
                chapters.append(chapter)
        text = normalize_text("\n\n".join(chapters))
        if not text:
            raise ValueError("Không trích xuất được nội dung chương từ EPUB.")
        return text, ("Đã ghép văn bản theo thứ tự spine; ảnh, CSS, chú thích bố cục và định dạng nâng cao không được giữ nguyên.",)
    except ElementTree.ParseError as exc:
        raise ValueError("Cấu trúc XML trong EPUB bị lỗi.") from exc
    finally:
        archive.close()


def _extract_pdf(data: bytes) -> tuple[str, tuple[str, ...]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("Thiếu thư viện đọc PDF. Hãy cập nhật Story Factory lên bản mới nhất.") from exc
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            try:
                unlocked = reader.decrypt("")
            except Exception:
                unlocked = 0
            if not unlocked:
                raise ValueError("PDF được bảo vệ bằng mật khẩu; không thể trích xuất.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError(f"PDF vượt giới hạn {MAX_PDF_PAGES} trang.")
        extracted = []
        empty_pages = 0
        for page in reader.pages:
            try:
                page_text = page.extract_text() or ""
            except Exception:
                page_text = ""
            if page_text.strip():
                extracted.append(page_text)
            else:
                empty_pages += 1
        text = normalize_text("\n\n".join(extracted))
        if not text:
            raise ValueError("PDF không có lớp văn bản có thể trích xuất; có thể đây là PDF scan. Hãy OCR trước khi nhập.")
        warnings = []
        if empty_pages:
            warnings.append(f"{empty_pages}/{len(reader.pages)} trang không trích xuất được văn bản (có thể là trang scan/ảnh).")
        warnings.append("PDF được trích xuất dạng văn bản; bảng, cột, chú thích và thứ tự đọc có thể không chính xác.")
        return text, tuple(warnings)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Không thể đọc PDF: {exc}") from exc


def validate_source_url(url: str) -> str:
    value = (url or "").strip()
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("URL nguồn phải bắt đầu bằng http:// hoặc https:// và có tên miền.")
    if parts.username or parts.password:
        raise ValueError("Không chấp nhận URL chứa thông tin đăng nhập.")
    return value


def inspect_source_file(filename: str, data: bytes, *, max_bytes: int = MAX_SOURCE_BYTES, max_audio_bytes: int = MAX_AUDIO_BYTES) -> SourceDocument:
    name = PurePosixPath((filename or "").replace("\\", "/")).name
    if not name:
        raise ValueError("Thiếu tên file nguồn.")
    if not isinstance(data, bytes):
        raise TypeError("Nội dung file phải ở dạng bytes.")
    if not data:
        raise ValueError("File nguồn đang trống.")
    suffix = PurePosixPath(name).suffix.lower()
    limit = max_audio_bytes if suffix in AUDIO_EXTENSIONS else max_bytes
    if len(data) > limit:
        raise ValueError(f"File vượt giới hạn {limit // (1024 * 1024)} MB.")
    digest = hashlib.sha256(data).hexdigest()
    warnings: tuple[str, ...] = ()

    if suffix in TEXT_EXTENSIONS:
        raw = _decode(data)
        text = _html_to_text(raw) if suffix in {".html", ".htm"} else normalize_text(
            _clean_subtitles(raw) if suffix in {".srt", ".vtt"} else raw)
        if not text:
            raise ValueError("Không tìm thấy nội dung văn bản có thể sử dụng trong file.")
        kind = "subtitle" if suffix in {".srt", ".vtt"} else "text"
    elif suffix == ".docx":
        text, warnings = _extract_docx(data)
        kind = "text"
    elif suffix == ".epub":
        text, warnings = _extract_epub(data)
        kind = "text"
    elif suffix == ".pdf":
        text, warnings = _extract_pdf(data)
        kind = "text"
    elif suffix in AUDIO_EXTENSIONS:
        text, kind = "", "audio"
    elif suffix in VIDEO_EXTENSIONS:
        text, kind = "", "video"
    else:
        supported = ", ".join(sorted(TEXT_EXTENSIONS | DOCUMENT_EXTENSIONS | AUDIO_EXTENSIONS | VIDEO_EXTENSIONS))
        raise ValueError(f"Định dạng chưa hỗ trợ: {suffix or '(không có phần mở rộng)'}. Hỗ trợ: {supported}")

    return SourceDocument(name=name, kind=kind, text=text, sha256=digest,
                          byte_size=len(data), warnings=warnings)


def create_url_reference(url: str) -> SourceDocument:
    safe_url = validate_source_url(url)
    digest = hashlib.sha256(safe_url.encode("utf-8")).hexdigest()
    return SourceDocument(
        name=urlsplit(safe_url).hostname or safe_url,
        kind="url",
        text="",
        sha256=digest,
        byte_size=len(safe_url.encode("utf-8")),
        source_url=safe_url,
    )
