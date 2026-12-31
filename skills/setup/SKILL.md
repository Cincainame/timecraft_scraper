---
name: setup
description: Set up TimeCraft on this computer, update it, sign in again, or turn the automatic job off.
argument-hint: "[off]"
disable-model-invocation: true
---

# Set up TimeCraft

Argument: "$ARGUMENTS"

## 1. Find uv
Run `uv --version`. If it is not found, try `~/.local/bin/uv --version`. If that fails too, tell the user you are installing uv (free, from Astral), then run the line for their system:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh                                      # Mac
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # Windows
```

If `uv` is not on the PATH, use `~/.local/bin/uv` in the commands below.

Keep every option in those commands: they stop uv from running a Python environment or reading settings from the open project folder, which may not be trusted. In PowerShell, clear the two variables first instead of using `env -u`.

## 2. Turn off, if asked
If the argument asks to turn it off, stop or uninstall, run this, tell the user the result, and stop here:

```bash
env -u VIRTUAL_ENV -u CONDA_PREFIX uv run --directory "${CLAUDE_PLUGIN_ROOT}" --no-project --managed-python --python 3.14 setup.py --off
```

## 3. Get their agreement
If `~/timecraft-agmo/run-state.json` exists, they agreed before: skip to step 4.

Otherwise tell them the following, ask whether to go ahead, and wait for a clear yes:
- Every Friday from 6:30pm, the notes they logged are saved to their own TimeCraft as drafts, **without asking each time**.
- This never changes days that already have hours, and nothing is submitted: they review and submit it themselves.
- It runs on this computer while they are logged in, and catches up if the computer was off.

## 4. Install
First tell the user that Chrome may open, and that they should sign in with Google there. They sign in themselves: never ask for their password. Then run this with a 10-minute timeout, because it waits for them:

```bash
env -u VIRTUAL_ENV -u CONDA_PREFIX uv run --directory "${CLAUDE_PLUGIN_ROOT}" --no-project --managed-python --python 3.14 setup.py
```

If it fails, show the error and help fix the cause, for example by asking them to install Google Chrome. Then run it again, which is always safe. Do not edit the scripts or create the job some other way.

## 5. Finish
Only if it printed "Setup is done", tell the user:
- They log work with `/timecraft:log-learnings`, before Friday 6:30pm. A summary page opens after each fill.
- `/timecraft:fill` saves their notes sooner. It shows the plan and asks first, and can overwrite days that already have hours.
- `/timecraft:setup` again updates the scripts or signs in again, and `/timecraft:setup off` stops it.
- If uv was installed in step 1: restart Claude Code before logging notes.
- If `~/.claude/skills/log-learnings` exists: it is an older copy of the same skill, now replaced by the plugin. Offer to delete it, and do so only if they say yes.
