from __future__ import annotations

import hashlib
import html
import re
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import urlsplit


MAX_SOURCE_BYTES = 5 * 1024 * 1024
MAX_AUDIO_BYTES = 250 * 1024 * 1024
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".html", ".htm", ".srt", ".vtt"}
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

    def to_dict(self) -> dict:
        return asdict(self)


class _TextHTMLParser(HTMLParser):
    BLOCK_TAGS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def _append_boundary(self):
        # Adjacent block tags (for example </h1><p>) share one separator.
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

    if suffix in TEXT_EXTENSIONS:
        raw = _decode(data)
        if suffix in {".html", ".htm"}:
            parser = _TextHTMLParser()
            parser.feed(raw)
            raw = html.unescape("".join(parser.parts))
        elif suffix in {".srt", ".vtt"}:
            raw = _clean_subtitles(raw)
        text = normalize_text(raw)
        if not text:
            raise ValueError("Không tìm thấy nội dung văn bản có thể sử dụng trong file.")
        kind = "subtitle" if suffix in {".srt", ".vtt"} else "text"
    elif suffix in AUDIO_EXTENSIONS:
        text, kind = "", "audio"
    elif suffix in VIDEO_EXTENSIONS:
        text, kind = "", "video"
    else:
        supported = ", ".join(sorted(TEXT_EXTENSIONS | AUDIO_EXTENSIONS | VIDEO_EXTENSIONS))
        raise ValueError(f"Định dạng chưa hỗ trợ: {suffix or '(không có phần mở rộng)'}. Hỗ trợ: {supported}")

    return SourceDocument(name=name, kind=kind, text=text, sha256=digest, byte_size=len(data))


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
