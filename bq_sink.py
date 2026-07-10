"""
BigQuery sink. Mirrors each filed note into BigQuery so that later you can
query/analyze everything in GCP. Designed to be NON-FATAL: if BigQuery is
unreachable or misconfigured, the bot keeps working and just logs the issue.

Table: <project>.<dataset>.<table> (see config.py)
"""
import config

_client = None


def _client_or_none():
    global _client
    if _client is None:
        from google.cloud import bigquery  # imported lazily so the bot starts
        _client = bigquery.Client(project=config.BQ_PROJECT)
    return _client


def insert_note(record):
    """record is the same dict we write to Markdown. Returns None on success,
    or an error string (logged by caller). Never raises."""
    if not config.BIGQUERY_ENABLED:
        return None
    try:
        client = _client_or_none()
        table_id = f"{config.BQ_PROJECT}.{config.BQ_DATASET}.{config.BQ_TABLE}"
        row = {
            "note_id": record["note_id"],
            "created": record["created_iso"],
            "category": record["category"],
            "title": record["title"],
            "tags": ", ".join(record.get("tags", [])),
            "cleaned": record.get("cleaned", ""),
            "transcript": record.get("transcript", ""),
            "actions": " | ".join(record.get("actions", [])),
            "audio_file": record.get("audio_file", ""),
            "source": record.get("source", "telegram"),
        }
        errors = client.insert_rows_json(table_id, [row])
        if errors:
            return f"BigQuery insert errors: {errors}"
        return None
    except Exception as e:
        return f"BigQuery sink unavailable: {e}"
