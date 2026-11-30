"""SQLite persistence (ADR-002): schema migrations via PRAGMA user_version."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from jobbot.core.models import Job, as_utc
from jobbot.core.state import InvalidTransition, Status, check_transition

MIGRATIONS: list[str] = [
    """
    CREATE TABLE jobs (
        id            INTEGER PRIMARY KEY,
        source        TEXT NOT NULL,
        ats           TEXT NOT NULL,
        ats_job_id    TEXT NOT NULL,
        company       TEXT NOT NULL,
        title         TEXT NOT NULL,
        location      TEXT NOT NULL DEFAULT '',
        url           TEXT NOT NULL,
        remote        INTEGER NOT NULL DEFAULT 0,
        posted_at     TEXT,
        description   TEXT NOT NULL DEFAULT '',
        dedupe_key    TEXT NOT NULL,
        status        TEXT NOT NULL,
        status_reason TEXT NOT NULL DEFAULT '',
        first_seen_at TEXT NOT NULL,
        last_seen_at  TEXT NOT NULL,
        updated_at    TEXT NOT NULL,
        UNIQUE (ats, ats_job_id)
    );
    CREATE INDEX idx_jobs_dedupe ON jobs (dedupe_key);
    CREATE INDEX idx_jobs_status ON jobs (status);
    """,
    # ADR-009: role families
    "ALTER TABLE jobs ADD COLUMN role_family TEXT NOT NULL DEFAULT '';",
    # ADR-019: grill-me decisions queued by the daily run, and each source's run history
    """
    CREATE TABLE decisions (
        id          INTEGER PRIMARY KEY,
        key         TEXT NOT NULL UNIQUE,
        kind        TEXT NOT NULL,
        question    TEXT NOT NULL,
        options     TEXT NOT NULL,
        recommended TEXT NOT NULL DEFAULT '',
        reason      TEXT NOT NULL DEFAULT '',
        status      TEXT NOT NULL DEFAULT 'pending',
        answer      TEXT NOT NULL DEFAULT '',
        created_at  TEXT NOT NULL,
        answered_at TEXT
    );
    CREATE TABLE source_runs (
        id     INTEGER PRIMARY KEY,
        source TEXT NOT NULL,
        ran_at TEXT NOT NULL,
        error  TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_source_runs ON source_runs (source, ran_at);
    """,
    # ADR-020: how sure the posting date is, and LinkedIn's suggestions (they can be months old)
    """
    ALTER TABLE jobs ADD COLUMN posted_approx INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE jobs ADD COLUMN recommended INTEGER NOT NULL DEFAULT 0;
    """,
    # ADR-023: discarded jobs the candidate already reviewed and took off the list
    "ALTER TABLE jobs ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0;",
    # ADR-026: when each source last listed every open posting (a run that started then)
    """
    CREATE TABLE source_listings (
        source    TEXT PRIMARY KEY,
        listed_at TEXT NOT NULL
    );
    """,
    # ADR-032: when each platform was last queried, counting the runs a bot check stopped
    """
    CREATE TABLE platform_queries (
        platform   TEXT PRIMARY KEY,
        queried_at TEXT NOT NULL
    );
    """,
]


@dataclass(frozen=True)
class JobRow:
    id: int
    source: str
    company: str
    title: str
    location: str
    url: str
    status: Status
    status_reason: str
    role_family: str
    first_seen_at: str
    updated_at: str = ""
    remote: bool = False  # 100 % remote; hybrid jobs are False
    posted_at: str | None = None
    posted_approx: bool = False
    recommended: bool = False
    hidden: bool = False  # taken off the Descartadas list by the candidate

    def posted(self) -> datetime | None:
        return as_utc(datetime.fromisoformat(self.posted_at)) if self.posted_at else None


_ROW_COLUMNS = (
    "id, source, company, title, location, url, status, status_reason, role_family, "
    "first_seen_at, updated_at, remote, posted_at, posted_approx, recommended, hidden"
)
# Reasons set by the candidate (`jobbot applied`, panel): `rescreen` never overrides them.
APPLIED_MANUALLY = "applied_manually"
NOT_INTERESTED = "not_interested"
REOPENED_MANUALLY = "reopened_manually"
# Set by the bot from a site's confirmation email (ADR-018); the candidate can undo it.
APPLIED_BY_EMAIL = "applied_by_email"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _job_row(row: sqlite3.Row) -> JobRow:
    flags = {name: bool(row[name]) for name in ("remote", "posted_approx", "recommended", "hidden")}
    return JobRow(**{**dict(row), "status": Status(row["status"]), **flags})


utc_now = _now


def lock_path(conn: sqlite3.Connection) -> Path | None:
    """The file that lets one search at a time use this database (`core.runlock`), next to it;
    None for an in-memory database."""
    file = conn.execute("PRAGMA database_list").fetchone()["file"]
    return Path(file).with_name(f"{Path(file).name}.search-lock") if file else None


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for index, script in enumerate(MIGRATIONS[version:], start=version + 1):
        with conn:
            conn.executescript(script)
            conn.execute(f"PRAGMA user_version = {index}")


def touch_seen(conn: sqlite3.Connection, ats: str, ats_job_id: str) -> bool:
    """Refresh last_seen_at of a known job. Returns False if the job is new.

    The status of a known job is never touched: a job already queued or applied
    must not be reset by a later discovery run.
    """
    with conn:
        updated = conn.execute(
            "UPDATE jobs SET last_seen_at = ? WHERE ats = ? AND ats_job_id = ?",
            (_now(), ats, ats_job_id),
        ).rowcount
    return bool(updated)


def record_listing(conn: sqlite3.Connection, source: str, started_at: str) -> None:
    """`source` listed every open posting in a run that started at `started_at` (ADR-026)."""
    with conn:
        conn.execute(
            "INSERT INTO source_listings (source, listed_at) VALUES (?, ?) "
            "ON CONFLICT (source) DO UPDATE SET listed_at = excluded.listed_at",
            (source, started_at),
        )


def adopt_listed(conn: sqlite3.Connection, source: str, started_at: str) -> None:
    """Jobs `source` saw in the run that started at `started_at` become its own: a complete
    listing then also takes down the ones another source stored first (ADR-037). Only one search
    runs at a time (ADR-035), so every job seen since then was seen by `source`."""
    with conn:
        conn.execute(
            "UPDATE jobs SET source = ? WHERE last_seen_at >= ? AND source != ?",
            (source, started_at, source),
        )


def record_query(conn: sqlite3.Connection, platform: str, started_at: str) -> None:
    """A run that started at `started_at` queried `platform`: it answered, or it asked for a
    bot check, which counts too (ADR-032)."""
    with conn:
        conn.execute(
            "INSERT INTO platform_queries (platform, queried_at) VALUES (?, ?) "
            "ON CONFLICT (platform) DO UPDATE SET queried_at = excluded.queried_at",
            (platform, started_at),
        )


def last_query(conn: sqlite3.Connection, platform: str) -> datetime | None:
    row = conn.execute("SELECT queried_at FROM platform_queries WHERE platform = ?", (platform,))
    value = row.fetchone()
    return datetime.fromisoformat(value["queried_at"]) if value else None


def taken_down(conn: sqlite3.Connection) -> set[int]:
    """Jobs missing from the latest complete listing of their source: the site took them
    down, most likely because the opening closed (ADR-026)."""
    rows = conn.execute(
        "SELECT jobs.id FROM jobs JOIN source_listings USING (source) "
        "WHERE jobs.last_seen_at < source_listings.listed_at"
    )
    return {row["id"] for row in rows}


def note_posting(conn: sqlite3.Connection, job: Job) -> None:
    """A known job seen again: keep the first date a source gave for it (jobs stored before the
    source had dates get one), and drop the "recommended" mark once a saved alert lists it."""
    with conn:
        if job.posted_at:
            conn.execute(
                "UPDATE jobs SET posted_at = ?, posted_approx = ? "
                "WHERE ats = ? AND ats_job_id = ? AND posted_at IS NULL",
                (job.posted_at.isoformat(), int(job.posted_approx), job.ats, job.ats_job_id),
            )
        if not job.recommended:
            conn.execute(
                "UPDATE jobs SET recommended = 0 "
                "WHERE ats = ? AND ats_job_id = ? AND recommended = 1",
                (job.ats, job.ats_job_id),
            )


def open_without_details(conn: sqlite3.Connection, ats: str, ats_job_id: str) -> int | None:
    """Id of a known open job whose details were never fetched (reopened offline by rescreen).

    Jobs the candidate reopened by hand are left out: their decision stands.
    """
    row = conn.execute(
        "SELECT id FROM jobs WHERE ats = ? AND ats_job_id = ? AND status = ? "
        "AND COALESCE(description, '') = '' AND COALESCE(status_reason, '') != ?",
        (ats, ats_job_id, Status.DISCOVERED.value, REOPENED_MANUALLY),
    ).fetchone()
    return row["id"] if row else None


def name_company(conn: sqlite3.Connection, job: Job, dedupe_key: str) -> int | None:
    """A known job stored without its company ("(Indeed)", from an alert parsed before its
    layout was understood) now comes with it: keep the company, the place and the dedupe key
    they give. Returns the id when the job is still open and untouched by the candidate, so the
    caller screens it again; None if nothing changed or the candidate already decided."""
    row = conn.execute(
        "SELECT id, status, status_reason FROM jobs WHERE ats = ? AND ats_job_id = ? "
        "AND company LIKE '(%)'",
        (job.ats, job.ats_job_id),
    ).fetchone()
    if row is None:
        return None
    with conn:
        conn.execute(
            "UPDATE jobs SET company = ?, location = ?, remote = ?, dedupe_key = ?, updated_at = ? "
            "WHERE id = ?",
            (job.company, job.location, int(job.remote), dedupe_key, _now(), row["id"]),
        )
    still_open = row["status"] == Status.DISCOVERED.value
    return row["id"] if still_open and row["status_reason"] != REOPENED_MANUALLY else None


def set_description(conn: sqlite3.Connection, job_id: int, description: str) -> None:
    with conn:
        conn.execute(
            "UPDATE jobs SET description = ?, updated_at = ? WHERE id = ?",
            (description, _now(), job_id),
        )


def insert_job(
    conn: sqlite3.Connection,
    job: Job,
    *,
    dedupe_key: str,
    status: Status,
    status_reason: str = "",
    role_family: str = "",
) -> int:
    now = _now()
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO jobs (source, ats, ats_job_id, company, title, location, url, remote,
                              posted_at, posted_approx, recommended, description, dedupe_key,
                              status, status_reason, role_family, first_seen_at, last_seen_at,
                              updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job.source,
                job.ats,
                job.ats_job_id,
                job.company,
                job.title,
                job.location,
                job.url,
                int(job.remote),
                job.posted_at.isoformat() if job.posted_at else None,
                int(job.posted_approx),
                int(job.recommended),
                job.description,
                dedupe_key,
                status.value,
                status_reason,
                role_family,
                now,
                now,
                now,
            ),
        )
    return int(cursor.lastrowid)


def dedupe_inputs(conn: sqlite3.Connection) -> list[tuple[int, str, str, str, str]]:
    """(id, company, title, location, stored dedupe key) of every job."""
    rows = conn.execute("SELECT id, company, title, location, dedupe_key FROM jobs")
    return [tuple(r) for r in rows]


def set_dedupe_keys(conn: sqlite3.Connection, keys: dict[int, str]) -> None:
    with conn:
        conn.executemany(
            "UPDATE jobs SET dedupe_key = ? WHERE id = ?", [(k, i) for i, k in keys.items()]
        )


def last_seen_at(conn: sqlite3.Connection, source: str) -> datetime | None:
    """Most recent time any job from this source was seen (≈ its last successful run)."""
    row = conn.execute("SELECT MAX(last_seen_at) AS ts FROM jobs WHERE source = ?", (source,))
    value = row.fetchone()["ts"]
    return datetime.fromisoformat(value) if value else None


def find_by_dedupe_key(
    conn: sqlite3.Connection, dedupe_key: str, *, other_than: int | None = None
) -> int | None:
    row = conn.execute(
        "SELECT id FROM jobs WHERE dedupe_key = ? AND status != ? AND id != ? ORDER BY id LIMIT 1",
        (dedupe_key, Status.SKIPPED.value, -1 if other_than is None else other_than),
    ).fetchone()
    return row["id"] if row else None


def set_status(
    conn: sqlite3.Connection,
    job_id: int,
    new: Status,
    reason: str = "",
    role_family: str | None = None,
) -> None:
    row = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise KeyError(job_id)
    check_transition(Status(row["status"]), new)
    with conn:
        conn.execute(
            "UPDATE jobs SET status = ?, status_reason = ?, "
            "role_family = COALESCE(?, role_family), updated_at = ? WHERE id = ?",
            (new.value, reason, role_family, _now(), job_id),
        )


def screenable_jobs(conn: sqlite3.Connection) -> list[tuple[int, Status, str, Job, datetime]]:
    """Jobs whose screening can be redone: discovered, or skipped by a filter, with the time
    each was first seen (how fresh a posting was is judged at that moment).

    Duplicates and the candidate's own decisions (not interested, reopened) are left alone.
    """
    rows = conn.execute(
        "SELECT * FROM jobs WHERE (status = ? OR (status = ? AND status_reason NOT LIKE ?)) "
        "AND status_reason NOT IN (?, ?) AND hidden = 0",
        (
            Status.DISCOVERED.value,
            Status.SKIPPED.value,
            "duplicate_of%",
            NOT_INTERESTED,
            REOPENED_MANUALLY,
        ),
    ).fetchall()
    return [
        (
            r["id"],
            Status(r["status"]),
            r["status_reason"],
            Job(
                source=r["source"],
                ats=r["ats"],
                ats_job_id=r["ats_job_id"],
                company=r["company"],
                title=r["title"],
                location=r["location"],
                url=r["url"],
                remote=bool(r["remote"]),
                posted_at=r["posted_at"],
                posted_approx=bool(r["posted_approx"]),
                recommended=bool(r["recommended"]),
                description=r["description"],
            ),
            datetime.fromisoformat(r["first_seen_at"]),
        )
        for r in rows
    ]


def list_jobs(
    conn: sqlite3.Connection,
    *,
    status: Status | None = None,
    role_family: str | None = None,
    limit: int = 100,
) -> list[JobRow]:
    query = f"SELECT {_ROW_COLUMNS} FROM jobs"
    conditions: list[str] = []
    params: list[object] = []
    if status is not None:
        conditions.append("status = ?")
        params.append(status.value)
    if role_family is not None:
        conditions.append("role_family = ?")
        params.append(role_family)
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY first_seen_at DESC, id DESC LIMIT ?"
    rows = conn.execute(query, (*params, limit)).fetchall()
    return [_job_row(r) for r in rows]


def applied_jobs(conn: sqlite3.Connection) -> list[JobRow]:
    """Every job the candidate applied to, whatever happened next."""
    statuses = (
        Status.SUBMITTED,
        Status.CONFIRMED,
        Status.UNCERTAIN,
        Status.INTERVIEW,
        Status.REJECTED,
    )
    return [r for s in statuses for r in list_jobs(conn, status=s, limit=100_000)]


def find_job(conn: sqlite3.Connection, ats: str, ats_job_id: str) -> JobRow | None:
    row = conn.execute(
        f"SELECT {_ROW_COLUMNS} FROM jobs WHERE ats = ? AND ats_job_id = ?", (ats, ats_job_id)
    ).fetchone()
    return _job_row(row) if row else None


def get_job(conn: sqlite3.Connection, job_id: int) -> JobRow | None:
    row = conn.execute(f"SELECT {_ROW_COLUMNS} FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return _job_row(row) if row else None


def descriptions(conn: sqlite3.Connection, job_ids: Iterable[int]) -> dict[int, str]:
    ids = list(job_ids)
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = conn.execute(f"SELECT id, description FROM jobs WHERE id IN ({marks})", ids)
    return {r["id"]: r["description"] for r in rows}


def mark_applied(conn: sqlite3.Connection, job_id: int, *, undo: bool = False) -> JobRow:
    """The candidate applied by hand (`jobbot applied`); `undo` reopens only a mark made by hand
    or from a confirmation email. An undone email mark is not redone by the next run."""
    job = get_job(conn, job_id)
    if job is None:
        raise KeyError(job_id)
    if undo:
        marks = (APPLIED_MANUALLY, APPLIED_BY_EMAIL)
        if job.status != Status.SUBMITTED or job.status_reason not in marks:
            raise InvalidTransition(f"#{job_id} was not marked as applied by hand or by email")
        reason = REOPENED_MANUALLY if job.status_reason == APPLIED_BY_EMAIL else ""
        set_status(conn, job_id, Status.DISCOVERED, reason)
    else:
        set_status(conn, job_id, Status.SUBMITTED, APPLIED_MANUALLY)
    return get_job(conn, job_id)


def mark_not_interested(conn: sqlite3.Connection, job_id: int) -> JobRow:
    """The candidate discards an open job; `rescreen` will not reopen it."""
    set_status(conn, job_id, Status.SKIPPED, NOT_INTERESTED)
    return get_job(conn, job_id)


def reopen(conn: sqlite3.Connection, job_id: int) -> JobRow:
    """Back to pending: a job the candidate or a filter discarded (never a duplicate)."""
    job = get_job(conn, job_id)
    if job is None:
        raise KeyError(job_id)
    if job.status != Status.SKIPPED or job.status_reason.startswith("duplicate_of"):
        raise InvalidTransition(f"#{job_id} cannot be reopened ({job.status.value})")
    set_status(conn, job_id, Status.DISCOVERED, REOPENED_MANUALLY)
    return get_job(conn, job_id)


def set_hidden(conn: sqlite3.Connection, job_id: int, hidden: bool = True) -> JobRow:
    """Take a discarded job off the Descartadas list (or put it back). `rescreen` leaves hidden
    jobs alone, so a change of filters does not bring them back."""
    job = get_job(conn, job_id)
    if job is None:
        raise KeyError(job_id)
    if job.status != Status.SKIPPED:
        raise InvalidTransition(f"#{job_id} is not discarded ({job.status.value})")
    with conn:
        conn.execute(
            "UPDATE jobs SET hidden = ?, updated_at = ? WHERE id = ?",
            (int(hidden), _now(), job_id),
        )
    return get_job(conn, job_id)


def set_hidden_many(conn: sqlite3.Connection, job_ids: list[int], hidden: bool = True) -> int:
    """`set_hidden` for every discarded job of `job_ids`, in one transaction; jobs in any other
    state are left alone. Returns how many changed (ADR-025)."""
    changed = 0
    now = _now()
    with conn:
        for start in range(0, len(job_ids), 500):  # SQLite caps the parameters per statement
            chunk = job_ids[start : start + 500]
            changed += conn.execute(
                f"UPDATE jobs SET hidden = ?, updated_at = ? WHERE status = ? AND hidden != ? "
                f"AND id IN ({', '.join('?' * len(chunk))})",
                (int(hidden), now, Status.SKIPPED.value, int(hidden), *chunk),
            ).rowcount
    return changed


def set_outcome(conn: sqlite3.Connection, job_id: int, outcome: Status) -> JobRow:
    """What happened after applying: INTERVIEW or REJECTED, marked by the candidate."""
    if outcome not in (Status.INTERVIEW, Status.REJECTED):
        raise ValueError(outcome)
    set_status(conn, job_id, outcome, "manual")
    job = get_job(conn, job_id)
    if job is None:
        raise KeyError(job_id)
    return job


def count_by_status(conn: sqlite3.Connection) -> dict[Status, int]:
    rows = conn.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status").fetchall()
    return {Status(r["status"]): r["n"] for r in rows}


def last_search_at(conn: sqlite3.Connection) -> datetime | None:
    """When any source last returned jobs (≈ the last discovery run)."""
    value = conn.execute("SELECT MAX(last_seen_at) AS ts FROM jobs").fetchone()["ts"]
    return datetime.fromisoformat(value) if value else None


def new_matches_since(conn: sqlite3.Connection, since: str) -> list[JobRow]:
    """Jobs first seen at or after `since` (UTC ISO) that passed the filters."""
    rows = conn.execute(
        f"SELECT {_ROW_COLUMNS} FROM jobs WHERE status = ? AND first_seen_at >= ? "
        "ORDER BY role_family, company, title",
        (Status.DISCOVERED.value, since),
    ).fetchall()
    return [_job_row(r) for r in rows]


def stats(conn: sqlite3.Connection) -> list[tuple[str, str, str, int]]:
    rows = conn.execute(
        "SELECT source, role_family, status, COUNT(*) AS n FROM jobs "
        "GROUP BY source, role_family, status ORDER BY source, role_family, status"
    ).fetchall()
    return [(r["source"], r["role_family"], r["status"], r["n"]) for r in rows]
