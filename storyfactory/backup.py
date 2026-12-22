"""Validated ZIP backup/restore for Story Factory local data; excludes credentials."""
from __future__ import annotations
import hashlib, json, os, shutil, sqlite3, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath

FORMAT_VERSION = 1
DB_ARCHIVE_PATH = "database/storyfactory.sqlite3"
STYLE_ARCHIVE_PATH = "config/global_style/style_bible.md"
MANIFEST_PATH = "manifest.json"
MEDIA_ARCHIVE_PREFIX = "media/sources/"
AUDIO_ARCHIVE_PREFIX = "audio/productions/"
MAX_ARCHIVE_BYTES = 4 * 1024 * 1024 * 1024

def _sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def _sqlite_snapshot(source, destination):
    source, destination = Path(source), Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.exists():
        src = sqlite3.connect(str(source))
        dst = sqlite3.connect(str(destination))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
    else:
        empty = sqlite3.connect(str(destination))
        empty.close()

def create_backup(db_path, style_path, backup_dir=None, media_dir=None, audio_dir=None):
    """Create a consistent SQLite snapshot and Global Style copy, never API keys."""
    db_path, style_path = Path(db_path), Path(style_path)
    backup_dir = Path(backup_dir) if backup_dir else db_path.parent / "backups"
    media_dir = Path(media_dir) if media_dir else db_path.parent / "sources"
    audio_dir = Path(audio_dir) if audio_dir else db_path.parent / "audio_productions"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = backup_dir / f"storyfactory-backup-{stamp}.zip"
    with tempfile.TemporaryDirectory(prefix="storyfactory-backup-") as td:
        temp = Path(td)
        db_copy, style_copy = temp / "database.sqlite3", temp / "style_bible.md"
        _sqlite_snapshot(db_path, db_copy)
        style_bytes = style_path.read_bytes() if style_path.exists() else b""
        style_copy.write_bytes(style_bytes)
        media_files = {}
        if media_dir.exists():
            for media_file in sorted(p for p in media_dir.rglob("*") if p.is_file()):
                relative = media_file.relative_to(media_dir.parent).as_posix()
                archive_name = "media/" + relative
                media_files[archive_name] = _sha256(media_file)
        audio_files = {}
        if audio_dir.exists():
            for audio_file in sorted(p for p in audio_dir.rglob("*") if p.is_file()):
                relative = audio_file.relative_to(audio_dir).as_posix()
                archive_name = AUDIO_ARCHIVE_PREFIX + relative
                audio_files[archive_name] = _sha256(audio_file)
        manifest = {
            "format": "storyfactory-backup", "format_version": FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "database_sha256": _sha256(db_copy),
            "style_sha256": hashlib.sha256(style_bytes).hexdigest(),
            "media_files": media_files,
            "audio_files": audio_files,
        }
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(db_copy, DB_ARCHIVE_PATH)
            z.write(style_copy, STYLE_ARCHIVE_PATH)
            for archive_name in media_files:
                source_file = media_dir.parent / archive_name.removeprefix("media/")
                z.write(source_file, archive_name)
            for archive_name in audio_files:
                source_file = audio_dir / archive_name.removeprefix(AUDIO_ARCHIVE_PREFIX)
                z.write(source_file, archive_name)
            z.writestr(MANIFEST_PATH, json.dumps(manifest, ensure_ascii=False, indent=2))
    return target

def _validate_archive(archive_path, temp_dir):
    try:
        with zipfile.ZipFile(archive_path) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            required = {DB_ARCHIVE_PATH, STYLE_ARCHIVE_PATH, MANIFEST_PATH}
            if not required.issubset(names):
                raise ValueError("Backup thiếu database, Global Style hoặc manifest.")
            if len(names) != len(set(names)):
                raise ValueError("Backup có tên tệp trùng lặp.")
            if any(PurePosixPath(n).is_absolute() or PureWindowsPath(n).is_absolute()
                   or ".." in PurePosixPath(n).parts or ".." in PureWindowsPath(n).parts
                   or "\\" in n for n in names):
                raise ValueError("Backup chứa đường dẫn không an toàn.")
            if sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
                raise ValueError("Backup vượt giới hạn dung lượng.")
            manifest = json.loads(z.read(MANIFEST_PATH).decode("utf-8"))
            if manifest.get("format") != "storyfactory-backup" or manifest.get("format_version") != FORMAT_VERSION:
                raise ValueError("Định dạng hoặc phiên bản backup không được hỗ trợ.")
            db_out, style_out = Path(temp_dir) / "restore.sqlite3", Path(temp_dir) / "style_bible.md"
            media_out = Path(temp_dir) / "media"
            audio_out = Path(temp_dir) / "audio_productions"
            db_out.write_bytes(z.read(DB_ARCHIVE_PATH))
            style_out.write_bytes(z.read(STYLE_ARCHIVE_PATH))
            media_manifest = manifest.get("media_files", {})
            if not isinstance(media_manifest, dict):
                raise ValueError("Manifest media không hợp lệ.")
            archived_media = {n for n in names if n.startswith("media/")}
            if archived_media != set(media_manifest):
                raise ValueError("Danh sách media trong backup không khớp manifest.")
            for archive_name, expected_hash in media_manifest.items():
                if not archive_name.startswith(MEDIA_ARCHIVE_PREFIX):
                    raise ValueError("Backup chứa media ngoài thư mục sources.")
                relative = archive_name.removeprefix("media/")
                target = (media_out / relative).resolve()
                if media_out.resolve() not in target.parents:
                    raise ValueError("Đường dẫn media trong backup không an toàn.")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(archive_name))
                if _sha256(target) != expected_hash:
                    raise ValueError("Media trong backup không khớp checksum.")
            audio_manifest = manifest.get("audio_files", {})
            if not isinstance(audio_manifest, dict):
                raise ValueError("Manifest audio không hợp lệ.")
            archived_audio = {n for n in names if n.startswith("audio/")}
            if archived_audio != set(audio_manifest):
                raise ValueError("Danh sách audio trong backup không khớp manifest.")
            for archive_name, expected_hash in audio_manifest.items():
                if not archive_name.startswith(AUDIO_ARCHIVE_PREFIX):
                    raise ValueError("Backup chứa audio ngoài thư mục audio/productions.")
                relative = archive_name.removeprefix(AUDIO_ARCHIVE_PREFIX)
                target = (audio_out / relative).resolve()
                if audio_out.resolve() not in target.parents:
                    raise ValueError("Đường dẫn audio trong backup không an toàn.")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(archive_name))
                if _sha256(target) != expected_hash:
                    raise ValueError("Audio trong backup không khớp checksum.")
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("File backup không hợp lệ hoặc bị hỏng.") from exc
    if _sha256(db_out) != manifest.get("database_sha256"):
        raise ValueError("Database trong backup không khớp checksum.")
    if hashlib.sha256(style_out.read_bytes()).hexdigest() != manifest.get("style_sha256"):
        raise ValueError("Global Style trong backup không khớp checksum.")
    conn = None
    try:
        conn = sqlite3.connect(str(db_out))
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Database backup không vượt qua integrity_check.")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"projects", "stories", "chapters"}.issubset(tables):
            raise ValueError("Database backup thiếu bảng dữ liệu cốt lõi.")
        if conn.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Database backup có lỗi liên kết dữ liệu.")
    except sqlite3.DatabaseError as exc:
        raise ValueError("Database trong backup không đọc được.") from exc
    finally:
        if conn is not None:
            conn.close()
    return db_out, style_out, media_out, audio_out

def _restore_database_snapshot(source, destination):
    """Restore through SQLite's backup API; safe when other connections hold the file."""
    src = sqlite3.connect(str(source), timeout=30)
    dst = sqlite3.connect(str(destination), timeout=30)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

def restore_backup(archive_path, db_path, style_path, backup_dir=None):
    """Validate, create pre-restore safety backup, then restore with rollback on failure."""
    archive_path, db_path, style_path = Path(archive_path), Path(db_path), Path(style_path)
    if not archive_path.is_file():
        raise FileNotFoundError(archive_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    style_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="storyfactory-restore-") as td:
        temp = Path(td)
        staged_db, staged_style, staged_media, staged_audio = _validate_archive(archive_path, temp)
        safety_backup = create_backup(db_path, style_path, backup_dir)
        rollback_db = temp / "rollback.sqlite3"
        had_db, had_style = db_path.exists(), style_path.exists()
        if had_db:
            _sqlite_snapshot(db_path, rollback_db)
        rollback_style = temp / "rollback-style.md"
        if had_style:
            shutil.copy2(style_path, rollback_style)
        style_stage = style_path.with_name(style_path.name + ".restore-tmp")
        audio_rollback = []
        try:
            shutil.copy2(staged_style, style_stage)
            os.replace(style_stage, style_path)
            # Audio files use content-addressed names; copying them before the DB restore
            # can only create harmless orphans if the DB restore subsequently fails.
            if staged_media.exists():
                for media_file in staged_media.rglob("*"):
                    if media_file.is_file():
                        relative = media_file.relative_to(staged_media)
                        target_media = db_path.parent / relative
                        target_media.parent.mkdir(parents=True, exist_ok=True)
                        if not target_media.exists() or _sha256(target_media) != _sha256(media_file):
                            staged_target = target_media.with_name(target_media.name + ".restore-tmp")
                            shutil.copy2(media_file, staged_target)
                            os.replace(staged_target, target_media)
            if staged_audio.exists():
                for audio_file in staged_audio.rglob("*"):
                    if audio_file.is_file():
                        relative = audio_file.relative_to(staged_audio)
                        target_audio = db_path.parent / "audio_productions" / relative
                        target_audio.parent.mkdir(parents=True, exist_ok=True)
                        if not target_audio.exists() or _sha256(target_audio) != _sha256(audio_file):
                            rollback_copy = None
                            if target_audio.exists():
                                rollback_copy = temp / "audio_rollback" / relative
                                rollback_copy.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copy2(target_audio, rollback_copy)
                            audio_rollback.append((target_audio, rollback_copy))
                            staged_target = target_audio.with_name(target_audio.name + ".restore-tmp")
                            try:
                                shutil.copy2(audio_file, staged_target)
                                os.replace(staged_target, target_audio)
                            finally:
                                staged_target.unlink(missing_ok=True)
            _restore_database_snapshot(staged_db, db_path)
        except Exception:
            style_stage.unlink(missing_ok=True)
            if had_style:
                rollback_style_stage = style_path.with_name(style_path.name + ".rollback-tmp")
                shutil.copy2(rollback_style, rollback_style_stage)
                os.replace(rollback_style_stage, style_path)
            else:
                style_path.unlink(missing_ok=True)
            if had_db:
                _restore_database_snapshot(rollback_db, db_path)
            else:
                db_path.unlink(missing_ok=True)
            for target_audio, rollback_copy in reversed(audio_rollback):
                if rollback_copy and rollback_copy.exists():
                    target_audio.parent.mkdir(parents=True, exist_ok=True)
                    rollback_stage = target_audio.with_name(target_audio.name + ".rollback-tmp")
                    shutil.copy2(rollback_copy, rollback_stage)
                    os.replace(rollback_stage, target_audio)
                else:
                    target_audio.unlink(missing_ok=True)
            raise
    return safety_backup
