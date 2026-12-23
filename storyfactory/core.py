from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from storyfactory.secrets import get_secret, set_secret

APP_DIR = Path(os.environ.get("STORY_FACTORY_HOME", Path(__file__).resolve().parents[1]))
STYLE_PATH = APP_DIR / "config" / "global_style" / "style_bible.md"
DB_PATH = APP_DIR / "data" / "storyfactory.sqlite3"
KEY_PATH = APP_DIR / "data" / "gemini_api_key.txt"


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, genre TEXT NOT NULL,
        premise TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, style_version TEXT NOT NULL,
        style_hash TEXT NOT NULL, style_snapshot TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS stories (
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL, title TEXT NOT NULL,
        mode TEXT NOT NULL, source_text TEXT NOT NULL DEFAULT '', source_analysis TEXT NOT NULL DEFAULT '',
        outline_json TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'draft',
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, FOREIGN KEY(project_id) REFERENCES projects(id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS benchmark_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, mode TEXT NOT NULL, premise TEXT NOT NULL,
        result_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS chapters (
        id INTEGER PRIMARY KEY AUTOINCREMENT, story_id INTEGER NOT NULL, chapter_number INTEGER NOT NULL,
        title TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '', content TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL, UNIQUE(story_id, chapter_number),
        FOREIGN KEY(story_id) REFERENCES stories(id))""")
    # Additive, idempotent schema migration. Existing project/story data is untouched.
    conn.execute("""CREATE TABLE IF NOT EXISTS generation_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER,
        story_id INTEGER,
        chapter_number INTEGER,
        task_type TEXT NOT NULL,
        provider_id TEXT NOT NULL,
        model_id TEXT NOT NULL,
        model_version TEXT,
        prompt_hash TEXT NOT NULL,
        style_hash TEXT,
        status TEXT NOT NULL,
        duration_ms INTEGER NOT NULL DEFAULT 0,
        error_message TEXT NOT NULL DEFAULT '',
        metadata_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(id),
        FOREIGN KEY(story_id) REFERENCES stories(id))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_generation_records_story ON generation_records(story_id, id DESC)")
    generation_columns = {row[1] for row in conn.execute("PRAGMA table_info(generation_records)")}
    generation_migrations = {
        "output_hash": "TEXT NOT NULL DEFAULT ''",
        "usage_json": "TEXT NOT NULL DEFAULT 'null'",
        "cost_json": "TEXT NOT NULL DEFAULT 'null'",
    }
    for column, declaration in generation_migrations.items():
        if column not in generation_columns:
            conn.execute(f"ALTER TABLE generation_records ADD COLUMN {column} {declaration}")
    project_columns = {row[1] for row in conn.execute("PRAGMA table_info(projects)")}
    project_model_migrations = {
        "ai_provider_id": "TEXT NOT NULL DEFAULT ''",
        "ai_model_id": "TEXT NOT NULL DEFAULT ''",
        "ai_model_locked_at": "TEXT NOT NULL DEFAULT ''",
    }
    for column, declaration in project_model_migrations.items():
        if column not in project_columns:
            conn.execute(f"ALTER TABLE projects ADD COLUMN {column} {declaration}")
    conn.execute("""CREATE TABLE IF NOT EXISTS project_model_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL,
        previous_provider_id TEXT NOT NULL DEFAULT '',
        previous_model_id TEXT NOT NULL DEFAULT '',
        provider_id TEXT NOT NULL,
        model_id TEXT NOT NULL,
        changed_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_project_model_history_project ON project_model_history(project_id, id DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_generation_records_created ON generation_records(created_at DESC)")
    conn.execute("""CREATE TABLE IF NOT EXISTS source_documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        kind TEXT NOT NULL,
        source_url TEXT NOT NULL DEFAULT '',
        text_content TEXT NOT NULL DEFAULT '',
        sha256 TEXT NOT NULL,
        byte_size INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(project_id) REFERENCES projects(id),
        UNIQUE(project_id, sha256))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_source_documents_project ON source_documents(project_id, id DESC)")
    source_columns = {row[1] for row in conn.execute("PRAGMA table_info(source_documents)")}
    source_migrations = {
        "media_path": "TEXT NOT NULL DEFAULT ''",
        "source_origin": "TEXT NOT NULL DEFAULT 'unknown'",
        "author_name": "TEXT NOT NULL DEFAULT ''",
        "rights_status": "TEXT NOT NULL DEFAULT 'unknown'",
        "rights_notes": "TEXT NOT NULL DEFAULT ''",
        "rights_confirmed": "INTEGER NOT NULL DEFAULT 0",
        "rights_confirmed_at": "TEXT NOT NULL DEFAULT ''",
    }
    for column, declaration in source_migrations.items():
        if column not in source_columns:
            conn.execute(f"ALTER TABLE source_documents ADD COLUMN {column} {declaration}")

    conn.execute("""CREATE TABLE IF NOT EXISTS transcription_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_document_id INTEGER NOT NULL,
        engine_id TEXT NOT NULL,
        model_id TEXT NOT NULL,
        language TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL,
        transcript_text TEXT NOT NULL DEFAULT '',
        segments_json TEXT NOT NULL DEFAULT '[]',
        duration_seconds REAL NOT NULL DEFAULT 0,
        processing_ms INTEGER NOT NULL DEFAULT 0,
        engine_version TEXT NOT NULL DEFAULT '',
        error_message TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        completed_at TEXT,
        FOREIGN KEY(source_document_id) REFERENCES source_documents(id) ON DELETE CASCADE
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transcription_source ON transcription_records(source_document_id, id DESC)")

    conn.execute("""CREATE TABLE IF NOT EXISTS story_blueprints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        story_id INTEGER NOT NULL UNIQUE,
        content_json TEXT NOT NULL,
        source_hash TEXT NOT NULL,
        style_hash TEXT NOT NULL DEFAULT '',
        provider_id TEXT NOT NULL DEFAULT '',
        model_id TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'draft',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(story_id) REFERENCES stories(id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS audio_productions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        story_id INTEGER NOT NULL,
        engine_id TEXT NOT NULL,
        service_url TEXT NOT NULL,
        job_id TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'queued',
        output_format TEXT NOT NULL DEFAULT 'mp3',
        output_path TEXT NOT NULL DEFAULT '',
        metadata_json TEXT NOT NULL DEFAULT '{}',
        error_message TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(story_id) REFERENCES stories(id)
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audio_productions_story ON audio_productions(story_id, id DESC)")
    conn.execute("""CREATE TABLE IF NOT EXISTS benchmark_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        benchmark_run_id INTEGER NOT NULL,
        stage TEXT NOT NULL,
        provider_id TEXT NOT NULL,
        model_id TEXT NOT NULL,
        model_version TEXT NOT NULL DEFAULT '',
        prompt_hash TEXT NOT NULL,
        output_hash TEXT NOT NULL DEFAULT '',
        style_hash TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL,
        duration_ms INTEGER NOT NULL DEFAULT 0,
        error_message TEXT NOT NULL DEFAULT '',
        usage_json TEXT NOT NULL DEFAULT 'null',
        cost_json TEXT NOT NULL DEFAULT 'null',
        created_at TEXT NOT NULL,
        FOREIGN KEY(benchmark_run_id) REFERENCES benchmark_runs(id) ON DELETE CASCADE
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_benchmark_attempts_run ON benchmark_attempts(benchmark_run_id, id)")
    conn.execute("PRAGMA user_version = 10")
    conn.commit()
    return conn


def load_style():
    text = STYLE_PATH.read_text(encoding="utf-8")
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


def create_project(name, genre, premise, provider_id=None, model_id=None):
    style, digest = load_style()
    provider_id = str(provider_id or "").strip()
    model_id = str(model_id or "").strip()
    if bool(provider_id) != bool(model_id):
        raise ValueError("Cần cung cấp đồng thời provider và model để khóa cấu hình dự án.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO projects
            (name,genre,premise,created_at,style_version,style_hash,style_snapshot,
             ai_provider_id,ai_model_id,ai_model_locked_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (name.strip(), genre, premise.strip(), now, "1.0", digest, style,
             provider_id, model_id, now if provider_id else ""))
        project_id = int(cur.lastrowid)
        if provider_id:
            conn.execute("""INSERT INTO project_model_history
                (project_id,previous_provider_id,previous_model_id,provider_id,model_id,changed_at)
                VALUES (?,?,?,?,?,?)""",
                (project_id, "", "", provider_id, model_id, now))
        return project_id


def set_project_ai_model(project_id, provider_id, model_id, allow_change=False):
    """Lock or explicitly change the provider/model used by all AI writing tasks in a project."""
    provider_id = str(provider_id or "").strip()
    model_id = str(model_id or "").strip()
    if not provider_id or not model_id:
        raise ValueError("Provider và model không được để trống.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        row = conn.execute("SELECT ai_provider_id,ai_model_id FROM projects WHERE id=?",
                           (int(project_id),)).fetchone()
        if not row:
            raise ValueError("Không tìm thấy dự án.")
        previous_provider = row["ai_provider_id"] or ""
        previous_model = row["ai_model_id"] or ""
        if previous_provider == provider_id and previous_model == model_id:
            current = conn.execute("SELECT * FROM projects WHERE id=?", (int(project_id),)).fetchone()
            return dict(current)
        if previous_provider and not allow_change:
            raise ValueError("Dự án đã khóa model. Cần xác nhận rõ ràng trước khi thay đổi.")
        conn.execute("""UPDATE projects
            SET ai_provider_id=?,ai_model_id=?,ai_model_locked_at=? WHERE id=?""",
            (provider_id, model_id, now, int(project_id)))
        conn.execute("""INSERT INTO project_model_history
            (project_id,previous_provider_id,previous_model_id,provider_id,model_id,changed_at)
            VALUES (?,?,?,?,?,?)""",
            (int(project_id), previous_provider, previous_model, provider_id, model_id, now))
    return get_project(project_id)


def list_project_model_history(project_id):
    with connect() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM project_model_history WHERE project_id=? ORDER BY id DESC",
            (int(project_id),))]


def list_projects():
    with connect() as conn:
        return list(conn.execute("SELECT * FROM projects ORDER BY id DESC"))


def get_project(project_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        return dict(row) if row else None


def create_story(project_id, title, mode, source_text=""):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO stories (project_id,title,mode,source_text,created_at,updated_at) VALUES (?,?,?,?,?,?)",
            (project_id, title.strip() or "Truyện chưa đặt tên", mode, source_text, now, now))
        return int(cur.lastrowid)


def list_stories(project_id=None):
    with connect() as conn:
        rows = (conn.execute("SELECT * FROM stories ORDER BY id DESC") if project_id is None else
                conn.execute("SELECT * FROM stories WHERE project_id=? ORDER BY id DESC", (project_id,)))
        return [dict(row) for row in rows]


def get_story(story_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM stories WHERE id=?", (story_id,)).fetchone()
        return dict(row) if row else None


def update_story_source(story_id, source_text):
    with connect() as conn:
        conn.execute("UPDATE stories SET source_text=?, updated_at=? WHERE id=?",
                     (source_text, datetime.now(timezone.utc).isoformat(), story_id))


def update_story_analysis(story_id, analysis):
    with connect() as conn:
        conn.execute("UPDATE stories SET source_analysis=?, updated_at=? WHERE id=?",
                     (analysis, datetime.now(timezone.utc).isoformat(), story_id))


def update_story_outline(story_id, outline_json, title=None):
    with connect() as conn:
        if title:
            conn.execute("UPDATE stories SET outline_json=?, title=?, status='outlined', updated_at=? WHERE id=?",
                         (outline_json, title, datetime.now(timezone.utc).isoformat(), story_id))
        else:
            conn.execute("UPDATE stories SET outline_json=?, status='outlined', updated_at=? WHERE id=?",
                         (outline_json, datetime.now(timezone.utc).isoformat(), story_id))


def save_chapter(story_id, number, title, summary, content):
    with connect() as conn:
        conn.execute("""INSERT INTO chapters (story_id,chapter_number,title,summary,content,updated_at)
            VALUES (?,?,?,?,?,?) ON CONFLICT(story_id,chapter_number) DO UPDATE SET
            title=excluded.title, summary=excluded.summary, content=excluded.content, updated_at=excluded.updated_at""",
            (story_id, number, title, summary, content, datetime.now(timezone.utc).isoformat()))


def list_chapters(story_id):
    with connect() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM chapters WHERE story_id=? ORDER BY chapter_number", (story_id,))]


def save_api_key(api_key):
    value = api_key.strip()
    if not value:
        raise ValueError("API key trống.")
    set_secret("gemini", value)
    # Remove legacy plaintext key only after successful credential-store write.
    if KEY_PATH.exists():
        KEY_PATH.unlink()


def load_api_key():
    protected = get_secret("gemini")
    if protected:
        return protected
    # Backward compatibility for existing portable installs. Saving the key again
    # migrates it to the OS credential store and removes this legacy file.
    if KEY_PATH.exists():
        try:
            return KEY_PATH.read_text(encoding="utf-8").strip()
        except OSError:
            pass
    return os.environ.get("GEMINI_API_KEY", "").strip()



def record_generation(*, task_type, provider_id, model_id, prompt_hash, status,
                      duration_ms=0, project_id=None, story_id=None, chapter_number=None,
                      style_hash=None, model_version=None, output_hash="", usage=None, cost=None,
                      error_message="", metadata=None):
    """Persist safe generation telemetry; never store prompts, outputs, or credentials."""
    safe_error = str(error_message or "")[:1000]
    safe_metadata = metadata if isinstance(metadata, dict) else {}
    usage_payload = usage if isinstance(usage, dict) else None
    cost_payload = cost if isinstance(cost, dict) else None
    with connect() as conn:
        cur = conn.execute("""INSERT INTO generation_records
            (project_id,story_id,chapter_number,task_type,provider_id,model_id,model_version,
             prompt_hash,output_hash,style_hash,status,duration_ms,error_message,
             metadata_json,usage_json,cost_json,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (project_id, story_id, chapter_number, str(task_type), str(provider_id), str(model_id),
             model_version, str(prompt_hash), str(output_hash or ""), style_hash, str(status),
             max(0, int(duration_ms)), safe_error, json.dumps(safe_metadata, ensure_ascii=False),
             json.dumps(usage_payload, ensure_ascii=False), json.dumps(cost_payload, ensure_ascii=False),
             datetime.now(timezone.utc).isoformat()))
        return int(cur.lastrowid)

def list_generation_records(story_id=None, limit=100):
    with connect() as conn:
        if story_id is None:
            rows = conn.execute("SELECT * FROM generation_records ORDER BY id DESC LIMIT ?", (int(limit),))
        else:
            rows = conn.execute("SELECT * FROM generation_records WHERE story_id=? ORDER BY id DESC LIMIT ?",
                                (int(story_id), int(limit)))
        return [dict(row) for row in rows]


def diagnose(text):
    words = re.findall(r"\b[\wÀ-ỹ]+\b", text, flags=re.UNICODE)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]
    notes = []
    if not text.strip():
        notes.append("Chưa có văn bản để đánh giá.")
    if len(words) < 100:
        notes.append("Mẫu ngắn: cần khoảng 100 từ trở lên để chẩn đoán có ý nghĩa.")
    if sentences:
        avg = sum(len(re.findall(r"\S+", s)) for s in sentences) / len(sentences)
        if avg > 30:
            notes.append("Câu có xu hướng dài; hãy kiểm tra khả năng đọc thành tiếng.")
        elif avg < 6:
            notes.append("Câu khá ngắn; kiểm tra nhịp văn có bị vụn hay không.")
    if len(re.findall(r"\b(tuy nhiên|bỗng nhiên|đột nhiên|lúc này)\b", text.lower())) >= 4:
        notes.append("Một số cụm chuyển ý có thể đang lặp lại.")
    return {"word_count": len(words), "sentence_count": len(sentences), "notes": notes}


def save_benchmark_run(mode, premise, result_json):
    payload = json.loads(result_json) if isinstance(result_json, str) else result_json
    if not isinstance(payload, dict):
        raise ValueError("Kết quả benchmark phải là JSON object.")
    attempts = payload.get("attempts", [])
    if not isinstance(attempts, list):
        raise ValueError("Danh sách benchmark attempts không hợp lệ.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        cur = conn.execute("INSERT INTO benchmark_runs (mode,premise,result_json,created_at) VALUES (?,?,?,?)",
            (str(mode), str(premise), json.dumps(payload, ensure_ascii=False), now))
        run_id = int(cur.lastrowid)
        for item in attempts:
            if not isinstance(item, dict):
                continue
            provider = str(item.get("provider", ""))[:100]
            model = str(item.get("model", ""))[:255]
            prompt_hash = str(item.get("prompt_hash", ""))
            if not provider or not model or len(prompt_hash) != 64:
                continue
            usage = item.get("usage")
            cost = item.get("cost")
            conn.execute("""INSERT INTO benchmark_attempts
                (benchmark_run_id,stage,provider_id,model_id,model_version,prompt_hash,
                 output_hash,style_hash,status,duration_ms,error_message,usage_json,cost_json,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (run_id, str(item.get("stage", "generation"))[:80], provider, model,
                 str(item.get("model_version", model))[:255], prompt_hash,
                 str(item.get("output_hash", "")), str(item.get("style_hash", payload.get("style_hash", ""))),
                 str(item.get("status", "unknown"))[:30], max(0, int(item.get("duration_ms", 0) or 0)),
                 str(item.get("error", ""))[:1000], json.dumps(usage, ensure_ascii=False),
                 json.dumps(cost, ensure_ascii=False), now))
        return run_id


def list_benchmark_runs(limit=30):
    with connect() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM benchmark_runs ORDER BY id DESC LIMIT ?", (int(limit),))]


def list_benchmark_attempts(benchmark_run_id):
    with connect() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM benchmark_attempts WHERE benchmark_run_id=? ORDER BY id",
            (int(benchmark_run_id),))]


def add_source_document(project_id, document):
    """Save a parsed source; return (id, created). Duplicate hashes are project-scoped."""
    required = ("name", "kind", "sha256")
    if not isinstance(document, dict) or any(not document.get(k) for k in required):
        raise ValueError("Thông tin nguồn không hợp lệ.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        project = conn.execute("SELECT id FROM projects WHERE id=?", (int(project_id),)).fetchone()
        if not project:
            raise ValueError("Không tìm thấy dự án.")
        existing = conn.execute(
            "SELECT id FROM source_documents WHERE project_id=? AND sha256=?",
            (int(project_id), str(document["sha256"]))).fetchone()
        if existing:
            return int(existing["id"]), False
        cur = conn.execute("""INSERT INTO source_documents
            (project_id,name,kind,source_url,text_content,sha256,byte_size,created_at,updated_at,media_path)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (int(project_id), str(document["name"])[:255], str(document["kind"]),
             str(document.get("source_url", "")), str(document.get("text", "")),
             str(document["sha256"]), max(0, int(document.get("byte_size", 0))), now, now,
             str(document.get("media_path", ""))))
        return int(cur.lastrowid), True


def list_source_documents(project_id):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM source_documents WHERE project_id=? ORDER BY id DESC",
            (int(project_id),))
        return [dict(row) for row in rows]


def get_source_document(source_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM source_documents WHERE id=?", (int(source_id),)).fetchone()
        return dict(row) if row else None


def update_source_document_text(source_id, text_content):
    with connect() as conn:
        cur = conn.execute(
            "UPDATE source_documents SET text_content=?, updated_at=? WHERE id=?",
            (str(text_content), datetime.now(timezone.utc).isoformat(), int(source_id)))
        return cur.rowcount > 0


def delete_source_document(source_id):
    with connect() as conn:
        conn.execute("DELETE FROM transcription_records WHERE source_document_id=?", (int(source_id),))
        cur = conn.execute("DELETE FROM source_documents WHERE id=?", (int(source_id),))
        return cur.rowcount > 0

SOURCE_RIGHTS_STATUSES = {"unknown", "owned", "licensed", "public_domain", "permission_pending", "prohibited"}
SOURCE_ORIGINS = {"unknown", "original", "user_upload", "website", "book", "audiobook", "video", "other"}


def update_source_rights(source_id, *, source_origin="unknown", author_name="",
                         rights_status="unknown", rights_notes="", rights_confirmed=False):
    """Persist source provenance and an explicit user rights/permission attestation."""
    origin = str(source_origin or "unknown").strip().lower()
    status = str(rights_status or "unknown").strip().lower()
    if origin not in SOURCE_ORIGINS:
        raise ValueError("Nguồn gốc tài liệu không hợp lệ.")
    if status not in SOURCE_RIGHTS_STATUSES:
        raise ValueError("Trạng thái quyền sử dụng không hợp lệ.")
    confirmed = bool(rights_confirmed)
    if confirmed and status not in {"owned", "licensed", "public_domain"}:
        raise ValueError("Chỉ xác nhận quyền khi nguồn thuộc sở hữu, được cấp phép hoặc đã xác minh thuộc phạm vi công cộng.")
    now = datetime.now(timezone.utc).isoformat() if confirmed else ""
    with connect() as conn:
        cur = conn.execute("""UPDATE source_documents SET source_origin=?, author_name=?,
            rights_status=?, rights_notes=?, rights_confirmed=?, rights_confirmed_at=?, updated_at=?
            WHERE id=?""",
            (origin, str(author_name or "").strip()[:255], status,
             str(rights_notes or "").strip()[:2000], int(confirmed), now,
             datetime.now(timezone.utc).isoformat(), int(source_id)))
        return cur.rowcount > 0




def save_story_blueprint(story_id, content_json, source_hash, style_hash="",
                         provider_id="", model_id="", status="draft"):
    if status not in {"draft", "approved"}:
        raise ValueError("Trạng thái Blueprint không hợp lệ.")
    payload = json.loads(content_json) if isinstance(content_json, str) else content_json
    if not isinstance(payload, dict):
        raise ValueError("Story Blueprint phải là JSON object.")
    serialized = json.dumps(payload, ensure_ascii=False)
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        conn.execute("""INSERT INTO story_blueprints
            (story_id,content_json,source_hash,style_hash,provider_id,model_id,status,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(story_id) DO UPDATE SET
            content_json=excluded.content_json, source_hash=excluded.source_hash,
            style_hash=excluded.style_hash, provider_id=excluded.provider_id,
            model_id=excluded.model_id, status=excluded.status, updated_at=excluded.updated_at""",
            (int(story_id), serialized, str(source_hash), str(style_hash),
             str(provider_id), str(model_id), status, now, now))
        row = conn.execute("SELECT * FROM story_blueprints WHERE story_id=?", (int(story_id),)).fetchone()
        return dict(row)


def get_story_blueprint(story_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM story_blueprints WHERE story_id=?", (int(story_id),)).fetchone()
        return dict(row) if row else None



def create_transcription_record(source_document_id, engine_id, model_id, language=""):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        source = conn.execute("SELECT id,kind FROM source_documents WHERE id=?", (int(source_document_id),)).fetchone()
        if not source or source["kind"] != "audio":
            raise ValueError("Không tìm thấy nguồn audio hợp lệ.")
        cur = conn.execute("""INSERT INTO transcription_records
            (source_document_id,engine_id,model_id,language,status,created_at)
            VALUES (?,?,?,?,?,?)""",
            (int(source_document_id), str(engine_id), str(model_id), str(language or ""), "running", now))
        return int(cur.lastrowid)


def finish_transcription_record(record_id, result, processing_ms):
    now = datetime.now(timezone.utc).isoformat()
    payload = result.to_dict() if hasattr(result, "to_dict") else dict(result)
    with connect() as conn:
        conn.execute("""UPDATE transcription_records SET status='success', transcript_text=?,
            segments_json=?, language=?, duration_seconds=?, processing_ms=?, engine_version=?,
            error_message='', completed_at=? WHERE id=?""",
            (str(payload.get("text", "")), json.dumps(payload.get("segments") or [], ensure_ascii=False),
             str(payload.get("language", "")), float(payload.get("duration_seconds", 0) or 0),
             max(0, int(processing_ms)), str(payload.get("engine_version", "")), now, int(record_id)))
        row = conn.execute("SELECT * FROM transcription_records WHERE id=?", (int(record_id),)).fetchone()
        return dict(row) if row else None


def fail_transcription_record(record_id, error, processing_ms=0):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        conn.execute("""UPDATE transcription_records SET status='error', error_message=?,
            processing_ms=?, completed_at=? WHERE id=?""",
            (str(error)[:2000], max(0, int(processing_ms)), now, int(record_id)))
        row = conn.execute("SELECT * FROM transcription_records WHERE id=?", (int(record_id),)).fetchone()
        return dict(row) if row else None


def list_transcription_records(source_document_id):
    with connect() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM transcription_records WHERE source_document_id=? ORDER BY id DESC",
            (int(source_document_id),))]



def create_audio_production(story_id, engine_id, service_url, job_id="", status="queued",
                            output_format="mp3", output_path="", metadata=None):
    if status not in {"queued", "running", "completed", "error", "cancelled"}:
        raise ValueError("Trạng thái audio production không hợp lệ.")
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        if not conn.execute("SELECT id FROM stories WHERE id=?", (int(story_id),)).fetchone():
            raise ValueError("Không tìm thấy bản thảo.")
        cur = conn.execute("""INSERT INTO audio_productions
            (story_id,engine_id,service_url,job_id,status,output_format,output_path,metadata_json,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (int(story_id), str(engine_id), str(service_url), str(job_id), status,
             str(output_format), str(output_path or ""), json.dumps(metadata or {}, ensure_ascii=False), now, now))
        return int(cur.lastrowid)


def update_audio_production(production_id, *, job_id=None, status=None, output_path=None,
                            error_message=None, metadata=None):
    allowed = {"queued", "running", "completed", "error", "cancelled"}
    if status is not None and status not in allowed:
        raise ValueError("Trạng thái audio production không hợp lệ.")
    fields, values = [], []
    for key, value in (("job_id", job_id), ("status", status),
                       ("output_path", output_path), ("error_message", error_message)):
        if value is not None:
            fields.append(f"{key}=?")
            values.append(str(value))
    if metadata is not None:
        fields.append("metadata_json=?")
        values.append(json.dumps(metadata, ensure_ascii=False))
    if not fields:
        return False
    fields.append("updated_at=?")
    values.extend([datetime.now(timezone.utc).isoformat(), int(production_id)])
    with connect() as conn:
        cur = conn.execute(f"UPDATE audio_productions SET {', '.join(fields)} WHERE id=?", values)
        return cur.rowcount > 0


def list_audio_productions(story_id=None, limit=50):
    with connect() as conn:
        if story_id is None:
            rows = conn.execute("SELECT * FROM audio_productions ORDER BY id DESC LIMIT ?", (int(limit),))
        else:
            rows = conn.execute(
                "SELECT * FROM audio_productions WHERE story_id=? ORDER BY id DESC LIMIT ?",
                (int(story_id), int(limit)))
        return [dict(row) for row in rows]
