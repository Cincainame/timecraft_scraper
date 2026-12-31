"""Installs or updates TimeCraft on this computer: scripts, sign-in, first fetch, and the job that starts run.py.
The setup skill runs it. By hand, from this folder: uv run --no-project --python 3.14 setup.py
Add --off to remove the job; the scripts, notes and session are kept."""
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

JOB = "timecraft"
ROOT = Path.home() / "timecraft-agmo"  # same default as session.py
APP = ROOT / "app"  # copied here because the plugin's own folder changes with every update
FILES = ("run.py", "fetch.py", "fill.py", "login.py", "session.py", "requirements.txt")
WINDOWS = sys.platform == "win32"
PYTHON = APP / (".venv/Scripts/python.exe" if WINDOWS else ".venv/bin/python")
PLIST = Path.home() / "Library/LaunchAgents" / f"{JOB}.plist"

# The settings let it run on battery and catch up after a missed start; both are off by default.
# schtasks reads this directly, because PowerShell's scheduler commands take about 5 seconds.
WINDOWS_TASK = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <TimeTrigger>
      <Repetition><Interval>PT30M</Interval></Repetition>
      <StartBoundary>{date.today()}T00:00:00</StartBoundary>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author"><LogonType>InteractiveToken</LogonType></Principal>
  </Principals>
  <Settings>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(str(APP / ".venv/Scripts/pythonw.exe"))}</Command>
      <Arguments>"{escape(str(APP / "run.py"))}"</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def run(*command, **options):
    subprocess.run(command, check=True, **options)


def schtasks(action, *options):
    run("schtasks", action, "/TN", JOB, *options, stdout=subprocess.DEVNULL)


def job_off():
    if WINDOWS:
        if subprocess.run(["schtasks", "/Query", "/TN", JOB], capture_output=True).returncode == 0:
            schtasks("/Delete", "/F")
    else:
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{JOB}"], stderr=subprocess.DEVNULL)
        PLIST.unlink(missing_ok=True)


def job_on():
    if WINDOWS:
        with tempfile.TemporaryDirectory() as folder:
            task = Path(folder, "task.xml")
            task.write_text(WINDOWS_TASK, encoding="utf-16")
            schtasks("/Create", "/XML", task, "/F")
        schtasks("/Run")
        return
    job_off()
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps({
        "Label": JOB,
        "ProgramArguments": [str(PYTHON), str(APP / "run.py")],
        "StartCalendarInterval": [{"Minute": 0}, {"Minute": 30}],
    }))
    for _ in range(9):  # macOS can refuse for a moment while it is still removing the old job
        if subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", PLIST]).returncode == 0:
            break
        time.sleep(1)
    run("launchctl", "kickstart", f"gui/{os.getuid()}/{JOB}")


def install():
    auth = ROOT / ".auth"
    auth.mkdir(parents=True, exist_ok=True)
    auth.chmod(0o700)  # on a Mac, other users of the computer could otherwise read the session
    APP.mkdir(exist_ok=True)
    for name in FILES:
        shutil.copyfile(Path(__file__).with_name(name), APP / name)

    uv = os.environ.get("UV", "uv")  # set by "uv run", so it works before uv is on the PATH
    if not PYTHON.exists():
        run(uv, "venv", "--managed-python", "--python", "3.14", APP / ".venv")
    run(uv, "pip", "install", "--quiet", "--python", PYTHON, "-r", APP / "requirements.txt")


def fetch_or_sign_in():
    if subprocess.run([PYTHON, APP / "fetch.py"]).returncode:
        print("Sign in with Google in the Chrome window that opens.", flush=True)
        run(PYTHON, APP / "login.py")
        run(PYTHON, APP / "fetch.py")


def check_first_run():
    """The job was started when it was created. This file shows that it could fetch by itself."""
    state = ROOT / "run-state.json"
    for _ in range(60):
        if state.exists() and '"fetch"' in state.read_text(encoding="utf-8"):
            return
        time.sleep(1)
    sys.exit(f"The job was created, but its first run did not finish. See {ROOT / 'run.log'}.")


def main():
    if "--off" in sys.argv:
        job_off()
        print("The job is off. Your notes and scripts were kept.")
        return
    install()
    fetch_or_sign_in()
    job_on()
    check_first_run()
    print("Setup is done. The job runs every 30 minutes while you are logged in.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f"Setup stopped: {Path(error.cmd[0]).name} failed. The reason is in the output above.")
