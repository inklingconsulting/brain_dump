"""
export_notes.py: pull the notes table out of BigQuery and write it as a static
JSON feed the notes page reads (notes.json, right next to notes.html).

Why a JSON file instead of querying BigQuery from the browser: the page is a
static file. We can't ship GCP credentials to the browser, and we don't want to.
So this script (which DOES have credentials via ADC) does the query and drops a
small, public-safe JSON file next to the page. The page just fetches that file
and re-fetches it periodically to stay live.

Public-safe: we deliberately DROP raw transcript and audio_file (local paths /
Telegram file ids) and only publish the cleaned note, title, category, tags,
action items and timestamp.

Run:  python export_notes.py
It's cheap and idempotent - run it on a schedule (Task Scheduler) and/or let the
bot call it after each new note so the feed stays fresh.
"""
import os
import json
import datetime

import config

# Write notes.json into the web/ subfolder next to notes.html. Override with
# NOTE_BOT_WEB_DIR if you ever want the feed written somewhere else.
OUT_DIR = os.environ.get(
    "NOTE_BOT_WEB_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "web"),
)
OUT_PATH = os.path.join(OUT_DIR, "notes.json")

# How many notes to publish. Plenty for a personal feed; keeps the file small.
LIMIT = int(os.environ.get("NOTE_BOT_FEED_LIMIT", "500"))


def fetch_rows():
    from google.cloud import bigquery
    import bq_status
    client = bigquery.Client(project=config.BQ_PROJECT)
    bq_status.ensure_table(client)  # so the JOIN below always has a table
    notes_id = f"{config.BQ_PROJECT}.{config.BQ_DATASET}.{config.BQ_TABLE}"
    status_id = f"{config.BQ_PROJECT}.{config.BQ_DATASET}.{config.BQ_STATUS_TABLE}"
    # Public-safe columns only (no transcript / audio_file). Left-join the latest
    # status event per note; notes with no event default to 'active'.
    query = f"""
        WITH latest_status AS (
          SELECT note_id, status
          FROM (
            SELECT note_id, status,
                   ROW_NUMBER() OVER (PARTITION BY note_id ORDER BY changed_at DESC) AS rn
            FROM `{status_id}`
          )
          WHERE rn = 1
        )
        SELECT n.note_id, n.created, n.category, n.title, n.tags, n.cleaned,
               n.actions, n.source,
               COALESCE(s.status, '{config.DEFAULT_STATUS}') AS status
        FROM `{notes_id}` AS n
        LEFT JOIN latest_status AS s ON n.note_id = s.note_id
        WHERE n.source != 'diagnostic' OR n.source IS NULL
        ORDER BY n.created DESC
        LIMIT {LIMIT}
    """
    notes = []
    for r in client.query(query).result():
        created = r["created"]
        # created is stored as an ISO string; normalise to a plain ISO string.
        created_iso = created.isoformat() if hasattr(created, "isoformat") else str(created)
        status = r["status"] if r["status"] in config.STATUSES else config.DEFAULT_STATUS
        notes.append({
            "note_id": r["note_id"],
            "created": created_iso,
            "category": (r["category"] or "misc"),
            "title": r["title"] or "Untitled",
            # tags/actions are stored as delimited strings in BigQuery; split back.
            "tags": [t.strip() for t in (r["tags"] or "").split(",") if t.strip()],
            "actions": [a.strip() for a in (r["actions"] or "").split("|") if a.strip()],
            "cleaned": r["cleaned"] or "",
            "status": status,
        })
    return notes


def export():
    notes = fetch_rows()
    payload = {
        "generated": datetime.datetime.now().astimezone().isoformat(),
        "count": len(notes),
        "notes": notes,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, OUT_PATH)  # atomic so the page never reads a half-written file
    return len(notes), OUT_PATH


if __name__ == "__main__":
    n, path = export()
    print(f"Wrote {n} notes -> {path}")
