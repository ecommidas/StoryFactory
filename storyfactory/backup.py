"""Validated ZIP backup/restore for Story Factory local data; excludes credentials."""
from __future__ import annotations
import hashlib, json, os, shutil, sqlite3, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path

FORMAT_VERSION = 1
DB_ARCHIVE_PATH = "database/storyfactory.sqlite3"
STYLE_ARCHIVE_PATH = "config/global_style/style_bible.md"
MANIFEST_PATH = "manifest.json"
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024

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

def create_backup(db_path, style_path, backup_dir=None):
    """Create a consistent SQLite snapshot and Global Style copy, never API keys."""
    db_path, style_path = Path(db_path), Path(style_path)
    backup_dir = Path(backup_dir) if backup_dir else db_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = backup_dir / f"storyfactory-backup-{stamp}.zip"
    with tempfile.TemporaryDirectory(prefix="storyfactory-backup-") as td:
        temp = Path(td)
        db_copy, style_copy = temp / "database.sqlite3", temp / "style_bible.md"
        _sqlite_snapshot(db_path, db_copy)
        style_bytes = style_path.read_bytes() if style_path.exists() else b""
        style_copy.write_bytes(style_bytes)
        manifest = {
            "format": "storyfactory-backup", "format_version": FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "database_sha256": _sha256(db_copy),
            "style_sha256": hashlib.sha256(style_bytes).hexdigest(),
        }
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(db_copy, DB_ARCHIVE_PATH)
            z.write(style_copy, STYLE_ARCHIVE_PATH)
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
            if any(Path(n).is_absolute() or ".." in Path(n).parts or "\\\\" in n for n in names):
                raise ValueError("Backup chứa đường dẫn không an toàn.")
            if sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
                raise ValueError("Backup vượt giới hạn dung lượng.")
            manifest = json.loads(z.read(MANIFEST_PATH).decode("utf-8"))
            if manifest.get("format") != "storyfactory-backup" or manifest.get("format_version") != FORMAT_VERSION:
                raise ValueError("Định dạng hoặc phiên bản backup không được hỗ trợ.")
            db_out, style_out = Path(temp_dir) / "restore.sqlite3", Path(temp_dir) / "style_bible.md"
            db_out.write_bytes(z.read(DB_ARCHIVE_PATH))
            style_out.write_bytes(z.read(STYLE_ARCHIVE_PATH))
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
    return db_out, style_out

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
        staged_db, staged_style = _validate_archive(archive_path, temp)
        safety_backup = create_backup(db_path, style_path, backup_dir)
        rollback_db = temp / "rollback.sqlite3"
        had_db, had_style = db_path.exists(), style_path.exists()
        if had_db:
            _sqlite_snapshot(db_path, rollback_db)
        rollback_style = temp / "rollback-style.md"
        if had_style:
            shutil.copy2(style_path, rollback_style)
        style_stage = style_path.with_name(style_path.name + ".restore-tmp")
        try:
            shutil.copy2(staged_style, style_stage)
            os.replace(style_stage, style_path)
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
            raise
    return safety_backup
