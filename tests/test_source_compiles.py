import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_all_application_python_files_parse():
    targets = [ROOT / "app.py", ROOT / "launcher.py"]
    targets.extend((ROOT / "storyfactory").rglob("*.py"))
    for path in targets:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
