"""
bq_status: the note lifecycle dimension.

Status changes are stored as an APPEND-ONLY event log in a separate BigQuery
table (config.BQ_STATUS_TABLE). The current status of a note is simply its most
recent event. We do it this way on purpose:

  * You can move a note the instant you create it. BigQuery blocks UPDATE/DELETE
    on rows still in the streaming buffer (~90 min), so a "status column we
    UPDATE" would fail exactly when you'd most want to reorganize. A fresh
    INSERT into a second table has no such problem and is queryable immediately.
  * You get full history/audit for free.

Like bq_sink, everything here is NON-FATAL: on any problem we return an error
string for the caller to surface, and never raise.
"""
import datetime

import config

_client = None
_ensured = False


def _client_or_none():
    global _client
    if _client is None:
        from google.cloud import bigquery  # lazy import so the bot still starts
        _client = bigquery.Client(project=config.BQ_PROJECT)
    return _client


def _table_id():
    return f"{config.BQ_PROJECT}.{config.BQ_DATASET}.{config.BQ_STATUS_TABLE}"


def ensure_table(client=None):
    """Create the status event table if it doesn't exist yet. Idempotent."""
    global _ensured
    if _ensured:
        return None
    try:
        from google.cloud import bigquery
        from google.cloud.exceptions import NotFound
        client = client or _client_or_none()
        table_id = _table_id()
        try:
            client.get_table(table_id)
        except NotFound:
            schema = [
                bigquery.SchemaField("note_id", "STRING"),
                bigquery.SchemaField("status", "STRING"),
                bigquery.SchemaField("changed_at", "TIMESTAMP"),
                bigquery.SchemaField("source", "STRING"),
            ]
            client.create_table(bigquery.Table(table_id, schema=schema))
            print(f"  [status] created table {table_id}")
        _ensured = True
        return None
    except Exception as e:
        return f"status table unavailable: {e}"


def set_status(note_id, status, source="telegram"):
    """Record that `note_id` moved to `status`. Returns None on success or an
    error string. Never raises."""
    if not config.BIGQUERY_ENABLED:
        return None
    if status not in config.STATUSES:
        return f"unknown status: {status}"
    try:
        client = _client_or_none()
        err = ensure_table(client)
        if err:
            return err
        row = {
            "note_id": note_id,
            "status": status,
            "changed_at": datetime.datetime.now().astimezone().isoformat(),
            "source": source,
        }
        errors = client.insert_rows_json(_table_id(), [row])
        if errors:
            return f"status insert errors: {errors}"
        return None
    except Exception as e:
        return f"status sink unavailable: {e}"
