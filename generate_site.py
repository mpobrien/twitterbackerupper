import json
from pathlib import Path

BACKUPS_DIR = Path("backups")


def load_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    seen, records = set(), []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line.strip())
            if r["id"] not in seen:
                seen.add(r["id"])
                records.append(r)
        except (json.JSONDecodeError, KeyError):
            pass
    return records


def slim(record: dict) -> dict:
    media = []
    for m in record.get("media", []):
        local = m.get("local_path")
        src = None
        if local:
            try:
                src = str(Path(local).relative_to(BACKUPS_DIR))
            except ValueError:
                src = local
        media.append({"type": m.get("type"), "src": src, "url": m.get("url")})
    return {
        "id":     record.get("id", ""),
        "text":   record.get("text", ""),
        "date":   record.get("created_at", ""),
        "url":    record.get("url", ""),
        "name":   record.get("author", {}).get("name", ""),
        "handle": record.get("author", {}).get("screen_name", ""),
        "media":  [m for m in media if m["src"] or m["url"]],
    }


def build_html(bookmarks: list, likes: list) -> str:
    data_js = json.dumps({"bookmarks": bookmarks, "likes": likes}, ensure_ascii=False)
    return TEMPLATE.replace("__DATA__", data_js)


def main():
    bookmarks = [slim(r) for r in load_jsonl(BACKUPS_DIR / "bookmarks" / "tweets.jsonl")]
    likes     = [slim(r) for r in load_jsonl(BACKUPS_DIR / "likes" / "tweets.jsonl")]

    out = BACKUPS_DIR / "index.html"
    out.write_text(build_html(bookmarks, likes), encoding="utf-8")

    print(f"Generated {out}  ({len(bookmarks)} bookmarks, {len(likes)} likes)")
    print(f"Serve:  python3 -m http.server 8080 --directory backups")
    print(f"Open:   http://localhost:8080")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Twitter Backup</title>
<style>
:root {
  --blue: #1d9bf0;
  --bg: #f0f2f5;
  --card: #fff;
  --text: #0f1419;
  --sub: #536471;
  --border: #e1e8ed;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: var(--bg); color: var(--text); }

/* ── header ── */
.header {
  background: #fff;
  border-bottom: 1px solid var(--border);
  padding: 10px 16px;
  position: sticky; top: 0; z-index: 100;
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
}
.logo { font-weight: 800; font-size: 1rem; color: var(--blue); white-space: nowrap; }
.search-wrap { position: relative; flex: 1; min-width: 160px; max-width: 380px; }
.search-wrap svg { position: absolute; left: 10px; top: 50%; transform: translateY(-50%); color: var(--sub); pointer-events: none; }
#search {
  width: 100%; padding: 7px 12px 7px 34px;
  border: 1px solid var(--border); border-radius: 20px;
  font-size: 0.88rem; background: var(--bg); outline: none;
  transition: border-color .15s;
}
#search:focus { border-color: var(--blue); }
.tabs { display: flex; gap: 4px; }
.tab {
  padding: 6px 14px; border: 1px solid var(--border); border-radius: 20px;
  cursor: pointer; font-size: 0.82rem; font-weight: 600;
  background: #fff; color: var(--sub); transition: all .15s;
}
.tab:hover { border-color: var(--blue); color: var(--blue); }
.tab.active { background: var(--blue); color: #fff; border-color: var(--blue); }
.result-count { font-size: 0.8rem; color: var(--sub); white-space: nowrap; }

/* ── grid ── */
#grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 10px; padding: 14px;
  max-width: 1400px; margin: 0 auto;
}

/* ── card ── */
.card {
  background: var(--card); border: 1px solid var(--border);
  border-radius: 12px; padding: 14px;
  display: flex; flex-direction: column; gap: 10px;
  box-shadow: 0 1px 2px rgba(0,0,0,.05);
}
.card-head { display: flex; align-items: center; gap: 10px; }
.avatar {
  width: 36px; height: 36px; border-radius: 50%; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-weight: 700; font-size: 0.95rem; color: #fff;
}
.aname { font-weight: 700; font-size: 0.88rem; line-height: 1.2; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ahandle { font-size: 0.78rem; color: var(--sub); }
.card-text { font-size: 0.9rem; line-height: 1.55; white-space: pre-wrap; word-break: break-word; }

/* ── media grid ── */
.media-grid { display: grid; gap: 3px; border-radius: 10px; overflow: hidden; }
.media-grid.n1 { grid-template-columns: 1fr; }
.media-grid.n2 { grid-template-columns: 1fr 1fr; }
.media-grid.n3 { grid-template-columns: 1fr 1fr; }
.media-grid.n3 .mi:first-child { grid-column: 1/-1; }
.media-grid.n4 { grid-template-columns: 1fr 1fr; }
.mi { aspect-ratio: 16/9; overflow: hidden; background: #000; position: relative; }
.mi.photo { cursor: zoom-in; }
.mi img { width: 100%; height: 100%; object-fit: cover; display: block; transition: opacity .15s; }
.mi.photo:hover img { opacity: .88; }
.mi video { width: 100%; height: 100%; object-fit: cover; display: block; }

.card-foot { display: flex; align-items: center; justify-content: space-between; font-size: 0.76rem; color: var(--sub); }
.orig-link { color: var(--blue); text-decoration: none; font-weight: 500; }
.orig-link:hover { text-decoration: underline; }

/* ── pagination ── */
#pagination { display: flex; align-items: center; justify-content: center; flex-wrap: wrap; gap: 6px; padding: 20px 16px; }
.pbtn {
  padding: 5px 13px; border: 1px solid var(--border); border-radius: 20px;
  background: #fff; cursor: pointer; font-size: 0.82rem; transition: all .15s;
}
.pbtn:hover:not(:disabled) { border-color: var(--blue); color: var(--blue); }
.pbtn.cur { background: var(--blue); color: #fff; border-color: var(--blue); }
.pbtn:disabled { opacity: .35; cursor: default; }
.page-jump { display: flex; align-items: center; gap: 5px; font-size: 0.82rem; color: var(--sub); margin-left: 6px; }
.page-jump input {
  width: 48px; padding: 4px 7px; text-align: center;
  border: 1px solid var(--border); border-radius: 20px;
  font-size: 0.82rem; outline: none; transition: border-color .15s;
}
.page-jump input:focus { border-color: var(--blue); }

/* ── empty ── */
.empty { grid-column: 1/-1; text-align: center; padding: 60px 20px; color: var(--sub); }
.empty h2 { margin-bottom: 6px; }

/* ── lightbox ── */
#lb { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.92); z-index: 999; flex-direction: column; align-items: center; justify-content: center; }
#lb.on { display: flex; }
#lb-media { display: flex; align-items: center; justify-content: center; max-width: 92vw; max-height: 82vh; }
#lb-media img { max-width: 100%; max-height: 82vh; object-fit: contain; border-radius: 4px; display: block; }
#lb-media video { max-width: 100%; max-height: 82vh; border-radius: 4px; display: block; }
#lb-bar { display: flex; align-items: center; gap: 16px; margin-top: 14px; }
.lb-btn {
  background: rgba(255,255,255,.15); border: none; color: #fff;
  width: 40px; height: 40px; border-radius: 50%; font-size: 1.1rem;
  cursor: pointer; display: flex; align-items: center; justify-content: center;
  transition: background .15s;
}
.lb-btn:hover { background: rgba(255,255,255,.28); }
.lb-btn:disabled { opacity: .25; cursor: default; }
#lb-counter { color: rgba(255,255,255,.7); font-size: 0.85rem; min-width: 40px; text-align: center; }
#lb-close {
  position: absolute; top: 14px; right: 18px;
  background: rgba(255,255,255,.15); border: none; color: #fff;
  width: 36px; height: 36px; border-radius: 50%; font-size: 1.1rem;
  cursor: pointer; display: flex; align-items: center; justify-content: center;
  transition: background .15s;
}
#lb-close:hover { background: rgba(255,255,255,.28); }
</style>
</head>
<body>

<div class="header">
  <span class="logo">🐦 Backup</span>
  <div class="search-wrap">
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/></svg>
    <input id="search" type="search" placeholder="Search tweets, authors…" autocomplete="off">
  </div>
  <div class="tabs">
    <button class="tab active" data-tab="bookmarks">Bookmarks <span id="n-bookmarks"></span></button>
    <button class="tab" data-tab="likes">Likes <span id="n-likes"></span></button>
  </div>
  <span class="result-count" id="result-count"></span>
</div>

<div id="grid"></div>
<div id="pagination"></div>
<div id="lb">
  <button id="lb-close" onclick="lbClose()">✕</button>
  <div id="lb-media"></div>
  <div id="lb-bar">
    <button class="lb-btn" id="lb-prev" onclick="lbStep(-1)">←</button>
    <span id="lb-counter"></span>
    <button class="lb-btn" id="lb-next" onclick="lbStep(1)">→</button>
  </div>
</div>

<script>
const DATA = __DATA__;
const PAGE = 48;
const COLORS = ['#1d9bf0','#7856ff','#ff7a00','#00ba7c','#f91880','#ff6c5f'];

let tab = 'bookmarks', query = '', page = 0, filtered = [];
let PAGE_MEDIA = []; // media list per card in the current rendered page
let lbCard = 0, lbIdx = 0;

function color(s) {
  let h = 0;
  for (const c of s || '') h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return COLORS[h % COLORS.length];
}

function fmtDate(s) {
  try { return new Date(s).toLocaleDateString('en-US', {month:'short',day:'numeric',year:'numeric'}); }
  catch { return s || ''; }
}

function esc(s) {
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function mediaHtml(items, cardIdx) {
  const valid = items.filter(m => m.src || m.url).slice(0, 4);
  if (!valid.length) return '';
  const n = valid.length;
  const cells = valid.map((m, i) => {
    const src = esc(m.src || m.url);
    if (m.type === 'photo') {
      return `<div class="mi photo" onclick="lbOpen(${cardIdx},${i})"><img src="${src}" loading="lazy" alt=""></div>`;
    }
    return `<div class="mi"><video src="${src}" controls preload="none"></video></div>`;
  }).join('');
  return `<div class="media-grid n${n}">${cells}</div>`;
}

function cardHtml(t, cardIdx) {
  const initial = (t.name || t.handle || '?')[0].toUpperCase();
  const bg = color(t.handle || t.name);
  return `<div class="card">
    <div class="card-head">
      <div class="avatar" style="background:${bg}">${esc(initial)}</div>
      <div>
        <div class="aname">${esc(t.name)}</div>
        <div class="ahandle">@${esc(t.handle)}</div>
      </div>
    </div>
    <div class="card-text">${esc(t.text).replace(/\n/g,'<br>')}</div>
    ${mediaHtml(t.media || [], cardIdx)}
    <div class="card-foot">
      <span>${fmtDate(t.date)}</span>
      <a class="orig-link" href="${esc(t.url)}" target="_blank" rel="noopener">↗ Original</a>
    </div>
  </div>`;
}

function filter() {
  const all = DATA[tab] || [];
  const q = query.toLowerCase();
  filtered = q
    ? all.filter(t => (t.text||'').toLowerCase().includes(q)
        || (t.name||'').toLowerCase().includes(q)
        || (t.handle||'').toLowerCase().includes(q))
    : all;
  page = 0;
  render();
}

function render() {
  const slice = filtered.slice(page * PAGE, (page + 1) * PAGE);
  PAGE_MEDIA = slice.map(t => (t.media || []).filter(m => m.src || m.url).slice(0, 4));
  const grid = document.getElementById('grid');
  grid.innerHTML = slice.length
    ? slice.map((t, i) => cardHtml(t, i)).join('')
    : '<div class="empty"><h2>No results</h2><p>Try a different search.</p></div>';

  document.getElementById('result-count').textContent =
    query ? `${filtered.length} of ${(DATA[tab]||[]).length}` : `${filtered.length} tweets`;

  renderPager();
}

function renderPager() {
  const pages = Math.ceil(filtered.length / PAGE);
  const el = document.getElementById('pagination');
  if (pages <= 1) { el.innerHTML = ''; return; }

  const show = new Set([0, pages-1, page, page-1, page+1].filter(p => p>=0 && p<pages));
  let html = `<button class="pbtn" onclick="go(${page-1})" ${page===0?'disabled':''}>← Prev</button>`;
  let prev = -1;
  for (const p of [...show].sort((a,b)=>a-b)) {
    if (prev !== -1 && p > prev+1) html += '<span style="color:var(--sub)">…</span>';
    html += `<button class="pbtn${p===page?' cur':''}" onclick="go(${p})">${p+1}</button>`;
    prev = p;
  }
  html += `<button class="pbtn" onclick="go(${page+1})" ${page>=pages-1?'disabled':''}>Next →</button>`;
  html += `<span class="page-jump">
    <span>go to</span>
    <input id="page-input" type="number" min="1" max="${pages}" placeholder="${page+1}"
      onkeydown="if(event.key==='Enter'){const v=parseInt(this.value);if(v>=1&&v<=${pages})go(v-1);this.value='';this.placeholder=page+1;}">
    <span>of ${pages}</span>
  </span>`;
  el.innerHTML = html;
}

function go(p) {
  page = p;
  render();
  window.scrollTo({top:0, behavior:'smooth'});
}

function lbOpen(cardIdx, mediaIdx) {
  lbCard = cardIdx;
  lbIdx = mediaIdx;
  lbRender();
  document.getElementById('lb').classList.add('on');
}

function lbRender() {
  const items = PAGE_MEDIA[lbCard] || [];
  const m = items[lbIdx];
  if (!m) return;
  const src = m.src || m.url;
  const el = document.getElementById('lb-media');
  if (m.type === 'photo') {
    el.innerHTML = `<img src="${esc(src)}" alt="">`;
  } else {
    el.innerHTML = `<video src="${esc(src)}" controls autoplay></video>`;
  }
  const multi = items.length > 1;
  document.getElementById('lb-bar').style.display = multi ? 'flex' : 'none';
  document.getElementById('lb-prev').disabled = lbIdx === 0;
  document.getElementById('lb-next').disabled = lbIdx === items.length - 1;
  document.getElementById('lb-counter').textContent = multi ? `${lbIdx + 1} / ${items.length}` : '';
}

function lbStep(dir) {
  const items = PAGE_MEDIA[lbCard] || [];
  lbIdx = Math.max(0, Math.min(items.length - 1, lbIdx + dir));
  lbRender();
}

function lbClose() {
  document.getElementById('lb').classList.remove('on');
  document.getElementById('lb-media').innerHTML = '';
}

document.getElementById('lb').addEventListener('click', e => {
  if (e.target === document.getElementById('lb')) lbClose();
});

document.addEventListener('keydown', e => {
  if (!document.getElementById('lb').classList.contains('on')) return;
  if (e.key === 'Escape')      lbClose();
  if (e.key === 'ArrowLeft')   lbStep(-1);
  if (e.key === 'ArrowRight')  lbStep(1);
});

document.querySelectorAll('.tab').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    btn.classList.add('active');
    tab = btn.dataset.tab;
    document.getElementById('search').value = '';
    query = '';
    filter();
  });
});

let debounce;
document.getElementById('search').addEventListener('input', e => {
  clearTimeout(debounce);
  debounce = setTimeout(() => { query = e.target.value; filter(); }, 180);
});

// Init
const fmt = n => n ? `(${n})` : '';
document.getElementById('n-bookmarks').textContent = fmt((DATA.bookmarks||[]).length);
document.getElementById('n-likes').textContent     = fmt((DATA.likes||[]).length);
filter();
</script>
</body>
</html>"""


if __name__ == "__main__":
    main()
