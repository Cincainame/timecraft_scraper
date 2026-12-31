"""Does whatever is due, then exits. Meant to be started every 30 minutes by the computer's scheduler.
Fetch is due every day from 11:30am and fill every Friday from 6:30pm. If the computer was off then,
or the job failed, the next run catches up. Fill saves drafts without asking, then opens a summary page.
With --fill it does a manual fill instead, for /timecraft:fill: see fill.main."""
import json
import sys
import traceback
import webbrowser
from datetime import datetime, time, timedelta
from html import escape

import fetch
import fill
from session import ROOT, SITE, args, write_json

FETCH_AT = time(11, 30)
FILL_AT, FRIDAY = time(18, 30), 4
STATE = ROOT / "run-state.json"  # when each job last worked, and the last day its failure was shown
PAGE = ROOT / "last-run.html"
LOG = ROOT / "run.log"

STYLE = """
:root { color-scheme: light dark }
body { font: 16px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem }
table { border-collapse: collapse; width: 100% }
th, td { text-align: left; vertical-align: top; padding: .5rem 1rem .5rem 0; border-bottom: 1px solid #8886 }
td:first-child { white-space: nowrap }
td:last-child { white-space: pre-line }
"""


def last_time(now, at, weekday=None):
    """The latest moment up to now when the clock showed `at`, on that weekday if one is given."""
    moment = datetime.combine(now, at)
    while moment > now or weekday not in (None, moment.weekday()):
        moment -= timedelta(days=1)
    return moment


def show_page(title, body):
    PAGE.write_text(f'<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>{escape(title)}</title>'
                    f"<style>{STYLE}</style><h1>{escape(title)}</h1>{body}</html>", encoding="utf-8")
    webbrowser.open(PAGE.as_uri())


def bullets(heading, hint, lines):
    if not lines:
        return ""
    return f"<h2>{heading}</h2><p>{hint}</p><ul>" + "".join(f"<li>{escape(line)}</li>" for line in lines) + "</ul>"


def fill_and_show(until=None, code=None):
    saved, removed, problems, short = fill.main(ask_first=False, until=until, code=code)
    if not (saved or removed or problems or short):
        return
    rows = "".join(
        f"<tr><td>{e['body']['workDate']}<td>{e['body']['hours']:g}h<td>{escape(e['label'])}<td>{escape(e['body']['note'])}"
        for e in saved)
    table = f"<table><tr><th>Date<th>Hours<th>Project<th>Notes{rows}</table>" if saved else ""
    show_page(
        f"TimeCraft: {len(saved)} {'entry' if len(saved) == 1 else 'entries'} saved as draft",
        f'<p><a href="{SITE}/myweek">Review and submit in TimeCraft</a></p>'
        + bullets("Problems", "Anything not saved here has to be entered in TimeCraft by hand.", problems)
        + bullets("Removed", "These were in TimeCraft but not in your notes for that day.", [fill.title(e) for e in removed])
        + bullets(f"Days under {fill.HOURS_PER_DAY} hours",
                  "Days at 0h are filled next Friday if you log notes for them. Correct the others in TimeCraft.",
                  [f"{day}: {hours:g}h" for day, hours in short.items()])
        + bullets(f"Booked to {fill.OTHERS_PROJECT}", "Check that these do not belong to another project.",
                  [e["body"]["workDate"] for e in saved if e["label"].startswith(fill.OTHERS_PROJECT)])
        + table)


def sign_in():
    import login  # only when needed: fetch and fill work without Playwright
    login.main()


def attempt(job):
    """Runs the job. Returns what went wrong, or None."""
    try:
        job()
    except SystemExit as error:  # how these scripts report an expected failure
        print(error)
        return error
    except Exception as error:
        traceback.print_exc()
        return error


def run(name, job, state, now):
    print(f"--- {now:%Y-%m-%d %H:%M} {name}")
    error = attempt(job)
    status = getattr(error, "status", "")
    today, shown = now.date().isoformat(), f"{name}FailureShown"
    # Offline (status None) is normal for a laptop, so that only goes in the log.
    if error and status is not None and state.get(shown) != today:
        state[shown] = today  # saved first, so Chrome cannot open again every 30 minutes
        write_json(STATE, state)
        if status == 401:
            error = attempt(sign_in) or attempt(job)
        if error:
            show_page(f"TimeCraft {name} did not finish",
                      f"<p>{escape(str(error))}</p><p>It tries again every 30 minutes, but asks you to sign in only "
                      f"once a day. To sign in sooner, run /timecraft:setup in Claude Code. Details are in {escape(str(LOG))}.</p>")
    if not error:
        state[name] = now.isoformat(timespec="seconds")
        write_json(STATE, state)


def main(now):
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
    except FileNotFoundError:  # first run: wait for the coming Friday instead of filling right away
        state = {"fill": now.isoformat(timespec="seconds")}
        write_json(STATE, state)
    friday = last_time(now, FILL_AT, FRIDAY)
    if state.get("fetch", "") < last_time(now, FETCH_AT).isoformat():
        run("fetch", fetch.main, state, now)
    if state["fill"] < friday.isoformat():
        # Later days wait for their own Friday: once a day has hours, this run does not pick up notes added to it.
        run("fill", lambda: fill_and_show(friday.date().isoformat()), state, now)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    if args.fill is not None:
        sys.stdout.reconfigure(encoding="utf-8")  # Windows would otherwise fail on some characters in notes
        fill_and_show(code=args.fill)
        sys.exit()
    if not (sys.stdout and sys.stdout.isatty()):  # started by the scheduler, so nobody sees the output
        sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
    main(datetime.now())
