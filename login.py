"""Opens real Chrome, waits for you to sign in by hand, then saves the TimeCraft session."""
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from session import AUTH_DIR, SITE, save_session

TIMEOUT_SECONDS = 10 * 60
TOKEN_KEY = "agmotimesheet.accessToken"


def find_chrome():
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if mac.exists():
        return mac
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if base := os.environ.get(var):
            exe = Path(base, "Google/Chrome/Application/chrome.exe")
            if exe.exists():
                return exe
    sys.exit("Google Chrome was not found.")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def connect(p, port):
    for attempt in range(40):
        time.sleep(0.5)
        try:
            return p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        except PlaywrightError:
            if attempt == 39:
                raise


def wait_for_sign_in(browser, context):
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if not browser.is_connected() or not context.pages:
            sys.exit("Chrome was closed before sign-in finished.")
        for page in context.pages:
            if not page.url.startswith(f"{SITE}/"):
                continue
            try:
                if page.evaluate("k => localStorage.getItem(k)", TOKEN_KEY):
                    return page
            except PlaywrightError:
                pass  # The page is mid-navigation; the next pass retries.
        try:
            context.pages[0].wait_for_timeout(1000)
        except (PlaywrightError, IndexError):
            time.sleep(1)
    sys.exit("Timed out waiting for sign-in.")


def main():
    chrome, port = find_chrome(), free_port()
    AUTH_DIR.mkdir(parents=True, exist_ok=True)
    # A separate profile: Chrome does not allow automating your everyday one.
    subprocess.Popen([
        chrome,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={AUTH_DIR / 'chrome-profile'}",
        "--no-first-run",
        "--no-default-browser-check",
        f"{SITE}/myweek",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    with sync_playwright() as p:
        browser = connect(p, port)
        try:
            context = browser.contexts[0]
            print("Sign in with Google in the Chrome window that just opened (10 minute limit)...", flush=True)
            page = wait_for_sign_in(browser, context)

            cookies = context.cookies(f"{SITE}/api/v1/auth/refresh")
            if not cookies:
                sys.exit("Signed in, but TimeCraft set no session cookie to save.")
            save_session({c["name"]: c["value"] for c in cookies})

            # Hand the session over: if Chrome kept a copy, both could try to refresh it.
            page.evaluate("k => localStorage.removeItem(k)", TOKEN_KEY)
            context.clear_cookies(domain=urlsplit(SITE).hostname)

            print("Session saved.")
            for c in cookies:
                expires = datetime.fromtimestamp(c["expires"]) if c["expires"] > 0 else "when the browser closes"
                print(f'  cookie "{c["name"]}" expires: {expires}')
        finally:
            if browser.is_connected():
                try:
                    browser.new_browser_cdp_session().send("Browser.close")
                except PlaywrightError:
                    pass  # Chrome can drop the connection before it replies.


if __name__ == "__main__":
    main()
