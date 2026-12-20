import os, sys
from pathlib import Path
def main():
    root = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
    os.chdir(root)
    os.environ.setdefault('STORY_FACTORY_HOME', str(root))
    os.environ.setdefault('STREAMLIT_SERVER_HEADLESS','false')
    os.environ.setdefault('STREAMLIT_BROWSER_GATHER_USAGE_STATS','false')
    from streamlit.web.cli import main as streamlit_main
    sys.argv=['streamlit','run',str(root/'app.py'),'--server.address=127.0.0.1','--server.port=8765','--server.headless=false','--browser.gatherUsageStats=false']
    streamlit_main()
if __name__ == '__main__': main()
