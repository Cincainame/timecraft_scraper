# TimeCraft plugin

## What it does

You tell Claude Code what you worked on. Every Friday from 6:30pm, the plugin
saves those notes to your TimeCraft timesheet as drafts. You check the drafts
and submit them yourself. **The plugin never submits anything.**

| Step | What happens | How |
|---|---|---|
| 1 | You log notes during the week | `/timecraft:log-learnings` |
| 2 | Notes are kept on your computer | `timecraft-agmo/dev-learnings.json` |
| 3 | Friday 6:30pm: saved as drafts | automatic, without asking |
| 4 | A summary page opens | automatic |
| 5 | You review and submit | you, in TimeCraft |

To save your notes sooner, type `/timecraft:fill` at any time.

## What you need

- A Windows or Mac computer
- Claude Code
- Google Chrome
- A TimeCraft account that you sign in to with Google

## Set it up (once)

Type these in Claude Code, one at a time:

```
/plugin marketplace add Cincainame/timecraft_scraper
/plugin install timecraft@timecraft
```

Restart Claude Code, then type:

```
/timecraft:setup
```

Claude explains what will run automatically and asks you to agree. Chrome then
opens so you can sign in with Google. Claude never asks for your password.
When you see "Setup is done", it is working.

## Log your work

Open Claude Code in the folder of the project you worked on, then type one of
these. The command has to be typed: asking in ordinary words does not start it.

| To do this | Type |
|---|---|
| Log this Claude session | `/timecraft:log-learnings` |
| Log something specific for today | `/timecraft:log-learnings fixed the login bug and deployed it` |
| Log a past day | `/timecraft:log-learnings on 15 Dec about renaming variables` |
| Link a folder to its TimeCraft project | `/timecraft:log-learnings map this project to <project name>` |

Good to know:

- Each project can have up to 3 short notes a day.
- For a past day, say what you did. If you only give the date, Claude asks.
- If you give only a topic, Claude may look in the current project's files and
  git history for details. It is not told to search your other folders.
- After each use, Claude lists the days that still have no notes.
- Notes go to TimeCraft, so do not put passwords or private details in them.

## What happens on Friday

From 6:30pm, the plugin goes through your open draft weeks, up to that Friday:

- Each day with notes gets 8 hours, shared between that day's projects.
  For example, 3 projects get 3, 3 and 2 hours.
- Days that already have hours are never changed. If you log more notes for a
  day after it was filled, type `/timecraft:fill` to update it.
- Weekends, leave and public holidays are skipped.
- Notes that match no TimeCraft project go to "Organization / Internal
  Knowledge Sharing". Check these, in case they belong somewhere else.

A summary page then opens in your browser. It lists what was saved, any
problems, and days under 8 hours, with a link to TimeCraft. The drafts are
already saved by then, so the page is for checking, not for approving.

## Fill without waiting for Friday

```
/timecraft:fill
```

Claude shows what will be saved, for every day with notes up to today, and asks
before saving. The same summary page then opens. The Friday fill still runs.

- Days that already have hours are changed to match your notes. Hours or text
  you typed into TimeCraft yourself for that day are replaced or removed. Claude
  shows you these before you say yes.
- Days without notes, weekends, leave and public holidays are left alone.
- Only weeks that are still a draft are changed. Nothing is submitted.

## If your computer was off on Friday

Nothing is lost. The next time you are logged in and online, the plugin does
the missed Friday, usually within 30 minutes, and then opens the summary page.
The exception is a week that is no longer an open draft in TimeCraft: fill that
one in by hand.

## What runs in the background

Your computer starts a small script, `run.py`, every 30 minutes while you are
logged in. It checks whether anything is due, does it, and closes.

| When | What it does |
|---|---|
| Every day from 11:30am | Downloads your project list, leave, public holidays and the days that still need notes |
| Every Friday from 6:30pm | Saves your notes as drafts |

Windows uses Task Scheduler and Mac uses launchd. Both are built in, and setup
picks the right one.

## Update, sign in again, or stop

- **Sign in again:** `/timecraft:setup`
- **Stop the automatic job:** `/timecraft:setup off` (your notes are kept)
- **Get a new version:** run these two in a terminal, restart Claude Code, then
  type `/timecraft:setup`. Without that last step, the background job keeps
  running the old version.

  ```
  claude plugin marketplace update timecraft
  claude plugin update timecraft@timecraft
  ```

## Stay safe

- Never share the `timecraft-agmo/.auth` folder. Anyone who has it can use
  TimeCraft as you.
- Use the plugin's commands only in project folders you trust, not in code you
  just downloaded from someone you do not know.
- Review every draft before you submit it.

## If something goes wrong

- **A page says it "did not finish":** read the reason on the page. If it is
  about signing in, run `/timecraft:setup`.
- **No summary page on Friday:** there may have been nothing to report, or you
  were offline. Details are in `timecraft-agmo/run.log`.
- **"Google Chrome was not found":** install Chrome, then run `/timecraft:setup`.
- **A project "has been closed":** it no longer accepts time in TimeCraft.

## Where things are

In the `timecraft-agmo` folder inside your home folder:

| File or folder | What it holds |
|---|---|
| `dev-learnings.json` | Your notes |
| `project-names.json` | Your TimeCraft projects |
| `project-map.json` | Folders you linked to projects |
| `pending_days.json` | Days that still need notes |
| `absence.json` | Your leave and public holidays |
| `last-run.html` | The latest summary page |
| `run.log` | What the background job did |
| `.auth` | Your sign-in (keep private) |
| `app` | The scripts the background job runs |

In the plugin's source code:

| File or folder | What it does |
|---|---|
| `setup.py` | Installs everything and creates the background job |
| `run.py` | Decides what is due, runs it, shows the summary page |
| `fetch.py` | Downloads projects, leave and days to fill |
| `fill.py` | Saves your notes to TimeCraft as drafts |
| `login.py` | Opens Chrome so you can sign in |
| `session.py` | Reads and saves the sign-in |
| `skills` | The three commands you type in Claude Code |
