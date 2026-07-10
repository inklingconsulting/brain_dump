"""
export_snapshot.py: build a single, self-contained, READ-ONLY snapshot of the
Brain Dump page and drop it in the public website repo (C:\\_repo\\web).

Everything is baked into one file — styles, script, and a frozen copy of the
notes — so it hosts anywhere with zero dependencies and no backend. It has no
move buttons and does no live polling; it's a showcase, not the live tool.

Run:  python export_snapshot.py
Re-run any time you want to refresh the public snapshot, then deploy the web
repo as usual.
"""
import os
import sys
import json
import datetime

import config
import export_notes

HERE = os.path.dirname(os.path.abspath(__file__))
CSS_SRC = os.path.join(HERE, "web", "notes.css")
JS_SRC = os.path.join(HERE, "snapshot_preview.js")
DEMO_SRC = os.path.join(HERE, "snapshot_demo.json")

WEB_TARGET = os.environ.get("NOTE_BOT_PUBLIC_DIR", r"C:\_repo\web")
OUT_PATH = os.path.join(WEB_TARGET, "brain-dump.html")

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Ed's Brain-Dumping Bot | Ed Pelland</title>
  <meta name="description" content="A read-only snapshot of Brain Dump — a personal pipeline that turns spoken voice notes into categorized, status-tracked records via Telegram, Whisper, Claude, and BigQuery." />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" />
  <style>
{{CSS}}
  </style>
</head>
<body>

  <nav class="nav">
    <div class="nav__inner">
      <a class="nav__logo" href="index.html">
        <span class="nav__logo-name">Ed Pelland</span>
        <span class="nav__logo-tag">Brain Dump</span>
      </a>
      <a class="nav__back" href="index.html">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>
        Back to portfolio
      </a>
    </div>
  </nav>

  <header class="feed-hero">
    <div class="container">
      <p class="feed-hero__eyebrow">Brain Dump</p>
      <h1>Ed's awesome brain-dumping bot</h1>
      <p class="feed-hero__sub">
        Not gonna lie — this is my favorite app right now, and I actually use it every
        single day. The whole thing is one button and my voice: I open Telegram, hold the
        record button, ramble about whatever's on my mind, and hit send. By the time I set
        my phone down it's been transcribed, tidied up by AI, and filed into the right
        category — right here. There's simple-but-genuinely-useful organization baked in
        too: I can sweep any note into Done, Back burner, or Gave up with a single tap.
        And the whole thing lives on my phone. (Go ahead — try the buttons below. This
        is a sample set, so nothing's saved; a refresh puts it all back.)
      </p>
      <div class="feed-hero__meta">
        <span class="snap-pill">✨ Interactive demo · sample data</span>
        <span class="dot-sep">·</span>
        <span>Captured {{CAPTURED}}</span>
      </div>

      <div class="stats-strip">
        <div class="stat-mini"><div class="stat-mini__num" id="stat-total">—</div><div class="stat-mini__label">Total notes</div></div>
        <div class="stat-mini"><div class="stat-mini__num" id="stat-cats">—</div><div class="stat-mini__label">Categories</div></div>
        <div class="stat-mini"><div class="stat-mini__num" id="stat-week">—</div><div class="stat-mini__label">This week</div></div>
        <div class="stat-mini"><div class="stat-mini__num" id="stat-todos">—</div><div class="stat-mini__label">Open to-dos</div></div>
      </div>
    </div>
  </header>

  <div class="feed-controls">
    <div class="container feed-controls__inner">
      <div class="search-box">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
        <input type="search" id="search" placeholder="Search notes, tags, to-dos…" autocomplete="off" />
      </div>
      <div class="status-seg" id="status-seg"></div>
      <div class="chips" id="chips"></div>
    </div>
  </div>

  <section class="feed">
    <div class="container">
      <div class="feed__grid" id="feed-grid"></div>
    </div>
  </section>

  <footer class="footer">
    <div class="container">
      <div class="footer__inner">
        <span>Brain Dump · a project by Ed Pelland</span>
        <span>Telegram → Whisper → Claude → BigQuery</span>
      </div>
    </div>
  </footer>

  <script>window.__NOTES__ = {{DATA}};</script>
  <script>
{{JS}}
  </script>
</body>
</html>
"""

# a couple of extra styles the live page gets from elsewhere; inline them here
EXTRA_CSS = """
.nav__back { display:inline-flex; align-items:center; gap:.4rem; font-size:.875rem;
  color:var(--text-muted); transition:color .2s; }
.nav__back:hover { color:var(--accent); }
.nav__back svg { width:15px; height:15px; }
.snap-pill { display:inline-flex; align-items:center; gap:.5rem; font-family:var(--mono);
  font-size:.75rem; letter-spacing:.04em; text-transform:uppercase; color:var(--text-muted);
  background:var(--surface); border:1px solid var(--border); padding:.35rem .8rem;
  border-radius:999px; }
"""


def load_notes():
    """Curated demo set by default (safe for a public showcase). Pass --live or
    set NOTE_BOT_SNAPSHOT_LIVE=1 to snapshot your real BigQuery notes instead."""
    live = "--live" in sys.argv or os.environ.get("NOTE_BOT_SNAPSHOT_LIVE") == "1"
    if not live and os.path.exists(DEMO_SRC):
        with open(DEMO_SRC, encoding="utf-8") as f:
            return json.load(f), "curated demo set"
    return export_notes.fetch_rows(), "live BigQuery"


def build():
    notes, source = load_notes()
    print(f"  source: {source}")
    with open(CSS_SRC, encoding="utf-8") as f:
        css = f.read() + EXTRA_CSS
    with open(JS_SRC, encoding="utf-8") as f:
        js = f.read()
    captured = datetime.datetime.now().strftime("%b %-d, %Y") \
        if os.name != "nt" else datetime.datetime.now().strftime("%b %d, %Y")

    html = (PAGE
            .replace("{{CSS}}", css)
            .replace("{{JS}}", js)
            .replace("{{DATA}}", json.dumps(notes, ensure_ascii=False))
            .replace("{{CAPTURED}}", captured))

    os.makedirs(WEB_TARGET, exist_ok=True)
    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp, OUT_PATH)
    return len(notes), OUT_PATH


if __name__ == "__main__":
    n, path = build()
    print(f"Wrote snapshot of {n} notes -> {path}")
