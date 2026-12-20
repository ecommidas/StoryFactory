import os
import socket
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

# Windows may default to cp1252; the launcher also prints Vietnamese text.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


def _free_port(start=8765):
    requested = os.environ.get("STORY_FACTORY_PORT")
    if requested:
        return int(requested)
    for port in range(start, start + 50):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("Khong tim duoc cong trong tu 8765 den 8824.")


def main():
    root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    os.chdir(root)
    os.environ["STORY_FACTORY_HOME"] = str(root)
    os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"

    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    print("\nDang khoi dong Story Factory...")
    print(f"Neu trinh duyet khong tu mo, truy cap: {url}")
    print("Giu cua so nay mo trong khi su dung ung dung.\n")

    if os.environ.get("STORY_FACTORY_NO_BROWSER") != "1":
        threading.Timer(2.5, lambda: webbrowser.open_new_tab(url)).start()

    from streamlit.web.cli import main as streamlit_main
    sys.argv = [
        "streamlit", "run", str(root / "app.py"),
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.headless=true",
        "--server.fileWatcherType=none",
        "--browser.gatherUsageStats=false",
        "--global.developmentMode=false",
    ]
    streamlit_main()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        log_dir = base / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "startup-error.txt"
        details = traceback.format_exc()
        log_path.write_text(details, encoding="utf-8")
        print("\nStory Factory khong the khoi dong.")
        print(f"Chi tiet loi da luu tai: {log_path}")
        print(details)
        try:
            input("Nhan Enter de dong cua so...")
        except EOFError:
            pass
        raise
