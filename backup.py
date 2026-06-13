import argparse
import asyncio
import json
import os
import urllib.parse
from pathlib import Path

import httpx
from dotenv import load_dotenv
from twikit import Client
from twikit.x_client_transaction import ClientTransaction

# twikit's ClientTransaction scrapes Twitter's JS to generate request signatures.
# It breaks whenever Twitter changes their JS bundle. Patch it to degrade gracefully.
_orig_init = ClientTransaction.init
_orig_generate = ClientTransaction.generate_transaction_id

async def _patched_init(self, session, headers):
    try:
        await _orig_init(self, session, headers)
    except Exception as e:
        print(f"  (transaction init failed: {e} — continuing without)")
        self.home_page_response = True
        self.key = ""
        self.key_bytes = []
        self.animation_key = ""

def _patched_generate(self, method, path, **kwargs):
    try:
        return _orig_generate(self, method=method, path=path, **kwargs)
    except Exception:
        return ""

ClientTransaction.init = _patched_init
ClientTransaction.generate_transaction_id = _patched_generate

load_dotenv()

USERNAME = os.getenv("TWITTER_USERNAME")
EMAIL    = os.getenv("TWITTER_EMAIL")
PASSWORD = os.getenv("TWITTER_PASSWORD")

COOKIE_FILE      = "cookies.json"
BACKUPS_DIR      = Path("backups")
RATE_LIMIT_DELAY = 2.0


# ── helpers ──────────────────────────────────────────────────────────────────

def _best_video_url(variants: list) -> str | None:
    mp4 = [v for v in variants if v.get("content_type") == "video/mp4"]
    return max(mp4, key=lambda v: v.get("bitrate", 0))["url"] if mp4 else None


def _media_to_dict(media) -> dict:
    entry = {"type": media.type}
    if media.type == "photo":
        entry["url"] = getattr(media, "media_url_https", None) or getattr(media, "media_url", None)
    elif media.type in ("video", "animated_gif"):
        info = getattr(media, "video_info", None) or {}
        variants = [
            {"content_type": v.get("content_type", ""), "bitrate": v.get("bitrate", 0), "url": v.get("url", "")}
            for v in info.get("variants", [])
        ]
        entry["variants"] = variants
        entry["url"] = _best_video_url(variants)
    return entry


def tweet_to_dict(tweet) -> dict:
    media = [_media_to_dict(m) for m in (getattr(tweet, "media", None) or [])]
    return {
        "id":             tweet.id,
        "text":           tweet.text,
        "created_at":     tweet.created_at,
        "author": {
            "id":          tweet.user.id,
            "name":        tweet.user.name,
            "screen_name": tweet.user.screen_name,
        },
        "url":            f"https://twitter.com/{tweet.user.screen_name}/status/{tweet.id}",
        "lang":           getattr(tweet, "lang", None),
        "reply_count":    getattr(tweet, "reply_count", None),
        "retweet_count":  getattr(tweet, "retweet_count", None),
        "favorite_count": getattr(tweet, "favorite_count", None),
        "media":          media,
    }


def url_to_ext(url: str) -> str:
    clean = url.split("?")[0]
    parts = clean.rsplit(".", 1)
    return parts[-1] if len(parts) == 2 and len(parts[-1]) <= 4 else "bin"


def load_known_ids(jsonl_path: Path) -> set:
    if not jsonl_path.exists():
        return set()
    ids = set()
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        try:
            ids.add(json.loads(line)["id"])
        except (json.JSONDecodeError, KeyError):
            pass
    return ids


def get_user_id_from_cookies(cookie_file: str) -> str | None:
    try:
        cookies = json.loads(Path(cookie_file).read_text())
        twid = cookies.get("twid") if isinstance(cookies, dict) else next(
            (c["value"] for c in cookies if c.get("name") == "twid"), None
        )
        if twid:
            decoded = urllib.parse.unquote(twid)
            if decoded.startswith("u="):
                return decoded[2:]
    except Exception:
        pass
    return None


# ── media download ────────────────────────────────────────────────────────────

async def download_media(http: httpx.AsyncClient, url: str, dest: Path) -> bool:
    if dest.exists():
        return True
    print(f"    ↓ {dest.name} ...", end="", flush=True)
    try:
        resp = await http.get(
            url, follow_redirects=True,
            timeout=httpx.Timeout(connect=10, read=30, write=30, pool=10)
        )
        resp.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)
        print(f" {len(resp.content) // 1024}KB")
        return True
    except Exception as e:
        print(f" FAILED ({e})")
        return False


# ── core backup loop ──────────────────────────────────────────────────────────

async def run_backup(kind: str, first_page, http: httpx.AsyncClient,
                     no_media: bool = False, limit: int | None = None):
    """Fetch pages and write each tweet to JSONL immediately. Stops when known tweets are reached."""
    out_dir    = BACKUPS_DIR / kind
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "tweets.jsonl"
    media_dir  = out_dir / "media"

    known_ids = load_known_ids(jsonl_path)
    if known_ids:
        print(f"  Resuming: {len(known_ids)} tweets already on disk, fetching only newer ones")

    written = skipped = page_num = 0
    result = first_page

    with jsonl_path.open("a", encoding="utf-8") as f:
        while result is not None:
            page = list(result)
            if not page:
                break

            hit_known = False
            for tweet in page:
                if limit is not None and written >= limit:
                    print(f"  Reached --limit {limit}, stopping.")
                    hit_known = True
                    break

                if tweet.id in known_ids:
                    print(f"  Reached already-saved tweet {tweet.id} — stopping.")
                    hit_known = True
                    break

                try:
                    record = tweet_to_dict(tweet)
                except Exception as e:
                    skipped += 1
                    print(f"  Skipping {tweet.id} (parse error: {e})")
                    continue

                media_items = [m for m in record["media"] if m.get("url")]
                suffix = f" ({len(media_items)} media)" if media_items else ""
                print(f"  [{written + 1}] {record['id']} @{record['author']['screen_name']}{suffix}")

                if not no_media:
                    for i, m in enumerate(record["media"]):
                        url = m.get("url")
                        if not url:
                            continue
                        dest = media_dir / f"{record['id']}_{i}.{url_to_ext(url)}"
                        if await download_media(http, url, dest):
                            m["local_path"] = str(dest)

                f.write(json.dumps(record, ensure_ascii=False) + "\n")
                f.flush()
                known_ids.add(tweet.id)
                written += 1

            if hit_known:
                break

            # Fetch next page
            page_num += 1
            print(f"  — page {page_num} done ({written} written), fetching next page...")
            await asyncio.sleep(RATE_LIMIT_DELAY)
            try:
                result = await result.next()
            except Exception as e:
                print(f"  Pagination ended: {e}")
                break

    msg = f"Done: {written} new {kind} → {jsonl_path}"
    if skipped:
        msg += f" ({skipped} skipped due to parse errors)"
    print(msg)


# ── main ──────────────────────────────────────────────────────────────────────

async def main():
    parser = argparse.ArgumentParser(description="Back up Twitter likes and bookmarks.")
    parser.add_argument("--cookies", default="cookies.json", metavar="PATH",
                        help="Path to cookies.json (default: cookies.json)")
    parser.add_argument("--output", default="backups", metavar="DIR",
                        help="Root directory for backups (default: backups)")
    parser.add_argument("--only", choices=["bookmarks", "likes"],
                        help="Fetch only bookmarks or only likes")
    parser.add_argument("--no-media", action="store_true",
                        help="Skip downloading images and videos")
    parser.add_argument("--limit", type=int, metavar="N",
                        help="Stop after saving N new tweets (useful for testing)")
    args = parser.parse_args()

    global COOKIE_FILE, BACKUPS_DIR
    COOKIE_FILE = args.cookies
    BACKUPS_DIR = Path(args.output)

    client = Client("en-US")

    if Path(COOKIE_FILE).exists():
        print(f"Loading session cookies from {COOKIE_FILE}...")
        client.load_cookies(COOKIE_FILE)
    elif all([USERNAME, EMAIL, PASSWORD]):
        print("Logging in...")
        await client.login(auth_info_1=USERNAME, auth_info_2=EMAIL, password=PASSWORD)
        client.save_cookies(COOKIE_FILE)
        print(f"Session saved to {COOKIE_FILE}")
    else:
        raise SystemExit(
            "No session found. Either:\n"
            "  • Set TWITTER_USERNAME, TWITTER_EMAIL, TWITTER_PASSWORD in .env\n"
            "  • Or run: python login_google.py"
        )

    kwargs = {"no_media": args.no_media, "limit": args.limit}

    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}) as http:

        if args.only != "likes":
            print("\nFetching bookmarks...")
            try:
                await run_backup("bookmarks", await client.get_bookmarks(count=100), http, **kwargs)
            except Exception as e:
                print(f"Bookmarks failed: {e}")

        if args.only != "bookmarks":
            print("\nFetching likes...")
            try:
                user_id = get_user_id_from_cookies(COOKIE_FILE)
                if not user_id:
                    raise RuntimeError("Could not find user ID in cookies (twid cookie missing).")
                await run_backup("likes", await client.get_user_tweets(user_id, "Likes", count=100), http, **kwargs)
            except Exception as e:
                print(f"Likes failed: {e}")

    print("\nAll done!")


if __name__ == "__main__":
    asyncio.run(main())
