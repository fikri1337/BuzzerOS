import json
import os
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_WIB = ZoneInfo("Asia/Jakarta")
_pool: ConnectionPool | None = None

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS job_history (
    id VARCHAR(12) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ NOT NULL,
    finished_date DATE NOT NULL,
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    total_count INTEGER NOT NULL DEFAULT 0,
    logs JSONB NOT NULL DEFAULT '[]'::jsonb,
    result JSONB,
    error TEXT,
    saved_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_job_history_finished_date ON job_history (finished_date);
CREATE INDEX IF NOT EXISTS idx_job_history_status ON job_history (status);
CREATE INDEX IF NOT EXISTS idx_job_history_name ON job_history (name);
CREATE INDEX IF NOT EXISTS idx_job_history_finished_at ON job_history (finished_at DESC);
"""


def get_database_url() -> str | None:
    return os.environ.get("DATABASE_URL") or os.environ.get("BUZZEROS_DATABASE_URL")


def is_database_enabled() -> bool:
    return _pool is not None


def init_database() -> bool:
    global _pool
    url = get_database_url()
    if not url:
        return False

    _pool = ConnectionPool(
        url,
        min_size=1,
        max_size=5,
        kwargs={"row_factory": dict_row},
    )
    with _pool.connection() as conn:
        conn.execute(_SCHEMA_SQL)
        conn.commit()
    return True


def close_database() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _finished_date_wib(finished_at: str) -> date:
    parsed = _parse_iso_datetime(finished_at)
    if parsed is None:
        return datetime.now(timezone.utc).astimezone(_WIB).date()
    return parsed.astimezone(_WIB).date()


def _duration_seconds(started_at: str | None, finished_at: str) -> int:
    start = _parse_iso_datetime(started_at)
    end = _parse_iso_datetime(finished_at)
    if not start or not end:
        return 0
    return max(0, int((end - start).total_seconds()))


def _extract_counts(result: dict[str, Any] | None) -> tuple[int, int, int]:
    if not result:
        return 0, 0, 0
    success = int(result.get("success") or 0)
    failed = int(result.get("failed") or 0)
    total = int(result.get("total") or (success + failed))
    return success, failed, total


def save_job_history(job: dict[str, Any]) -> None:
    if _pool is None:
        return

    if job.get("status") not in {"completed", "failed"}:
        return

    finished_at = job.get("finished_at")
    if not finished_at:
        return

    success_count, failed_count, total_count = _extract_counts(job.get("result"))
    started_at = job.get("started_at")

    with _pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO job_history (
                id, name, status, created_at, started_at, finished_at, finished_date,
                duration_seconds, success_count, failed_count, total_count,
                logs, result, error
            ) VALUES (
                %(id)s, %(name)s, %(status)s, %(created_at)s, %(started_at)s, %(finished_at)s,
                %(finished_date)s, %(duration_seconds)s, %(success_count)s, %(failed_count)s,
                %(total_count)s, %(logs)s::jsonb, %(result)s::jsonb, %(error)s
            )
            ON CONFLICT (id) DO UPDATE SET
                status = EXCLUDED.status,
                started_at = EXCLUDED.started_at,
                finished_at = EXCLUDED.finished_at,
                finished_date = EXCLUDED.finished_date,
                duration_seconds = EXCLUDED.duration_seconds,
                success_count = EXCLUDED.success_count,
                failed_count = EXCLUDED.failed_count,
                total_count = EXCLUDED.total_count,
                logs = EXCLUDED.logs,
                result = EXCLUDED.result,
                error = EXCLUDED.error,
                saved_at = NOW()
            """,
            {
                "id": job["id"],
                "name": job["name"],
                "status": job["status"],
                "created_at": _parse_iso_datetime(job.get("created_at")),
                "started_at": _parse_iso_datetime(started_at),
                "finished_at": _parse_iso_datetime(finished_at),
                "finished_date": _finished_date_wib(finished_at),
                "duration_seconds": _duration_seconds(started_at, finished_at),
                "success_count": success_count,
                "failed_count": failed_count,
                "total_count": total_count,
                "logs": json.dumps(job.get("logs") or []),
                "result": json.dumps(job.get("result")) if job.get("result") is not None else None,
                "error": job.get("error"),
            },
        )
        conn.commit()


def _serialize_job_row(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(row)
    for key in ("created_at", "started_at", "finished_at", "saved_at"):
        value = payload.get(key)
        if isinstance(value, datetime):
            payload[key] = value.astimezone(timezone.utc).isoformat()
    if isinstance(payload.get("finished_date"), date):
        payload["finished_date"] = payload["finished_date"].isoformat()
    return payload


def get_job_history(job_id: str) -> dict[str, Any] | None:
    if _pool is None:
        return None

    with _pool.connection() as conn:
        row = conn.execute(
            "SELECT * FROM job_history WHERE id = %s",
            (job_id,),
        ).fetchone()
    if not row:
        return None
    return _serialize_job_row(row)


def list_job_history(
    *,
    date_value: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    name: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    if _pool is None:
        return [], 0

    conditions: list[str] = []
    params: list[Any] = []

    if date_value is not None:
        conditions.append("finished_date = %s")
        params.append(date_value)
    else:
        if date_from is not None:
            conditions.append("finished_date >= %s")
            params.append(date_from)
        if date_to is not None:
            conditions.append("finished_date <= %s")
            params.append(date_to)

    if name:
        conditions.append("name = %s")
        params.append(name)

    if status:
        conditions.append("status = %s")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with _pool.connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS count FROM job_history {where_sql}",
            params,
        ).fetchone()["count"]

        rows = conn.execute(
            f"""
            SELECT *
            FROM job_history
            {where_sql}
            ORDER BY finished_at DESC
            LIMIT %s OFFSET %s
            """,
            [*params, limit, offset],
        ).fetchall()

    return [_serialize_job_row(row) for row in rows], int(total)


def delete_job_history(job_id: str) -> bool:
    if _pool is None:
        return False

    with _pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM job_history WHERE id = %s RETURNING id",
            (job_id,),
        ).fetchone()
        conn.commit()
    return row is not None


def clear_all_job_history() -> int:
    if _pool is None:
        return 0

    with _pool.connection() as conn:
        row = conn.execute("DELETE FROM job_history RETURNING id").fetchall()
        conn.commit()
    return len(row)


def get_job_history_summary(
    *,
    date_value: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    if _pool is None:
        return {
            "database_enabled": False,
            "jobs_count": 0,
            "completed_jobs": 0,
            "failed_jobs": 0,
            "successful_operations": 0,
            "failed_operations": 0,
            "total_operations": 0,
            "by_job_type": [],
        }

    conditions: list[str] = []
    params: list[Any] = []

    if date_value is not None:
        conditions.append("finished_date = %s")
        params.append(date_value)
    else:
        if date_from is not None:
            conditions.append("finished_date >= %s")
            params.append(date_from)
        if date_to is not None:
            conditions.append("finished_date <= %s")
            params.append(date_to)

    if name:
        conditions.append("name = %s")
        params.append(name)

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with _pool.connection() as conn:
        totals = conn.execute(
            f"""
            SELECT
                COUNT(*) AS jobs_count,
                COUNT(*) FILTER (WHERE status = 'completed') AS completed_jobs,
                COUNT(*) FILTER (WHERE status = 'failed') AS failed_jobs,
                COALESCE(SUM(success_count), 0) AS successful_operations,
                COALESCE(SUM(failed_count), 0) AS failed_operations,
                COALESCE(SUM(total_count), 0) AS total_operations
            FROM job_history
            {where_sql}
            """,
            params,
        ).fetchone()

        by_type = conn.execute(
            f"""
            SELECT
                name,
                COUNT(*) AS jobs,
                COALESCE(SUM(success_count), 0) AS success,
                COALESCE(SUM(failed_count), 0) AS failed,
                COALESCE(SUM(total_count), 0) AS total
            FROM job_history
            {where_sql}
            GROUP BY name
            ORDER BY jobs DESC, name ASC
            """,
            params,
        ).fetchall()

    return {
        "database_enabled": True,
        "timezone": "Asia/Jakarta",
        "date": date_value.isoformat() if date_value else None,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "jobs_count": int(totals["jobs_count"]),
        "completed_jobs": int(totals["completed_jobs"]),
        "failed_jobs": int(totals["failed_jobs"]),
        "successful_operations": int(totals["successful_operations"]),
        "failed_operations": int(totals["failed_operations"]),
        "total_operations": int(totals["total_operations"]),
        "by_job_type": [
            {
                "name": row["name"],
                "jobs": int(row["jobs"]),
                "success": int(row["success"]),
                "failed": int(row["failed"]),
                "total": int(row["total"]),
            }
            for row in by_type
        ],
    }
