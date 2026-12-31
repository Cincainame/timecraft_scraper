#!/usr/bin/env python3
"""Save one day's learnings (a JSON list on stdin) for one project, adding to any
already saved for that project on that day. The day is today unless --date is given.
Other projects and days are left alone.

project-map.json (next to the log) links folder names to official projects: {"FOLDER": "OFFICIAL NAME"}.

Log format: a list of one object per project. Projects that are not in
project-names.json go under "others", which keeps each folder separate:
[
  {"OFFICIAL NAME": {"DATE": ["learning", ...]}},
  {"others": {"DATE": {"FOLDER": ["learning", ...]}}}
]
"""
import argparse, json, os, sys, tempfile
from datetime import date, datetime
from pathlib import Path

MAX_ITEMS = 3
OTHERS = "others"


def load_json(path, default):
    """The file's content, or default if it is missing or empty."""
    if not path.exists():
        return default
    text = path.read_text(encoding="utf-8-sig")  # also accepts files saved with a BOM
    try:
        return json.loads(text) if text.strip() else default
    except ValueError as e:
        raise ValueError(f"{path.name} is not valid JSON: {e}")


def save_json(path, data):
    """Write a temporary file, then swap it in, so a crash can't half-write the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def pending_days(pending_path, data, today):
    """Days still to fill, from pending_days.json. That file is a snapshot of whole weeks,
    so leave out days that have not come yet and days logged since it was fetched."""
    logged = {day for entry in data for days in entry.values() for day, notes in days.items() if notes}
    try:
        snapshot = json.loads(pending_path.read_text(encoding="utf-8-sig"))
        days = [date.fromisoformat(d["date"]) for d in snapshot["days"] if d["date"] not in logged]
        fetched = datetime.fromisoformat(snapshot["fetchedAt"]).astimezone().date()
    except (ValueError, KeyError, TypeError, OSError) as e:  # only a reminder, so it must not fail a save
        return {"pending": [], "warning": f"{pending_path.name} could not be read ({type(e).__name__}: {e})"}
    return {"pending": [f"{d:%a %d %b %Y}" for d in sorted(days) if d <= today],
            "fetched_on": str(fetched), "fetched_today": fetched == today}


for stream in (sys.stdin, sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8")  # Windows would otherwise garble characters like é

parser = argparse.ArgumentParser()
parser.add_argument("--context", action="store_true",
                    help="only show this folder, the projects, that day's notes and the days still to fill; save nothing")
parser.add_argument("--map", action="store_true", help="link --project to --name in project-map.json; log nothing")
parser.add_argument("--replace", action="store_true", help="replace that day's notes instead of adding to them")
parser.add_argument("--project", help="folder name of the project (required to save)")
parser.add_argument("--name", help="matching name in project-names.json; leave out if none matches")
parser.add_argument("--date", type=date.fromisoformat, help="day to log, as YYYY-MM-DD (default: today)")
parser.add_argument("--file", default="~/timecraft-agmo/dev-learnings.json")
args = parser.parse_args()
path = Path(args.file).expanduser().resolve()
names_path = path.parent / "project-names.json"  # always sits next to the log
map_path = path.parent / "project-map.json"  # separate, because project-names.json gets rewritten
pending_path = path.parent / "pending_days.json"
today = date.today()
if not (args.context or args.project):
    parser.error("--project is required")
if args.map and not args.name:
    parser.error("--map needs --name")
if args.date and args.date > today:
    parser.error(f"--date {args.date} is in the future; log not changed")

try:
    if args.context:
        here = Path.cwd()
        root = next((p for p in (here, *here.parents) if (p / ".git").exists()), here)
        data, day = load_json(path, []), (args.date or today).isoformat()
        print(json.dumps({
            "folder": root.name, "path": str(root), "mapped_to": load_json(map_path, {}).get(root.name),
            "projects": [{"name": p["name"], "open": p.get("open")}
                         for p in load_json(names_path, {"projects": []})["projects"]],
            "date": day, "notes": {name: days[day] for entry in data for name, days in entry.items() if day in days},
            "days_to_fill": pending_days(pending_path, data, today),
        }, indent=2, ensure_ascii=False))
        sys.exit()

    # A mapped folder always goes to its project. Otherwise use the name that was passed in.
    mapping = load_json(map_path, {})
    mapped = None if args.map else mapping.get(args.project)
    if mapped and args.name not in (None, mapped):
        sys.exit(f"Error: {args.project!r} is mapped to {mapped!r}, not {args.name!r}; log not changed.")
    name = mapped or args.name

    # A name that is not in project-names.json is refused, not guessed.
    warning = None
    if names_path.exists():
        projects = load_json(names_path, {})["projects"]
        names = [p["name"] for p in projects]
        if name and name not in names:
            sys.exit(f"Error: {name!r} is not in {names_path}; nothing changed. Names: {names}")
        if any(p["name"] == name and p.get("open") is False for p in projects):
            sys.exit(f"Not saved: {name!r} has been closed, so nothing can be added to it.")
        project = name or OTHERS
    elif args.map:
        sys.exit(f"Error: {names_path} not found, so the name cannot be checked; mapping not saved.")
    else:
        project = mapped or OTHERS
        warning = f"{names_path} not found, so this was saved under {project!r} without checking the name."

    # Load existing data. A broken file stops the script, so nothing is lost.
    data = load_json(path, [])
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        sys.exit("Error: log file has an unexpected format; not changed.")

    if args.map:
        previous = mapping.get(args.project)
        mapping[args.project] = name
        save_json(map_path, dict(sorted(mapping.items())))
        others = next((e[OTHERS] for e in data if OTHERS in e), {})
        print(json.dumps({"file": str(map_path), "folder": args.project, "mapped_to": name, "previous": previous,
                          "days_still_under_others": [d for d, folders in others.items() if args.project in folders]},
                         indent=2, ensure_ascii=False))
        sys.exit()

    items = json.load(sys.stdin)
    if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
        sys.exit("Error: input must be a JSON list of strings.")
    items = list(dict.fromkeys(i.strip() for i in items if i.strip()))  # drop blanks and repeats
    if not 1 <= len(items) <= MAX_ITEMS:
        sys.exit(f"Error: expected 1 to {MAX_ITEMS} items, got {len(items)}; log not changed.")

    # Find (or create) this project's entry in the list.
    entry = next((e for e in data if project in e), None)
    if entry is None:
        entry = {project: {}}
        data.append(entry)

    # Add to that day's notes for this project. Over the limit, the user has to choose.
    day = (args.date or today).isoformat()
    slot, key = entry[project], day
    if project == OTHERS:
        slot, key = slot.setdefault(day, {}), args.project
    existing = slot.get(key, [])
    notes = items if args.replace else list(dict.fromkeys(existing + items))
    if len(notes) > MAX_ITEMS:
        sys.exit(f"Not saved: that would make {len(notes)} notes for {project!r} on {day}, and the limit is "
                 f"{MAX_ITEMS}.\nAlready saved: {json.dumps(existing, ensure_ascii=False)}\n"
                 f"New: {json.dumps([i for i in items if i not in existing], ensure_ascii=False)}\n"
                 "Ask the user which to keep, then run again with --replace and the final list.")
    slot[key] = notes
    entry[project] = dict(sorted(entry[project].items()))  # keep dates in order
    save_json(path, data)
except (ValueError, KeyError, TypeError, AttributeError, OSError) as e:
    sys.exit(f"Error: nothing changed ({type(e).__name__}: {e})")

result = {"file": str(path), "project": project, "folder": args.project, "date": day, "notes": notes,
          "added": [n for n in notes if n not in existing], "removed": [n for n in existing if n not in notes],
          "days_to_fill": pending_days(pending_path, data, today)}
if warning:
    result["warning"] = warning
print(json.dumps(result, indent=2, ensure_ascii=False))
