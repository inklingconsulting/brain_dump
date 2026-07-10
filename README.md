# note_bot

Telegram voice note → local Whisper transcription → Claude cleanup & filing → Markdown file + BigQuery.

You hold the mic in Telegram, send your bot a voice note, and this program:

1. Downloads the audio.
2. Transcribes it locally with Whisper (`faster_whisper`, runs on your CPU — **no separate server**).
3. Asks Claude to clean up the text and decide which bucket it belongs in (you can also say the bucket out loud, e.g. *"put this under jokes"*).
4. Saves a Markdown file under `VoiceNotes/notes/<category>/` and mirrors the note into BigQuery.
5. Replies to you in Telegram with the title, category, and cleaned note.

> **There is no "Whisper server" to turn on.** Whisper runs *inside* `braindump.py`. If notes aren't being processed, it almost always means `braindump.py` isn't running. Start it (below) and leave the window open.

## How to start it

```powershell
cd C:\_repo\note_bot
python braindump.py
```

You should see:

```
Loading Whisper model...
Ready. BigQuery sink: ON (inklingmedicare.notes_ed.notes)
Open Telegram and send your bot a voice note. (Ctrl+C to stop)
```

The first line can take 10–30 seconds while the Whisper model loads. **Leave this window open** — the bot only works while this process is running. Then open Telegram and send your bot a voice note.

**To stop:** press `Ctrl+C` in the window.

## Requirements (already set up on this machine)

- **Python 3.11**
- **Python packages:** `faster_whisper`, `anthropic`, `requests`, `google-cloud-bigquery`
  ```powershell
  pip install faster-whisper anthropic requests google-cloud-bigquery
  ```
- **Environment variables:**
  | Variable | Purpose | Required? |
  |----------|---------|-----------|
  | `TELEGRAM_BOT_TOKEN` | Your Telegram bot token from @BotFather | **Yes** — bot won't start without it |
  | `ANTHROPIC_API_KEY` | For Claude cleanup/filing | **Yes** |
  | `NOTE_BOT_BIGQUERY` | Set to `0` to disable the BigQuery mirror | No (defaults on) |
  | `GOOGLE_APPLICATION_CREDENTIALS` | GCP service-account key for BigQuery | Only if BigQuery is on |

  BigQuery is **non-fatal**: if it's misconfigured or unreachable, the bot still transcribes and saves Markdown — it just logs a BigQuery warning to the console.

## Where things go

| What | Location |
|------|----------|
| Notes (Markdown) | `C:\Users\edwar\VoiceNotes\notes\<category>\` |
| Downloaded audio | `C:\Users\edwar\VoiceNotes\audio\` |
| BigQuery table | `inklingmedicare.notes_ed.notes` |

Categories: `idea`, `task`, `journal`, `work`, `shopping`, `reminder`, `jokes`, `misc` (Claude can also create a new bucket if you name one out loud).

## Configuration

All tunables live in `config.py` — notes location, Whisper model (`base.en`), Claude model, category list, and BigQuery project/dataset/table. Edit values there rather than in the code.

## Files

- `braindump.py` — main program: Telegram polling loop, transcription, AI filing, Markdown output.
- `config.py` — all settings.
- `bq_sink.py` — BigQuery mirror (non-fatal).

## Troubleshooting

- **"I sent notes and nothing happened."** `braindump.py` wasn't running. Start it and keep the window open.
- **`Set TELEGRAM_BOT_TOKEN first` on startup.** The env var isn't set in this shell. Set it and restart.
- **`[BigQuery] ... unavailable` in the console.** Notes are still saved as Markdown. Fix your GCP credentials, or set `NOTE_BOT_BIGQUERY=0` to silence it.
- **First voice note is slow.** The Whisper model loads on startup and warms up on the first transcription; later ones are faster.

## Privacy — what is *not* in this repo

Your actual content never leaves your machine via git:

- **Your notes and audio** live under `C:\Users\edwar\VoiceNotes\` (outside the repo).
- **`web/notes.json`** (the generated notes feed, which contains real note text) is git-ignored and regenerated locally by `export_notes.py`.
- **Secrets** (`TELEGRAM_BOT_TOKEN`, `ANTHROPIC_API_KEY`, GCP credentials) come from environment variables and are never stored in the repo.

## License

[MIT](LICENSE)
