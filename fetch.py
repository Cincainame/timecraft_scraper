"""Read-only: saves the projects you can log time to into project-names.json,
your leave and public holidays for this year into absence.json,
and the working days still without notes in dev-learnings.json into pending_days.json."""
import json
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from session import ROOT, SITE, load_session, save_session, write_json

OUTPUT = ROOT / "project-names.json"
ABSENCE = ROOT / "absence.json"
PENDING_DAYS = ROOT / "pending_days.json"
LEARNINGS = ROOT / "dev-learnings.json"  # written by the log-learnings skill


class ApiError(SystemExit):
    """A request failed. Ends the script with the message unless the caller handles it.
    status is 401 when you need to sign in, and None when TimeCraft could not be reached."""
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def call(path, method="GET", headers=None, body=None):
    headers = {"User-Agent": "project-list-script/1.0", **(headers or {})}
    if body is not None:
        body = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"{SITE}/api/v1{path}", method=method, headers=headers, data=body)
    try:
        with urllib.request.urlopen(request, timeout=30) as res:
            status, raw, res_headers = res.status, res.read(), res.headers
    except urllib.error.HTTPError as e:
        status, raw, res_headers = e.code, e.read(), e.headers
    except OSError as e:
        raise ApiError(None, f"Could not reach TimeCraft: {e}")
    if status == 401:
        raise ApiError(status, "TimeCraft session missing or expired. Run login.py again.")
    try:
        body = json.loads(raw)
    except ValueError:
        body = {}
    if not 200 <= status < 300 or not body.get("success"):
        raise ApiError(status, f"{path} failed (HTTP {status}): {body.get('message', 'unexpected response')}")
    return body.get("data"), res_headers


def cookie_expiry(set_cookie):
    """Local expiry time of a Set-Cookie line. Max-Age wins over Expires, as in browsers."""
    attrs = {}
    for part in set_cookie.split(";")[1:]:
        key, _, value = part.partition("=")
        attrs[key.strip().lower()] = value.strip()
    try:
        if "max-age" in attrs:
            expires = datetime.now() + timedelta(seconds=int(attrs["max-age"]))
        elif "expires" in attrs:
            expires = parsedate_to_datetime(attrs["expires"]).astimezone()
        else:
            return "no date given by the server"
    except (ValueError, OverflowError, OSError):
        return "unreadable date from the server"
    return f"{expires:%Y-%m-%d %H:%M:%S}"


def get_access_token():
    cookies = load_session()
    if not cookies:
        raise ApiError(401, "Not signed in yet. Run login.py first.")
    data, headers = call("/auth/refresh", "POST", {
        "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items()),
    })

    # The server may replace the cookie on each use; losing the new one would mean signing in again.
    updated, expiry = dict(cookies), {}
    for line in headers.get_all("Set-Cookie") or []:
        name, _, value = line.split(";", 1)[0].partition("=")
        if name.strip() in cookies:
            updated[name.strip()] = value.strip()
            expiry[name.strip()] = cookie_expiry(line)
    if updated != cookies:
        save_session(updated)
    print(f"Session refreshed (cookie replaced by server: {'yes' if updated != cookies else 'no'}).")
    for name, expires in expiry.items():
        print(f'  cookie "{name}" expires: {expires}')
    return data["accessToken"]


def is_workday(day):
    return date.fromisoformat(day).weekday() < 5


def get_days_off(auth, start, end):
    """Your leave and the public holidays, as {date: label}, Monday-Friday only.
    Leave that falls on a public holiday is listed once, as the holiday."""
    period = f"from={start}&to={end}"
    me, _ = call("/auth/me", headers=auth)
    markers, _ = call(f"/day-markers?{period}", headers=auth)
    calendar, _ = call(f"/holidays?{period}", headers=auth)

    # Keyed by date, so a day with two entries still counts as one day.
    holidays = {h["date"]: h["name"] for h in calendar["days"] if is_workday(h["date"])}
    # The endpoint can return other people's markers too, so keep only yours.
    leave = {
        m["date"]: m["typeName"] for m in markers["markers"]
        if m["employeeId"] == me["id"] and is_workday(m["date"]) and m["date"] not in holidays
    }
    return leave, holidays


def save_absence(auth):
    year = date.today().year
    leave, holidays = get_days_off(auth, f"{year}-01-01", f"{year}-12-31")
    write_json(ABSENCE, {
        "fetchedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "year": year,
        "totalAbsenceDays": len(leave) + len(holidays),
        "leaveDays": len(leave),
        "publicHolidayDays": len(holidays),
        "leave": [{"date": d, "type": t} for d, t in sorted(leave.items())],
        "publicHolidays": [{"date": d, "name": n} for d, n in sorted(holidays.items())],
    })
    print(f"Saved {len(leave) + len(holidays)} absence days for {year} to {ABSENCE.name} "
          f"({len(leave)} leave, {len(holidays)} public holidays).")


def get_logged_days():
    """Dates with at least one note in dev-learnings.json, under any project or "others"."""
    try:
        text = LEARNINGS.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    return {
        day for entry in json.loads(text.strip() or "[]")
        for dates in entry.values() for day, notes in dates.items() if notes
    }


def save_pending_days(auth):
    weeks, _ = call("/weeks/selectable", headers=auth)
    # weekStart is a Monday, so the next four days complete the working week.
    days = [
        {"date": (date.fromisoformat(w["weekStart"]) + timedelta(days=i)).isoformat(), "status": w["status"]}
        for w in weeks for i in range(5)
    ]
    if days:
        # Looked up for these dates, not taken from absence.json: an open week can cross into another year.
        dates = [d["date"] for d in days]
        leave, holidays = get_days_off(auth, min(dates), max(dates))
        done = {*leave, *holidays, *get_logged_days()}
        days = [d for d in days if d["date"] not in done]
    write_json(PENDING_DAYS, {
        "fetchedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "days": days,
    })
    print(f"Saved {len(days)} pending days to {PENDING_DAYS.name} (leave, public holidays and logged days left out).")


def main():
    auth = {"Authorization": f"Bearer {get_access_token()}"}
    board, _ = call("/weeks/board", headers=auth)
    week = board.get("current") or {}
    if not isinstance(week.get("addable"), list) or not isinstance(week.get("projects"), list):
        sys.exit("TimeCraft changed its response format; projects.json was left untouched.")

    # "Add Project" hides projects already on this week, so combine both lists.
    # A project can be on the week once per sub-category, hence the de-duplication by id.
    by_id = {}
    for p in week["addable"] + week["projects"]:
        by_id.setdefault(p["id"], {
            "id": p["id"],
            "code": p.get("code"),
            "name": p["name"],
            "open": p.get("published"),
            "subcategories": [s["name"] for s in p.get("subcategories") or []],
        })
    projects = sorted(by_id.values(), key=lambda p: p["name"].casefold())

    write_json(OUTPUT, {
        "fetchedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "weekStart": week["weekStart"],
        "projects": projects,
    })
    print(f"Saved {len(projects)} projects to {OUTPUT.name}.")
    save_absence(auth)
    save_pending_days(auth)


if __name__ == "__main__":
    main()
