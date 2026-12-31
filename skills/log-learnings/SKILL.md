---
name: log-learnings
description: Save a short record of work to a JSON log (~/timecraft-agmo/dev-learnings.json), grouped by project and date. Logs either a summary of the current Claude session or whatever the user says to log, for today or a past date they name. Can also map a project folder to an official project. Works in any project, with or without git. Use whenever the user says "log what I learned", "log learnings", "log changes from this chat session", "save today's learnings", "add this to my dev log", names finished work to log (e.g. "log integrating meta.cleaning.machine_translated", "log on 15 Dec about renaming variables"), says which project a folder belongs to (e.g. "map this project to merdeka sasbadi project"), or is wrapping up a coding session and wants a record of it. Not for adding logging statements to code.
argument-hint: "[on <date>] [what to log; leave empty for this session] | map this project to <project>"
disable-model-invocation: true
---

# Log learnings

## 1. Find the project and date
**Folder name:** run `git rev-parse --show-toplevel` and take the folder name of the result.
If that fails (the project does not need git), use the current folder's name. If that name is generic (home, `/`, Desktop, Downloads, tmp, src) or you cannot see the user's working directory, ask.

**If the user asks to map a folder**, e.g. "map this project to merdeka sasbadi project" or "madlad_ms is under MerdekaLLM Sasbadi":
- "This project" is the folder name above, unless they name another folder.
- Find the project they mean in `~/timecraft-agmo/project-names.json`. Their wording does not have to be exact, but copy the official name exactly. If none or several fit, ask, listing the open projects.
- Save it, then tell the user in one sentence what was mapped, and the `previous` project if it changed:

```bash
uv run --no-project --no-config --python "$HOME/timecraft-agmo/app/.venv" "${CLAUDE_SKILL_DIR}/log_learnings.py" --map --project "madlad_ms" --name "MerdekaLLM Sasbadi"
```

- If `days_still_under_others` is not empty, list those days and say their notes were not moved.
- If they also asked to log something, carry on with the steps below. If not, log nothing, skip the supervisor summary and go to step 5.
- Only map a folder when the user says so. Never save a mapping from your own guess.

**Official name:** first look for the folder name in `~/timecraft-agmo/project-map.json`, for example `{"madlad_ms": "MerdekaLLM Sasbadi"}`. If it is there, that is the official name, so do not match by name; only the closed project rule below still applies.
Otherwise, read `~/timecraft-agmo/project-names.json` and compare the folder name with each `name` under `projects`.
- Pick the one that is clearly the same project, for example folder `sasbadi_benchmark` is "MerdekaLLM Sasbadi". Copy the name exactly.
- If the folder name says little by itself, also use its parent folder, for example `sasbadi_benchmark/Benchmark` is also "MerdekaLLM Sasbadi".
- If none clearly matches, or the file is missing, there is no official name. The script then saves under `others`. Do not force a match.
- If two or more could match, ask the user.
- **Closed project:** if the matching project, or a project the user names, has `"open": false`, tell the user that the project has been closed and cannot be added. Write nothing, do not save it under `others` or another project instead, and go to step 5.

**Date:** use today unless the user names another date, e.g. "log on 15 Dec about renaming variables" or "log yesterday's bug fix".
- Turn it into `YYYY-MM-DD` for step 3. If they gave no year, use the most recent such date that is not in the future.
- The date is not part of the note, so leave it out of the wording.
- Only a date that says when to log counts. In "log fixing the 15 Dec export", the date is part of the topic, so log it under today.
- If the date is in the future or unclear, ask.
- If they name several dates, do steps 2 and 3 once for each date.

## 2. Pick what to log
There are two ways to use this skill. The limits on length and private data at the end of this step apply to both.

**A. The user said what to log** (text after `/timecraft:log-learnings`, or in their message, e.g. "log integrating meta.cleaning.machine_translated"). Log that and nothing else:
- If they gave the notes, keep their meaning and only shorten or tidy the wording. Their word is enough; it needs no proof from the session or the code.
- If they gave a topic, write 1-3 notes about that topic only, from this session. If the session does not cover it, look in the current project folder only, and its git history if it has one. If that adds nothing, log their own words as one note. Never invent details.
- **Ask before looking in any other project folder**, even to list or search it, and even if they named that project. Say which folder and why, and wait for a clear yes. If they say no, log their own words as one note.
- For a past date, only use details from work done on that date, e.g. git commits from that day. If you cannot tell when something was done, keep to their own words.
- If they gave more than 3, combine related ones to fit 3. If that would lose something, ask which to keep.

**B. Otherwise, summarise this session.** Also use this when they ask for the session itself, e.g. "log changes from this chat session". Record what was actually done, like a simple to-do list of completed work:
- Use only this session. Work that changed no files counts too, such as research, planning or finding the cause of a bug.
- If they asked for "changes", log only what was changed.
- If they gave a past date but not what to log, do not put this session's work under it. Ask what they did that day, unless they clearly mean this session.
- If the session has nothing worth logging, say so, write nothing, ask what they would like to log, and go to step 5.
- **Log 2-3 items, never more than 3.** Pick the most important and combine related work. Log 1 only if just one thing is worth it.
- Write each item as a short, straightforward action phrase, for example: "Scrape chemistry trial papers from 2020-2025", "Update and test chat api with year payload", "Fix login bug and deploy".
- A key takeaway worth remembering (a concept, the cause of a bug, a useful pattern) can be one of the items, in the same simple style.
- Skip small talk, routine edits and abandoned guesses. Only claim work is done or a fix works if it was confirmed.

**Always:**
- Keep each item to a single simple sentence under 15 words.
- Never include passwords, API keys, tokens or private personal data.
- The limit is 3 notes a day for each project (for each folder under `others`), counting notes already saved. Read that day's notes in the log first, and leave out anything they already cover.

## 3. Write with the script
Do not edit the JSON by hand. Pass the items as a JSON list on stdin. If `uv` is not found, try `~/.local/bin/uv`. If that fails too, or the `app/.venv` environment is missing, ask the user to run `/timecraft:setup` first. Never use another Python instead: one from the open project folder could run untrusted code. `--project` is the folder name. `--name` is the official name; leave it out if there is none or the folder is mapped, because the script looks that up. `--date` is the date from step 1; leave it out for today:

```bash
uv run --no-project --no-config --python "$HOME/timecraft-agmo/app/.venv" "${CLAUDE_SKILL_DIR}/log_learnings.py" --project "sasbadi_benchmark" --name "MerdekaLLM Sasbadi" --date 2025-01-15 <<'JSON'
["Fixed async timeouts by batching API calls.", "Tested chat api with year payload."]
JSON
```

Each run **adds** to what is already saved for that project on that date. Other projects and other days are not touched.

If that would make more than 3 notes, the script saves nothing and prints the saved and new notes. Then:
1. Show the user all of them as one numbered list and ask which to keep, up to 3. You can suggest combining related ones.
2. When they answer, run the script again with `--replace` and the full final list.

`--replace` swaps out all of that day's notes for the project. Use it only with a list the user chose, or when they ask to change saved notes.

The log is `~/timecraft-agmo/dev-learnings.json` (the script creates the folder if needed), stored as a list with one object per project. Under `others`, each folder keeps its own items:

```json
[
  { "MerdekaLLM Sasbadi": { "2025-01-15": ["Fixed async timeouts by batching API calls."] } },
  { "others": { "2025-01-15": { "sailcraft": ["Set up Pipenv with Python 3.10."] } } }
]
```

Add `--file PATH` if the user wants another log; `project-names.json` and `project-map.json` are then read from that file's folder. If the script reports an error, show it to the user and leave the file alone.

## 4. Confirm
Write a short summary for the supervisor (1-2 sentences, plain language, no technical jargon) describing what was logged and saved, based on the script's output. If it was not for today, say which date. Example: "Logged 3 key takeaways from today's planning discussion to the learnings log."

Then tell the user, if it applies: which earlier notes were taken out (`removed` in the output), that the notes were already saved (`added` is empty), or the `warning` text.

If the file system is temporary (for example a chat sandbox) rather than the user's computer, say that the log will not persist there.

## 5. Remind about days still to fill
Do this last, **every time the skill is used**, even if nothing was logged:

```bash
uv run --no-project --no-config --python "$HOME/timecraft-agmo/app/.venv" "${CLAUDE_SKILL_DIR}/log_learnings.py" --pending
```

- List every date in `pending`, apart from the supervisor summary. Example: "Reminder: 2 days still need to be filled: Tue 15 Dec, Wed 16 Dec."
- If `fetched_today` is false, add that the list is from `fetched_on` and may be out of date.
- If `pending` is empty, say nothing, unless there is a `warning` or error: then say the pending days could not be checked.
- Only remind, and mention they can fill a day by naming it, e.g. `/timecraft:log-learnings on 15 Dec about renaming variables`. Do not make up notes for those days or edit `pending_days.json`.
