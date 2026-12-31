import argparse
import json
import os
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--dir", default="~/timecraft-agmo", help="folder for the session and projects.json")
parser.add_argument("--fill", nargs="?", const="", metavar="CODE",
                    help="run.py only: show what a manual fill would change, or save the plan that has this code")
args = parser.parse_args()
ROOT = Path(args.dir).expanduser().resolve()
SITE = "https://timecraft.agmo.studio"
AUTH_DIR = ROOT / ".auth"
SESSION_FILE = AUTH_DIR / "session.json"


def write_json(path, data):
    """Write then rename, so an interrupted run never leaves a half-written file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def save_session(cookies):
    """cookies: {name: value}, only the ones TimeCraft's refresh endpoint needs."""
    AUTH_DIR.mkdir(parents=True, exist_ok=True)
    write_json(SESSION_FILE, {"cookies": cookies})


def load_session():
    try:
        return json.loads(SESSION_FILE.read_text(encoding="utf-8"))["cookies"]
    except FileNotFoundError:
        return None
