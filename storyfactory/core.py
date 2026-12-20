from __future__ import annotations
import hashlib, os, re, sqlite3
from datetime import datetime, timezone
from pathlib import Path
APP_DIR = Path(os.environ.get('STORY_FACTORY_HOME', Path(__file__).resolve().parents[1]))
STYLE_PATH = APP_DIR / 'config' / 'global_style' / 'style_bible.md'
DB_PATH = APP_DIR / 'data' / 'storyfactory.sqlite3'
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH); conn.row_factory = sqlite3.Row
    conn.execute('''CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, genre TEXT NOT NULL, premise TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, style_version TEXT NOT NULL, style_hash TEXT NOT NULL, style_snapshot TEXT NOT NULL)''')
    conn.commit(); return conn
def load_style():
    text = STYLE_PATH.read_text(encoding='utf-8')
    return text, hashlib.sha256(text.encode('utf-8')).hexdigest()
def create_project(name, genre, premise):
    style, digest = load_style()
    with connect() as conn:
        cur = conn.execute('INSERT INTO projects (name,genre,premise,created_at,style_version,style_hash,style_snapshot) VALUES (?,?,?,?,?,?,?)', (name.strip(), genre, premise.strip(), datetime.now(timezone.utc).isoformat(), '1.0', digest, style))
        return int(cur.lastrowid)
def list_projects():
    with connect() as conn: return list(conn.execute('SELECT * FROM projects ORDER BY id DESC'))
def diagnose(text):
    words = re.findall(r'\\b[\\wÀ-ỹ]+\\b', text, flags=re.UNICODE)
    sentences = [s.strip() for s in re.split(r'(?<=[.!?…])\\s+', text) if s.strip()]
    notes = []
    if not text.strip(): notes.append('Chưa có văn bản để đánh giá.')
    if len(words) < 100: notes.append('Mẫu ngắn: cần khoảng 100 từ trở lên để chẩn đoán có ý nghĩa.')
    if sentences:
        avg = sum(len(re.findall(r'\\S+', s)) for s in sentences) / len(sentences)
        if avg > 30: notes.append('Câu có xu hướng dài; hãy kiểm tra khả năng đọc thành tiếng.')
        elif avg < 6: notes.append('Câu khá ngắn; kiểm tra nhịp văn có bị vụn hay không.')
    if len(re.findall(r'\\b(tuy nhiên|bỗng nhiên|đột nhiên|lúc này)\\b', text.lower())) >= 4: notes.append('Một số cụm chuyển ý có thể đang lặp lại.')
    return {'word_count': len(words), 'sentence_count': len(sentences), 'notes': notes}
