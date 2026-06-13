import glob
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

COOKIE_FILE = "cookies.json"
TWITTER_HOSTS = ("%twitter.com", "%x.com")
COOKIE_EDITOR_INSTRUCTIONS = """\
  1. Open https://x.com in your local browser and log in (Google or any method)
  2. Install the 'Cookie-Editor' extension (Chrome or Firefox)
  3. Go to x.com, open Cookie-Editor, click Export → Export as JSON
  4. Paste the JSON below, then press Ctrl+D on a new line:
"""


def is_ssh() -> bool:
    return bool(os.getenv("SSH_CLIENT") or os.getenv("SSH_TTY"))


def open_browser(url: str) -> bool:
    for cmd in (["xdg-open"], ["firefox"], ["google-chrome"], ["chromium-browser"]):
        try:
            subprocess.Popen(cmd + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except FileNotFoundError:
            continue
    return False


def find_firefox_db() -> str | None:
    patterns = [
        "~/.mozilla/firefox/*/cookies.sqlite",
        "~/.var/app/org.mozilla.firefox/.mozilla/firefox/*/cookies.sqlite",
    ]
    for pattern in patterns:
        matches = glob.glob(os.path.expanduser(pattern))
        if matches:
            return matches[0]
    return None


def read_firefox_cookies() -> list | None:
    db_path = find_firefox_db()
    if not db_path:
        return None
    tmp = tempfile.mktemp(suffix=".sqlite")
    shutil.copy2(db_path, tmp)
    try:
        conn = sqlite3.connect(tmp)
        rows = conn.execute(
            "SELECT name, value, host, path FROM moz_cookies "
            "WHERE host LIKE ? OR host LIKE ?",
            TWITTER_HOSTS,
        ).fetchall()
        conn.close()
        return [{"name": r[0], "value": r[1], "domain": r[2], "path": r[3]} for r in rows]
    finally:
        os.unlink(tmp)


def to_twikit_format(cookies) -> dict:
    """twikit expects {name: value}. Cookie-Editor exports [{name, value, domain, ...}]."""
    if isinstance(cookies, dict):
        return cookies
    return {c["name"]: c["value"] for c in cookies}


def save_cookies(cookies):
    flat = to_twikit_format(cookies)
    if "auth_token" not in flat:
        print("Error: auth_token not found in cookies — make sure you are logged into x.com.")
        sys.exit(1)
    Path(COOKIE_FILE).write_text(json.dumps(flat, indent=2))
    print(f"Saved {len(flat)} cookies to {COOKIE_FILE}")
    print("Run: python backup.py")


def paste_mode():
    print(COOKIE_EDITOR_INSTRUCTIONS)
    try:
        raw = sys.stdin.read().strip()
        cookies = json.loads(raw)
    except json.JSONDecodeError:
        print("Error: invalid JSON.")
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(0)
    save_cookies(cookies)


def local_mode():
    print("Opening Twitter login in your browser...")
    if not open_browser("https://x.com/i/flow/login"):
        print("Could not open a browser. Switching to paste mode.\n")
        paste_mode()
        return

    print("Complete login in your browser, then press Enter here.")
    input()

    cookies = read_firefox_cookies()
    if cookies and any(c.get("name") == "auth_token" for c in cookies):
        save_cookies(cookies)
    else:
        print("Couldn't read Firefox cookies automatically. Switching to paste mode.\n")
        paste_mode()


def main():
    if is_ssh():
        print("SSH session detected — using paste mode.\n")
        paste_mode()
    else:
        local_mode()


if __name__ == "__main__":
    main()
