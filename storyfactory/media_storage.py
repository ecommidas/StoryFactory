"""Safe storage for source media kept outside the SQLite database."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
MAX_AUDIO_BYTES = 250 * 1024 * 1024


def store_audio_file(data_root: str | Path, project_id: int, filename: str,
                     data: bytes, expected_sha256: str = "",
                     max_bytes: int = MAX_AUDIO_BYTES) -> str:
    if not isinstance(data, bytes) or not data:
        raise ValueError("File audio trống hoặc không hợp lệ.")
    if len(data) > max_bytes:
        raise ValueError(f"File audio vượt giới hạn {max_bytes // (1024 * 1024)} MB.")
    name = PurePosixPath((filename or "").replace("\\", "/")).name
    suffix = Path(name).suffix.lower()
    if suffix not in AUDIO_EXTENSIONS:
        raise ValueError("Định dạng audio chưa được hỗ trợ.")
    digest = hashlib.sha256(data).hexdigest()
    if expected_sha256 and digest != expected_sha256:
        raise ValueError("Checksum audio không khớp nội dung nguồn.")
    project_id = int(project_id)
    if project_id <= 0:
        raise ValueError("Project ID không hợp lệ.")
    root = Path(data_root).resolve()
    folder = (root / "sources" / str(project_id)).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    target = (folder / f"{digest}{suffix}").resolve()
    if root not in target.parents:
        raise ValueError("Đường dẫn media không an toàn.")
    if not target.exists():
        temporary = target.with_suffix(target.suffix + ".tmp")
        try:
            temporary.write_bytes(data)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    return target.relative_to(root).as_posix()


def resolve_media_path(data_root: str | Path, relative_path: str) -> Path:
    root = Path(data_root).resolve()
    rel = PurePosixPath(str(relative_path or ""))
    if not relative_path or rel.is_absolute() or ".." in rel.parts or "\\" in str(relative_path):
        raise ValueError("Đường dẫn media không hợp lệ.")
    target = (root / Path(*rel.parts)).resolve()
    if root not in target.parents or not target.is_file():
        raise FileNotFoundError("Không tìm thấy file media nguồn.")
    return target


def delete_media_file(data_root: str | Path, relative_path: str) -> bool:
    try:
        target = resolve_media_path(data_root, relative_path)
    except FileNotFoundError:
        return False
    target.unlink(missing_ok=True)
    return True
