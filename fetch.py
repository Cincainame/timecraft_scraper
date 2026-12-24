"""Read-only: saves the projects you can log time to into projects.json."""
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from session import ROOT, SITE, load_session, save_session, write_json

OUTPUT = ROOT / "projects.json"


def call(path, method="GET", headers=None):
    request = urllib.request.Request(
        f"{SITE}/api/v1{path}", method=method,
        headers={"User-Agent": "project-list-script/1.0", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as res:
            status, raw, res_headers = res.status, res.read(), res.headers
    except urllib.error.HTTPError as e:
        status, raw, res_headers = e.code, e.read(), e.headers
    except OSError as e:
        sys.exit(f"Could not reach TimeCraft: {e}")
    if status == 401:
        sys.exit("TimeCraft session missing or expired. Run login.py again.")
    try:
        body = json.loads(raw)
    except ValueError:
        body = {}
    if status != 200 or not body.get("success"):
        sys.exit(f"{path} failed (HTTP {status}): {body.get('message', 'unexpected response')}")
    return body["data"], res_headers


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
        sys.exit("Not signed in yet. Run login.py first.")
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
        
    print(f"Access token: {data['accessToken']}")
    return data["accessToken"]


def main():
    token = get_access_token()
    board, _ = call("/weeks/board", headers={"Authorization": f"Bearer {token}"})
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


if __name__ == "__main__":
    main()
