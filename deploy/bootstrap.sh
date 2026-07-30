#!/usr/bin/env bash
# VM startup / redeploy script for note_bot (Brain Dump).
# Idempotent: safe to re-run to pick up new code or secrets.
set -euo pipefail

REPO_URL="https://github.com/inklingconsulting/brain_dump.git"
APP_DIR="/opt/bots/note_bot"

echo "[note_bot] ensuring 2G swap (bursty Whisper transcription needs headroom on 1G RAM)"
if ! swapon --show 2>/dev/null | grep -q '/swapfile'; then
  fallocate -l 2G /swapfile 2>/dev/null || dd if=/dev/zero of=/swapfile bs=1M count=2048
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "[note_bot] installing base packages (ffmpeg for audio decoding)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-pip git ffmpeg

echo "[note_bot] ensuring botrunner user + /opt/bots"
id botrunner &>/dev/null || useradd -m -s /bin/bash botrunner
install -d -o botrunner -g botrunner /opt/bots

echo "[note_bot] clone/update + install deps (as botrunner)"
sudo -u botrunner bash <<EOF
set -euo pipefail
cd /opt/bots
if [ -d note_bot/.git ]; then
  git -C note_bot pull --ff-only
else
  git clone "$REPO_URL" note_bot
fi
cd note_bot
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt
EOF

echo "[note_bot] writing .env from Secret Manager"
fetch() { gcloud secrets versions access latest --secret="$1" 2>/dev/null || true; }
# Anthropic key: use a note_bot-specific secret if present, else reuse news_bot's
# (same Anthropic account) so we don't duplicate the value.
ANTHRO="$(fetch note_bot-anthropic-api-key)"
[ -n "$ANTHRO" ] || ANTHRO="$(fetch news_bot-anthropic-api-key)"
umask 077
{
  echo "TELEGRAM_BOT_TOKEN=$(fetch note_bot-telegram-bot-token)"
  echo "ANTHROPIC_API_KEY=$ANTHRO"
  echo "NOTES_ROOT=/home/botrunner/VoiceNotes"
  echo "WHISPER_MODEL=base.en"
  echo "NOTE_BOT_BIGQUERY=1"
} > "$APP_DIR/.env"
chown botrunner:botrunner "$APP_DIR/.env"
chmod 600 "$APP_DIR/.env"

echo "[note_bot] installing + starting systemd service"
cp "$APP_DIR/deploy/systemd/note_bot.service" /etc/systemd/system/note_bot.service
systemctl daemon-reload
systemctl enable --now note_bot
echo "[note_bot] done"
