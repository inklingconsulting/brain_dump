"""
Local control server for the Brain Dump notes page.

This serves the static web/ folder AND exposes a tiny API so the page's move
buttons can actually change a note's lifecycle status. It runs on YOUR machine,
using your GCP credentials — a browser can't (and shouldn't) talk to BigQuery
directly.

Endpoints:
  GET  /api/ping             -> {"ok": true}     (page uses this to show buttons)
  POST /api/status           -> body {note_id, status}; records the move and
                                 refreshes notes.json immediately.

A public/static deploy simply won't have these endpoints, so the page detects
that and falls back to read-only. Run:  python serve_notes.py  (or the .bat).
"""
import json
import os
import sys
import time
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(HERE, "web")
sys.path.insert(0, HERE)  # import the bot's modules

import config
import bq_status
import export_notes

PORT = int(os.environ.get("NOTE_BOT_PORT", "8000"))
# Re-pull notes.json from BigQuery on this cadence so the dashboard stays fresh
# even when the bot isn't the one pushing updates. 0 disables the timer.
REFRESH_SECS = int(os.environ.get("NOTE_BOT_REFRESH_SECS", "60"))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        # serve files out of web/ regardless of the process's cwd
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def _json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/ping":
            self._json(200, {"ok": True})
            return
        super().do_GET()  # normal static file serving

    def do_POST(self):
        if self.path.split("?")[0] != "/api/status":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
            note_id = data.get("note_id", "")
            status = data.get("status", "")
            if not note_id or status not in config.STATUSES:
                self._json(400, {"error": "bad note_id or status"})
                return
            err = bq_status.set_status(note_id, status, source="website")
            if err:
                self._json(500, {"error": err})
                return
            export_notes.export()  # rewrite notes.json so the page is instant
            self._json(200, {"ok": True, "note_id": note_id, "status": status})
        except Exception as e:
            self._json(500, {"error": str(e)})

    def log_message(self, *args):
        pass  # keep the console quiet


def _auto_refresh(interval):
    """Background loop: rebuild notes.json from BigQuery every `interval` secs."""
    while True:
        time.sleep(interval)
        try:
            n, _ = export_notes.export()
            print(f"  [refresh] notes.json ({n} notes)")
        except Exception as e:
            print(f"  [refresh] failed: {e}")


def main():
    print(f"Brain Dump control server -> http://localhost:{PORT}/notes.html")
    print(f"Serving {WEB_DIR}   (move buttons are LIVE)   Ctrl+C to stop")
    if REFRESH_SECS > 0:
        print(f"Auto-refreshing notes.json every {REFRESH_SECS}s from BigQuery.")
        threading.Thread(target=_auto_refresh, args=(REFRESH_SECS,), daemon=True).start()
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
