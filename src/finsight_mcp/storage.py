"""Small local files for the user's own records. The data folder ignores itself in Git."""
import json
import os
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"


def folder() -> Path:
    DATA_DIR.mkdir(exist_ok=True)
    ignore = DATA_DIR / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    return DATA_DIR


def read(name: str, default):
    path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write(name: str, value) -> None:
    path = folder() / name
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    os.replace(temporary, path)  # a crash mid-write cannot leave half a file
