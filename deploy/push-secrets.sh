#!/usr/bin/env bash
# Push note_bot secrets from your local .env into GCP Secret Manager.
# Run from the repo root: bash deploy/push-secrets.sh
# Reads .env locally; only prints status lines, never the values.
set -euo pipefail

ENV_FILE="${1:-.env}"
[ -f "$ENV_FILE" ] || { echo "No $ENV_FILE found (run from the repo root)."; exit 1; }

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

put() {
  local name="$1" value="${2:-}"
  if [ -z "$value" ]; then echo "skip $name (empty in .env)"; return; fi
  if ! gcloud secrets describe "$name" >/dev/null 2>&1; then
    gcloud secrets create "$name" --replication-policy=automatic >/dev/null
    echo "created $name"
  fi
  printf '%s' "$value" | gcloud secrets versions add "$name" --data-file=- >/dev/null
  echo "updated $name"
}

put note_bot-telegram-bot-token "${TELEGRAM_BOT_TOKEN:-}"
# Optional: only if you want a note_bot-specific Anthropic key (otherwise the VM
# reuses news_bot-anthropic-api-key automatically).
[ -n "${ANTHROPIC_API_KEY:-}" ] && put note_bot-anthropic-api-key "${ANTHROPIC_API_KEY}"
echo "Done. Secrets are in Secret Manager for project: $(gcloud config get-value project 2>/dev/null)"
