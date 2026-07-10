"""Central config for note_bot. Edit values here, not scattered in the code."""
import os

# --- where notes & audio live (kept outside the code repo on purpose) ---------
NOTES_ROOT = r"C:\Users\edwar\VoiceNotes"
NOTES_DIR = os.path.join(NOTES_ROOT, "notes")
AUDIO_DIR = os.path.join(NOTES_ROOT, "audio")

# --- telegram -----------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

# --- transcription / AI -------------------------------------------------------
WHISPER_MODEL = "base.en"
CLAUDE_MODEL = "claude-haiku-4-5-20251001"

CATEGORIES = [
    "idea", "task", "journal", "work",
    "shopping", "reminder", "jokes", "misc",
]

# --- note lifecycle status (a separate dimension from category) ---------------
# Every note starts "active". You move it between these from Telegram tap
# buttons. Order here is the order buttons/filters appear in.
STATUSES = {
    "active":      {"label": "Active",      "emoji": "\U0001F7E2"},  # green circle
    "back-burner": {"label": "Back burner", "emoji": "\U0001F53D"},  # down arrow
    "done":        {"label": "Done",        "emoji": "✅"},      # check
    "abandoned":   {"label": "Gave up",     "emoji": "\U0001F6AB"},  # no-entry
}
DEFAULT_STATUS = "active"

# --- BigQuery (framework; flip NOTE_BOT_BIGQUERY=0 to disable) -----------------
BIGQUERY_ENABLED = os.environ.get("NOTE_BOT_BIGQUERY", "1") == "1"
BQ_PROJECT = "inklingmedicare"
BQ_DATASET = "notes_ed"
BQ_TABLE = "notes"
# Append-only log of status changes. Current status = latest event per note_id.
# Kept separate from the notes table so status changes never collide with the
# streaming buffer (which blocks UPDATEs for ~90 min after a note is inserted).
BQ_STATUS_TABLE = "note_status"
