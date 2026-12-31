"""Fills your TimeCraft timesheet from the notes in dev-learnings.json.
Shows the plan and asks before saving (the Friday run saves without asking). Days that already have hours
are only changed by /timecraft:fill, after you approve its plan. Only weeks in Draft are touched, and they
stay in Draft: you still submit them yourself in TimeCraft."""
import hashlib
import json
import sys
from datetime import date, timedelta

from fetch import LEARNINGS, ApiError, call, get_access_token, is_workday

HOURS_PER_DAY = 8
OTHERS = "others"  # notes that match no TimeCraft project...
OTHERS_PROJECT = "Organization"  # ...are booked here
SUBCATEGORY = "Internal Knowledge Sharing"  # always used for OTHERS_PROJECT, for now


def ask(question):
    try:
        return input(question).strip()
    except EOFError:  # not run from a terminal: treat as no answer
        return ""


def read_notes():
    """{day: {project name: note}}"""
    try:
        log = json.loads(LEARNINGS.read_text(encoding="utf-8").strip() or "[]")
    except FileNotFoundError:
        log = []
    notes = {}
    for entry in log:
        for project, days in entry.items():
            for day, items in days.items():
                name, note = project, "\n".join(f"- {item}" for item in items)
                if project == OTHERS:  # one more level here: {folder: [item, ...]}
                    name, note = OTHERS_PROJECT, "\n\n".join(
                        f"[{folder.split('_')[0]}]\n" + "\n".join(f"- {item}" for item in found)
                        for folder, found in items.items())
                if note:  # OTHERS_PROJECT can also have notes of its own that day, so add to them
                    earlier = notes.setdefault(day, {}).get(name)
                    notes[day][name] = f"{earlier}\n\n{note}" if earlier else note
    return notes


def split_hours(count):
    """Shares the day as evenly as whole hours allow, larger shares first: 3 projects get 3, 3, 2."""
    # shortcut: more than 8 projects in a day would give some 0h, use half hours if that ever happens
    each, extra = divmod(HOURS_PER_DAY, count)
    return [each + (i < extra) for i in range(count)]


def hours_on(day, week):
    return sum(p["cells"].get(day, {}).get("hours", 0) for p in week["projects"])


def is_day_off(day, week):
    return not is_workday(day) or day in {c["date"] for c in week["coveredDays"]}


def title(entry):
    return f"{entry['body']['workDate']}  {entry['body']['hours']:g}h  {entry['label']}"


def plan_day(day, week, notes, projects, problems, overwrite=False):
    """The entries to save for one day. Notes that cannot be saved are added to problems."""
    logged = hours_on(day, week)
    if logged and not overwrite:
        print(f"{day}: skipped, already has {logged:g}h.")
        return []
    if is_day_off(day, week):
        print(f"{day}: skipped, weekend, leave or public holiday.")
        return []

    chosen = []
    for name, note in notes.items():
        project = projects.get(name)
        if not project or not project["published"]:
            problems.append(f"{day}: skipped {name}, it is not open for logging in TimeCraft.")
            continue
        subcategory = None
        if name == OTHERS_PROJECT:
            subcategory = next((s for s in project.get("subcategories") or [] if s["name"] == SUBCATEGORY), None)
            if not subcategory:
                problems.append(f"{day}: skipped {name}, TimeCraft has no sub-category called {SUBCATEGORY}.")
                continue
        chosen.append((project, subcategory, note))
    if not chosen:
        return []
    if logged and len(chosen) < len(notes):  # overwriting would lose hours that cannot be put back
        problems.append(f"{day}: left as it is, because some of its notes cannot be saved.")
        return []
    return [{
        "label": project["name"] + (f" / {subcategory['name']}" if subcategory else ""),
        "body": {
            "weekId": week["id"],
            "projectId": project["id"],
            "subcategoryId": subcategory["id"] if subcategory else None,
            "workDate": day,
            "hours": hours,
            "note": note,
        },
    } for (project, subcategory, note), hours in zip(chosen, split_hours(len(chosen)))]


def compare_day(day, week, planned):
    """What it takes to make the day match its notes: (entries that differ, entries to remove)."""
    current = {}
    for p in week["projects"]:
        cell = p["cells"].get(day)
        if cell and (cell["hours"] or cell["note"]):
            current[p["id"], p["subcategoryId"]] = {
                "label": p["name"] + (f" / {p['subcategoryName']}" if p["subcategoryName"] else ""),
                "closed": not p["published"],
                "body": {
                    "weekId": week["id"],
                    "projectId": p["id"],
                    "subcategoryId": p["subcategoryId"],
                    "workDate": day,
                    "hours": cell["hours"],
                    "note": cell["note"],
                },
            }
    changed = []
    for entry in planned:
        before = current.pop((entry["body"]["projectId"], entry["body"]["subcategoryId"]), None)
        if not before or before["body"] != entry["body"]:
            changed.append({**entry, "before": before and before["body"]})
    return changed, list(current.values())


def remove_entry(auth, entry):
    body = entry["body"]
    subcategory = "" if body["subcategoryId"] is None else f"&subcategoryId={body['subcategoryId']}"
    call(f"/weeks/{body['weekId']}/entries/{body['projectId']}?workDate={body['workDate']}{subcategory}", "DELETE", auth)


def save_entry(auth, entry):
    """Saves one entry, first adding its project to the week if TimeCraft says it is not there."""
    body = entry["body"]
    week = f"/weeks/{body['weekId']}"
    try:
        call(f"{week}/entries", "PUT", auth, body)
    except ApiError as e:
        # 422 also covers other mistakes, which adding the project would not fix.
        if e.status != 422 or "not on this week" not in str(e):
            raise
        call(f"{week}/projects", "POST", auth, {k: body[k] for k in ("projectId", "subcategoryId")})
        print(f"Added {entry['label']} to the week of {body['workDate']}.")
        call(f"{week}/entries", "PUT", auth, body)


def find_short_days(auth, mondays, until):
    """{day: hours} for the working days up to `until` that have less than a full day in TimeCraft."""
    short = {}
    for monday in mondays:
        week, _ = call(f"/weeks/at/{monday}", headers=auth)
        for i in range(5):
            day = (date.fromisoformat(monday) + timedelta(days=i)).isoformat()
            if day <= until and not is_day_off(day, week) and hours_on(day, week) < HOURS_PER_DAY:
                short[day] = hours_on(day, week)
    return short


def main(ask_first=True, until=None, code=None):
    """Fills the days up to `until` (default: today).
    With a code, days that already have hours are made to match their notes too. "" only shows the plan
    and its code. Passing that code saves the plan, unless the notes or TimeCraft changed since.
    Returns the saved entries, the removed ones, the problems, and the days still under a full day."""
    until = until or date.today().isoformat()
    notes = read_notes()
    auth = {"Authorization": f"Bearer {get_access_token()}"}
    board, _ = call("/weeks/board", headers=auth)
    # "addable" last: only that list says which sub-categories a project has.
    projects = {p["name"]: p for p in board["current"]["projects"] + board["current"]["addable"]}

    entries, removals, saved, removed, problems = [], [], [], [], []
    open_weeks, _ = call("/weeks/selectable", headers=auth)
    mondays = sorted(w["weekStart"] for w in open_weeks if w["status"] == "DRAFT")
    for monday in mondays:
        sunday = (date.fromisoformat(monday) + timedelta(days=6)).isoformat()
        days = sorted(d for d in notes if monday <= d <= min(sunday, until))
        if days:
            week, _ = call(f"/weeks/at/{monday}", headers=auth)
            for day in days:
                planned = plan_day(day, week, notes[day], projects, problems, overwrite=code is not None)
                if planned and code is not None:  # nothing planned means the day is left alone
                    planned, extra = compare_day(day, week, planned)
                    removals += extra
                entries += planned
    for problem in problems:
        print(problem)

    print("\nReady to save:" if entries or removals else "Nothing to fill in.")
    for e in entries:
        print(f"\n{title(e)}\n{e['body']['note']}")
        if e.get("before"):
            print(f"REPLACES {e['before']['hours']:g}h:\n{e['before']['note']}")
    for e in removals:
        print(f"\nREMOVES {title(e)}\n{e['body']['note']}")
        if e["closed"]:
            print("This project is closed, so it cannot be added back.")
    if code is not None:
        plan_code = hashlib.sha256(json.dumps([entries, removals]).encode()).hexdigest()[:8]
        if not code:
            if entries or removals:
                print(f"\nNothing is saved yet. Code for this plan: {plan_code}")
            sys.exit()
        if code != plan_code:
            sys.exit("Nothing was saved: the notes or TimeCraft changed since that plan was shown.")
    elif entries and ask_first and ask(f"\nSave {len(entries)} entries to TimeCraft? [y/N] ").lower() not in ("y", "yes"):
        sys.exit("Nothing was saved.")
    for e in entries:
        try:
            save_entry(auth, e)
        except ApiError as error:  # keep going, so one refused entry does not hold back the rest
            problems.append(f"Not saved: {title(e)}. {error}")
            print(problems[-1])
        else:
            saved.append(e)
            print(f"Saved {title(e)}")
    # Removed last, and only once the day's new entries are in, so a failure never leaves a day empty.
    failed_days = {e["body"]["workDate"] for e in entries if e not in saved}
    for e in removals:
        try:
            if e["body"]["workDate"] in failed_days:
                raise ApiError(None, "The new entries for that day were not all saved.")
            remove_entry(auth, e)
        except ApiError as error:
            problems.append(f"Not removed: {title(e)}. {error}")
            print(problems[-1])
        else:
            removed.append(e)
            print(f"Removed {title(e)}")

    try:
        short = find_short_days(auth, mondays, until)
    except ApiError as error:  # the entries above are already saved, so still report them
        short = {}
        problems.append(f"Could not check for days under {HOURS_PER_DAY}h. {error}")
        print(problems[-1])
    for day, hours in short.items():
        print(f"{day}: still under {HOURS_PER_DAY}h ({hours:g}h).")
    return saved, removed, problems, short


if __name__ == "__main__":
    main()
