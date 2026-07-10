"""
note_bot: Telegram voice note -> transcribe -> AI file -> Markdown + BigQuery.

Flow:
  1. You hold the mic in Telegram and send a voice note to your bot.
  2. This program downloads it, transcribes locally with Whisper, then asks
     Claude to clean it up and decide which bucket it belongs in (you can also
     say the bucket out loud, e.g. "put this under jokes").
  3. It saves a Markdown file under VoiceNotes/notes/<category>/ AND mirrors the
     note into BigQuery (notes_ed.notes). It replies to you in Telegram.

Run:  python braindump.py        Stop: Ctrl+C
"""

import os
import re
import json
import uuid
import datetime
import requests
from faster_whisper import WhisperModel
import anthropic

import config
import bq_sink
import bq_status
import export_notes

if not config.TELEGRAM_BOT_TOKEN:
    raise SystemExit("Set TELEGRAM_BOT_TOKEN first (see setup instructions).")

TOKEN = config.TELEGRAM_BOT_TOKEN
API = f"https://api.telegram.org/bot{TOKEN}"
FILE_API = f"https://api.telegram.org/file/bot{TOKEN}"

os.makedirs(config.NOTES_DIR, exist_ok=True)
os.makedirs(config.AUDIO_DIR, exist_ok=True)

print("Loading Whisper model...")
whisper = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
claude = anthropic.Anthropic()
print(f"Ready. BigQuery sink: {'ON' if config.BIGQUERY_ENABLED else 'OFF'} "
      f"({config.BQ_PROJECT}.{config.BQ_DATASET}.{config.BQ_TABLE})")
if config.BIGQUERY_ENABLED:
    err = bq_status.ensure_table()
    print(f"  status log: {'ready' if not err else err}")
print("Open Telegram and send your bot a voice note. (Ctrl+C to stop)\n")


def slugify(text):
    text = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return text or "note"


def transcribe(path):
    # vad_filter drops silence so silent/accidental notes don't get
    # hallucinated into stray words like "You" or "Thank you.".
    segments, _ = whisper.transcribe(path, vad_filter=True)
    return " ".join(s.text for s in segments).strip()


def file_with_ai(transcript):
    prompt = f"""You are my personal note filing assistant. I just spoke a quick
thought out loud and it was transcribed (transcription may be messy). Clean it
into a coherent note and file it.

Transcript:
\"\"\"{transcript}\"\"\"

Respond with ONLY a JSON object, no other text, with these keys:
- "title": short 3-7 word title
- "category": where to file this. Known buckets: {config.CATEGORIES}. If I
  explicitly say where it goes (e.g. "put this under jokes", "this is a work
  note", "save this to shopping", "file under random ideas"), USE THAT bucket
  exactly - match it to a known bucket if it clearly corresponds, otherwise use
  the new bucket name I said as a short lowercase label (kebab-case if multiple
  words). If I don't say where, pick the best-fitting known bucket.
- "cleaned": the thought rewritten clearly in first person, fixing transcription
  errors, but keep my meaning and voice. Strip out any filing instruction like
  "put this under jokes" - that's a command to you, not part of the note. Do not
  add content I didn't say.
- "tags": array of 1-4 short lowercase tags
- "actions": array of any concrete to-do items implied (empty array if none)
"""
    resp = claude.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = resp.content[0].text.strip()
    # Claude sometimes wraps the JSON in ```fences``` and/or adds commentary
    # before or after it. Pull out the JSON object explicitly instead of
    # assuming the whole reply is clean JSON.
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON object found in AI response: {raw!r}")
    return json.loads(match.group(0))


def build_record(data, transcript, audio_file):
    now = datetime.datetime.now()
    return {
        "note_id": uuid.uuid4().hex,
        "created": now,
        "created_iso": now.astimezone().isoformat(),
        "title": data.get("title", "Untitled"),
        "category": slugify(data.get("category") or "misc"),
        "cleaned": data.get("cleaned", transcript),
        "tags": data.get("tags", []),
        "actions": data.get("actions", []),
        "transcript": transcript,
        "audio_file": audio_file,
        "source": "telegram",
    }


def save_markdown(rec):
    folder = os.path.join(config.NOTES_DIR, rec["category"])
    os.makedirs(folder, exist_ok=True)
    fname = f"{rec['created']:%Y-%m-%d}-{slugify(rec['title'])}.md"
    path = os.path.join(folder, fname)
    lines = [
        "---",
        f"title: {rec['title']}",
        f"category: {rec['category']}",
        f"tags: [{', '.join(rec['tags'])}]",
        f"created: {rec['created']:%Y-%m-%d %H:%M}",
        f"note_id: {rec['note_id']}",
        "---",
        "",
        rec["cleaned"],
        "",
    ]
    if rec["actions"]:
        lines.append("## Action items")
        lines += [f"- [ ] {a}" for a in rec["actions"]]
        lines.append("")
    lines += ["## Raw transcript", "", f"> {rec['transcript']}", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


# Everything after this sentinel in a note message is the status footer; it's
# rebuilt on every status change so the body above it is never disturbed.
STATUS_SEP = "\n\n———\n"


def send(chat_id, text, buttons=None):
    data = {"chat_id": chat_id, "text": text}
    if buttons is not None:
        data["reply_markup"] = json.dumps({"inline_keyboard": buttons})
    return requests.post(f"{API}/sendMessage", data=data).json()


def edit_message(chat_id, message_id, text, buttons=None):
    data = {"chat_id": chat_id, "message_id": message_id, "text": text}
    if buttons is not None:
        data["reply_markup"] = json.dumps({"inline_keyboard": buttons})
    requests.post(f"{API}/editMessageText", data=data)


def answer_callback(cb_id, text=None):
    data = {"callback_query_id": cb_id}
    if text:
        data["text"] = text
    requests.post(f"{API}/answerCallbackQuery", data=data)


def status_buttons(note_id, status):
    """Tap buttons for moving a note. Active notes show the three move actions;
    a note already moved shows a single 'set active' restore button so you're
    never stuck."""
    if status == "active":
        return [[
            {"text": "✅ Done", "callback_data": f"st:{note_id}:done"},
            {"text": "\U0001F53D Back burner", "callback_data": f"st:{note_id}:back-burner"},
            {"text": "\U0001F6AB Gave up", "callback_data": f"st:{note_id}:abandoned"},
        ]]
    return [[{"text": "↩︎ Set active", "callback_data": f"st:{note_id}:active"}]]


def status_footer(status):
    meta = config.STATUSES.get(status, config.STATUSES[config.DEFAULT_STATUS])
    return f"{meta['emoji']} {meta['label']}"


def note_message(body, note_id, status):
    """Body + status footer + the right buttons for that status."""
    return body + STATUS_SEP + status_footer(status), status_buttons(note_id, status)


def handle_voice(msg, voice):
    chat_id = msg["chat"]["id"]
    send(chat_id, "Got it, processing...")

    fr = requests.get(f"{API}/getFile", params={"file_id": voice["file_id"]}).json()
    remote = fr["result"]["file_path"]
    audio = requests.get(f"{FILE_API}/{remote}").content
    local = os.path.join(config.AUDIO_DIR, f"{voice['file_id']}.ogg")
    with open(local, "wb") as f:
        f.write(audio)

    transcript = transcribe(local)
    if not transcript:
        send(chat_id, "Couldn't hear anything in that one.")
        return
    print(f"  transcript: {transcript}")

    try:
        data = file_with_ai(transcript)
    except Exception as e:
        print(f"  AI error: {e}")
        send(chat_id, f"Transcribed but AI filing failed:\n\n{transcript}")
        return

    rec = build_record(data, transcript, local)
    path = save_markdown(rec)
    print(f"  filed -> {path}")

    bq_err = bq_sink.insert_note(rec)
    if bq_err:
        print(f"  [BigQuery] {bq_err}")

    # Refresh the website's public notes feed so the live page updates. Pulls
    # from BigQuery, so it also picks up the note we just inserted.
    if not bq_err:
        refresh_feed()

    reply = (
        f"\U0001F4DD {rec['title']}\n"
        f"\U0001F4C1 filed under: {rec['category']}\n\n"
        f"{rec['cleaned']}"
    )
    if rec["actions"]:
        reply += "\n\n✅ To-dos:\n" + "\n".join(f"- {a}" for a in rec["actions"])

    # Tell the truth about where it actually landed instead of always
    # showing success. Markdown always saved by this point.
    if not config.BIGQUERY_ENABLED:
        reply += "\n\n\U0001F4BE Saved locally (BigQuery mirror is off)."
    elif bq_err:
        reply += ("\n\n⚠️ Saved locally as Markdown, but the BigQuery "
                  f"mirror FAILED:\n{bq_err}")
    else:
        reply += "\n\n☁️ Saved locally and mirrored to BigQuery."

    # Attach the move buttons so you can file it away without making a new note.
    text, buttons = note_message(reply, rec["note_id"], config.DEFAULT_STATUS)
    send(chat_id, text, buttons)


def refresh_feed():
    """Re-export notes.json so the website reflects the change. Non-fatal."""
    if not config.BIGQUERY_ENABLED:
        return
    try:
        n, _ = export_notes.export()
        print(f"  [feed] refreshed notes.json ({n} notes)")
    except Exception as e:
        print(f"  [feed] refresh failed: {e}")


def handle_callback(cb):
    """A tap on a move button: st:<note_id>:<status>."""
    cb_id = cb["id"]
    data = cb.get("data", "")
    message = cb.get("message", {})
    chat_id = message.get("chat", {}).get("id")
    message_id = message.get("message_id")

    if not data.startswith("st:") or data.count(":") < 2:
        answer_callback(cb_id)
        return
    _, note_id, status = data.split(":", 2)

    err = bq_status.set_status(note_id, status)
    if err:
        answer_callback(cb_id, "Couldn't save — try again")
        print(f"  [status] {err}")
        return

    meta = config.STATUSES.get(status, config.STATUSES[config.DEFAULT_STATUS])
    answer_callback(cb_id, f"Moved to {meta['label']}")
    print(f"  [status] {note_id[:8]} -> {status}")

    # Keep the body (everything before the status footer), swap the footer +
    # buttons to reflect the new status.
    body = (message.get("text", "")).split(STATUS_SEP)[0]
    text, buttons = note_message(body, note_id, status)
    edit_message(chat_id, message_id, text, buttons)
    refresh_feed()


def list_active_notes(chat_id, limit=10):
    """Send the most recent active notes, each with move buttons."""
    try:
        rows = export_notes.fetch_rows()
    except Exception as e:
        send(chat_id, f"Couldn't load your notes: {e}")
        return
    active = [n for n in rows if n.get("status", "active") == "active"][:limit]
    if not active:
        send(chat_id, "No active notes right now. Send a voice note to add one.")
        return
    send(chat_id, f"Your {len(active)} most recent active notes — tap to move one:")
    for n in active:
        body = f"\U0001F4DD {n['title']}\n\U0001F4C1 {n['category']}\n\n{n['cleaned']}"
        if n["actions"]:
            body += "\n\n✅ To-dos:\n" + "\n".join(f"- {a}" for a in n["actions"])
        text, buttons = note_message(body, n["note_id"], "active")
        send(chat_id, text, buttons)


def handle_text(chat_id, text):
    cmd = text.strip().lower().lstrip("/")
    if cmd in ("notes", "list", "active"):
        list_active_notes(chat_id)
    else:
        send(chat_id,
             "Send me a voice note and I'll transcribe & file it.\n"
             "Send /notes to review active notes and move them "
             "(Done / Back burner / Gave up).")


def main():
    offset = None
    while True:
        try:
            r = requests.get(
                f"{API}/getUpdates",
                params={"timeout": 30, "offset": offset, "allowed_updates": '["message","callback_query"]'},
                timeout=40,
            )
            for update in r.json().get("result", []):
                offset = update["update_id"] + 1
                if "callback_query" in update:
                    handle_callback(update["callback_query"])
                    continue
                msg = update.get("message", {})
                voice = msg.get("voice") or msg.get("audio")
                if voice:
                    handle_voice(msg, voice)
                elif msg.get("text"):
                    handle_text(msg["chat"]["id"], msg["text"])
        except requests.exceptions.RequestException:
            continue
        except KeyboardInterrupt:
            print("\nStopped.")
            break


if __name__ == "__main__":
    main()
