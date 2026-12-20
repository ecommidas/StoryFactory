from __future__ import annotations
import hashlib, sqlite3, sys
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

VERSION = "0.1.0"
ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA = ROOT / "StoryFactoryData"
CONFIG = DATA / "config"
PROJECTS = DATA / "projects"
LOGS = DATA / "logs"
DB_PATH = DATA / "storyfactory.db"
BIBLE_PATH = CONFIG / "global_style_bible.md"
DEFAULT_BIBLE = """# Global Style Bible — v1.0

## Identity
A clear, emotionally engaging Vietnamese narrative voice. Natural, vivid and accessible. Consistent across genres and projects.

## Narration
- Prefer concrete actions and sensory details over abstract explanation.
- Vary sentence length while keeping prose readable aloud.
- Maintain a clear point of view and stable narrative distance.
- Let emotion emerge through choices, behavior and consequences.

## Dialogue
- Give each character a distinct intention and conversational rhythm.
- Avoid exposition disguised as dialogue.
- Use concise, natural Vietnamese speech.

## Pacing
- Every scene should change knowledge, emotion, danger or intention.
- Build tension progressively; avoid resolving major conflicts too quickly.

## Audio readability
- Favor clear referents and pronounceable wording.
- Avoid excessive nested clauses, awkward abbreviations and visually dependent cues.

## Boundaries
- Genre may change setting, plot, conflict, atmosphere and world vocabulary.
- Genre must not replace the shared narrative identity.
- Reference works may inform high-level craft principles only. Never copy passages.
- Do not imitate a specific author's distinctive style.
"""

def prepare_storage():
    for p in (DATA, CONFIG, PROJECTS, LOGS): p.mkdir(parents=True, exist_ok=True)
    if not BIBLE_PATH.exists():
        BIBLE_PATH.write_text(DEFAULT_BIBLE, encoding="utf-8")

def connect():
    c=sqlite3.connect(DB_PATH); c.row_factory=sqlite3.Row; return c

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS styles(id INTEGER PRIMARY KEY,version TEXT,content TEXT,sha TEXT,created TEXT);
        CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY,name TEXT,genre TEXT,description TEXT,style_version TEXT,style_hash TEXT,created TEXT);
        """)
        if c.execute("SELECT COUNT(*) FROM styles").fetchone()[0]==0:
            text=BIBLE_PATH.read_text(encoding="utf-8")
            c.execute("INSERT INTO styles(version,content,sha,created) VALUES(?,?,?,?)",
                ("1.0",text,hashlib.sha256(text.encode()).hexdigest(),datetime.now().isoformat(timespec="seconds")))

def current_style():
    with connect() as c: r=c.execute("SELECT * FROM styles ORDER BY id DESC LIMIT 1").fetchone()
    return r["version"],r["content"],r["sha"]

def create_project(name,genre,description=""):
    version,_,digest=current_style()
    with connect() as c:
        cur=c.execute("INSERT INTO projects(name,genre,description,style_version,style_hash,created) VALUES(?,?,?,?,?,?)",
            (name.strip(),genre.strip(),description.strip(),version,digest,datetime.now().isoformat(timespec="seconds")))
        pid=cur.lastrowid
    folder="".join(ch for ch in name if ch.isalnum() or ch in " -_").strip() or f"project-{pid}"
    (PROJECTS/f"{pid:04d}-{folder}").mkdir(parents=True,exist_ok=True)
    return pid

def list_projects():
    with connect() as c: return c.execute("SELECT * FROM projects ORDER BY id DESC").fetchall()

def save_style(text):
    with connect() as c:
        old=c.execute("SELECT version FROM styles ORDER BY id DESC LIMIT 1").fetchone()["version"]
        major,minor=old.split(".")
        version=f"{major}.{int(minor)+1}"
        digest=hashlib.sha256(text.encode()).hexdigest()
        c.execute("INSERT INTO styles(version,content,sha,created) VALUES(?,?,?,?)",
            (version,text,digest,datetime.now().isoformat(timespec="seconds")))
    BIBLE_PATH.write_text(text,encoding="utf-8")
    return version

def diagnose(text):
    words=text.split()
    sentences=[s.strip() for s in text.replace("! ", ". ").replace("? ", ". ").split(".") if s.strip()]
    notes=[]
    if len(words)<80: notes.append("Mẫu quá ngắn để đánh giá đáng tin cậy (nên dùng ít nhất 80 từ).")
    if sentences:
        avg=len(words)/len(sentences)
        if avg>32: notes.append(f"Câu trung bình dài ({avg:.1f} từ/câu); hãy kiểm tra khả năng đọc thành tiếng.")
        elif avg<5: notes.append(f"Câu trung bình rất ngắn ({avg:.1f} từ/câu); kiểm tra nhịp văn.")
    if not notes: notes.append("Không phát hiện cảnh báo heuristic cơ bản. Đây không phải điểm chất lượng AI.")
    return notes

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Story Factory  •  v{VERSION}")
        self.geometry("1100x700"); self.minsize(900,580); self.configure(bg="#101722")
        s=ttk.Style(self); s.theme_use("clam")
        s.configure(".",font=("Segoe UI",10))
        s.configure("TFrame",background="#101722"); s.configure("Panel.TFrame",background="#192433")
        s.configure("TLabel",background="#101722",foreground="#e7edf5")
        s.configure("Muted.TLabel",background="#101722",foreground="#9aabc0")
        s.configure("Title.TLabel",font=("Segoe UI",22,"bold"),foreground="#ffffff")
        s.configure("TButton",padding=(12,8))
        s.configure("Treeview",background="#192433",foreground="#e7edf5",fieldbackground="#192433",rowheight=30)
        s.configure("Treeview.Heading",background="#26364a",foreground="#ffffff")
        shell=ttk.Frame(self); shell.pack(fill="both",expand=True)
        side=ttk.Frame(shell,style="Panel.TFrame",width=205,padding=18); side.pack(side="left",fill="y"); side.pack_propagate(False)
        ttk.Label(side,text="STORY FACTORY",font=("Segoe UI",16,"bold"),background="#192433").pack(anchor="w",pady=(8,24))
        for label,fn in [("Overview",self.dashboard),("Projects",self.projects_page),("Global Style",self.style_page)]:
            ttk.Button(side,text=label,command=fn).pack(fill="x",pady=5)
        ttk.Label(side,text="LOCAL-FIRST  •  PORTABLE",background="#192433",foreground="#9aabc0").pack(side="bottom",anchor="w")
        self.body=ttk.Frame(shell,padding=28); self.body.pack(side="left",fill="both",expand=True)
        self.dashboard()

    def clear(self):
        for w in self.body.winfo_children(): w.destroy()
    def heading(self,title,sub):
        ttk.Label(self.body,text=title,style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.body,text=sub,style="Muted.TLabel").pack(anchor="w",pady=(4,22))
    def table(self,height=10):
        t=ttk.Treeview(self.body,columns=("genre","style","created"),show="headings",height=height)
        for col,title,width in [("genre","Genre",170),("style","Style snapshot",160),("created","Created",200)]:
            t.heading(col,text=title); t.column(col,width=width,anchor="w")
        for r in list_projects(): t.insert("","end",values=(r["genre"],"v"+r["style_version"],r["created"]))
        t.pack(fill="both",expand=True)
    def dashboard(self):
        self.clear(); self.heading("Overview","Không gian sáng tác tập trung với một phong cách chung.")
        version,_,sha=current_style(); rows=list_projects()
        cards=ttk.Frame(self.body); cards.pack(fill="x",pady=(0,22))
        for title,value in [("Projects",str(len(rows))),("Global Style","v"+version),("Storage","Local")]:
            box=ttk.Frame(cards,style="Panel.TFrame",padding=18); box.pack(side="left",fill="x",expand=True,padx=(0,12))
            ttk.Label(box,text=title,background="#192433",foreground="#9aabc0").pack(anchor="w")
            ttk.Label(box,text=value,font=("Segoe UI",20,"bold"),background="#192433",foreground="white").pack(anchor="w",pady=(8,0))
        ttk.Label(self.body,text="Global Style Engine",font=("Segoe UI",14,"bold")).pack(anchor="w")
        ttk.Label(self.body,text=f"Version {version}  •  SHA-256 {sha[:22]}…",style="Muted.TLabel").pack(anchor="w",pady=5)
        ttk.Label(self.body,text="One fixed house style shared by all projects. Genre can shape the world and plot, not replace narrative identity.",wraplength=800).pack(anchor="w",pady=8)
        ttk.Button(self.body,text="+  Create project",command=self.new_project).pack(anchor="w",pady=12)
        ttk.Label(self.body,text="Recent projects",font=("Segoe UI",14,"bold")).pack(anchor="w",pady=(18,8)); self.table(7)
    def projects_page(self):
        self.clear(); self.heading("Projects","Mỗi dự án lưu snapshot Global Style tại thời điểm tạo.")
        ttk.Button(self.body,text="+  Create project",command=self.new_project).pack(anchor="w",pady=(0,16)); self.table(15)
    def new_project(self):
        name=simpledialog.askstring("New project","Project name:",parent=self)
        if not name or not name.strip(): return
        genre=simpledialog.askstring("New project","Genre:",parent=self)
        if not genre or not genre.strip(): return
        desc=simpledialog.askstring("New project","Short description (optional):",parent=self) or ""
        try: create_project(name,genre,desc); self.projects_page()
        except Exception as e: messagebox.showerror("Error",str(e),parent=self)
    def style_page(self):
        self.clear(); self.heading("Global Style Bible","Mỗi lần lưu tạo phiên bản mới; dự án cũ giữ nguyên snapshot.")
        version,content,sha=current_style()
        ttk.Label(self.body,text=f"Current version: {version}  •  SHA-256: {sha[:24]}…",style="Muted.TLabel").pack(anchor="w")
        editor=tk.Text(self.body,wrap="word",undo=True,bg="#192433",fg="#e7edf5",insertbackground="white",font=("Segoe UI",11),relief="flat",padx=14,pady=14)
        editor.pack(fill="both",expand=True,pady=12); editor.insert("1.0",content)
        def save():
            value=editor.get("1.0","end-1c")
            if not value.strip(): messagebox.showwarning("Empty","Style Bible cannot be empty."); return
            if messagebox.askyesno("New version?","Create a new immutable version? Existing projects keep their snapshot."):
                v=save_style(value); messagebox.showinfo("Saved",f"Created Global Style Bible v{v}."); self.style_page()
        ttk.Button(self.body,text="Save as new version",command=save).pack(anchor="e")

def main():
    prepare_storage(); init_db(); App().mainloop()

if __name__=="__main__": main()
