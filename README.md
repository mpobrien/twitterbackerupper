# twitterbackerupper

Backs up your Twitter/X liked tweets and bookmarks — including media — to local JSON files, and generates a static site to browse them.

## Setup

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

## Login

**Google / any OAuth login (SSH-friendly):**
```bash
venv/bin/python login_google.py
```
Opens Twitter login in your browser. Complete login, then paste your cookies when prompted (use the [Cookie-Editor](https://cookie-editor.com) extension → Export as JSON).

**Username + password login:**
```
cp .env.example .env
# fill in TWITTER_USERNAME, TWITTER_EMAIL, TWITTER_PASSWORD
```

## Run

```bash
venv/bin/python backup.py
```

- Saves to `backups/bookmarks/tweets.jsonl` and `backups/likes/tweets.jsonl`
- Downloads images and videos to `backups/*/media/`
- Re-runs are incremental — stops when it reaches already-saved tweets

## Browse

```bash
venv/bin/python generate_site.py
python3 -m http.server 8080 --directory backups
# open http://localhost:8080
```

Search by text or author, tab between bookmarks and likes, click images to zoom.

## Files

| File | Purpose |
|------|---------|
| `backup.py` | Fetches and saves tweets + media |
| `login_google.py` | Browser-based login (no password stored) |
| `generate_site.py` | Generates `backups/index.html` from saved data |
| `cookies.json` | Saved session (auto-created, do not commit) |
| `backups/` | All saved data and generated site |
