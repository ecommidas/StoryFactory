import os
import socket
import sys
import threading
import traceback
import webbrowser

# Windows console may default to cp1252; the launcher prints Vietnamese text.\nfor _stream in (sys.stdout, sys.stderr):\n    if hasattr(_stream, "reconfigure"):\n        _stream.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path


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
    raise RuntimeError("Không tìm được cổng trống từ 8765 đến 8824.")


def main():
    root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    os.chdir(root)
    os.environ["STORY_FACTORY_HOME"] = str(root)
    os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"

    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    print("\nĐang khởi động Story Factory...")
    print(f"Nếu trình duyệt không tự mở, truy cập: {url}")
    print("Giữ cửa sổ này mở trong khi sử dụng ứng dụng.\n")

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
        log_dir = Path(sys.executable).resolve().parent / "logs" if getattr(sys, "frozen", False) else Path(__file__).resolve().parent / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "startup-error.txt"
        details = traceback.format_exc()
        log_path.write_text(details, encoding="utf-8")
        print("\nStory Factory không thể khởi động.")
        print(f"Chi tiết lỗi đã lưu tại: {log_path}")
        print(details)
        try:
            input("Nhấn Enter để đóng cửa sổ...")
        except EOFError:
            pass
        raise
