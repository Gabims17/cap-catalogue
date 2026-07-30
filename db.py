"""SQLite persistence for the cap catalogue.

Pure stdlib `sqlite3` — no ORM. This module owns the schema and every query;
`app.py` never touches SQLite directly. That containment is deliberate: the v2
multi-user change is "add a `users` table + a `user_id` column on `caps` + pass a
user id into these functions," not a rewrite. `caps` is the ownership unit.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "caps.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS clubs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    city           TEXT,
    region_state   TEXT,
    country        TEXT,
    continent      TEXT,
    founded_year   INTEGER,
    stadium_name   TEXT,
    stadium_city   TEXT,
    fun_facts      TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(name, city, country)
);

CREATE TABLE IF NOT EXISTS honours (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id          INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    competition      TEXT NOT NULL,
    titles_count     INTEGER,
    most_recent_year INTEGER,
    is_major         INTEGER NOT NULL DEFAULT 0,   -- SQLite has no BOOLEAN; 0/1
    UNIQUE(club_id, competition)
);

CREATE TABLE IF NOT EXISTS caps (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id            INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    cap_photo_path     TEXT NOT NULL,
    stadium_photo_path TEXT,
    acquired_date      TEXT,
    notes              TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now'))
    -- v2: add "user_id INTEGER REFERENCES users(id)"; caps stays the ownership unit
);
"""


def get_conn() -> sqlite3.Connection:
    """A connection with row access by name and FK cascades enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close.

    sqlite3's own `with connection` block commits but does NOT close the handle,
    which leaks file handles in a long-running Streamlit process (and, on Windows,
    keeps the .sqlite file locked). Use this everywhere instead.
    """
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create the schema if it does not exist. Safe to call on every run."""
    with connect() as conn:
        conn.executescript(SCHEMA)


# --------------------------------------------------------------------------- #
# Writes
# --------------------------------------------------------------------------- #

def _clean(value: Any) -> Optional[Any]:
    """Turn blank strings into NULL; strip whitespace off real strings."""
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def upsert_club(conn: sqlite3.Connection, club: dict) -> int:
    """Insert the club, or update it in place if (name, city, country) matches.

    We look the club up manually rather than lean on ON CONFLICT because the
    UNIQUE index treats NULL city/country as distinct, which would let blanks
    duplicate. Returns the club id either way.
    """
    name = _clean(club.get("name"))
    city = _clean(club.get("city"))
    country = _clean(club.get("country"))
    if not name:
        raise ValueError("Club name is required.")

    fields = {
        "name": name,
        "city": city,
        "region_state": _clean(club.get("region_state")),
        "country": country,
        "continent": _clean(club.get("continent")),
        "founded_year": _clean(club.get("founded_year")),
        "stadium_name": _clean(club.get("stadium_name")),
        "stadium_city": _clean(club.get("stadium_city")),
        "fun_facts": _clean(club.get("fun_facts")),
    }

    row = conn.execute(
        """
        SELECT id FROM clubs
        WHERE name = ?
          AND IFNULL(city, '') = IFNULL(?, '')
          AND IFNULL(country, '') = IFNULL(?, '')
        """,
        (name, city, country),
    ).fetchone()

    if row:
        club_id = row["id"]
        conn.execute(
            """
            UPDATE clubs SET
                region_state = :region_state,
                continent    = :continent,
                founded_year = :founded_year,
                stadium_name = :stadium_name,
                stadium_city = :stadium_city,
                fun_facts    = :fun_facts
            WHERE id = :id
            """,
            {**fields, "id": club_id},
        )
        return club_id

    cur = conn.execute(
        """
        INSERT INTO clubs
            (name, city, region_state, country, continent,
             founded_year, stadium_name, stadium_city, fun_facts)
        VALUES
            (:name, :city, :region_state, :country, :continent,
             :founded_year, :stadium_name, :stadium_city, :fun_facts)
        """,
        fields,
    )
    return cur.lastrowid


def replace_honours(conn: sqlite3.Connection, club_id: int, honours: list[dict]) -> None:
    """Replace all honours for a club with the given list.

    Replace-in-full keeps the edited form as the source of truth: rows the user
    deleted in the UI disappear, and there is no orphan accumulation.

    An empty list is treated as "no changes" rather than "delete everything", so
    saving a second cap for an already-known club without re-entering its honours
    does not silently wipe them.
    """
    if not any(_clean(h.get("competition")) for h in honours):
        return
    conn.execute("DELETE FROM honours WHERE club_id = ?", (club_id,))
    for h in honours:
        competition = _clean(h.get("competition"))
        if not competition:
            continue  # skip blank rows left in the editor
        conn.execute(
            """
            INSERT INTO honours
                (club_id, competition, titles_count, most_recent_year, is_major)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(club_id, competition) DO UPDATE SET
                titles_count     = excluded.titles_count,
                most_recent_year = excluded.most_recent_year,
                is_major         = excluded.is_major
            """,
            (
                club_id,
                competition,
                _clean(h.get("titles_count")),
                _clean(h.get("most_recent_year")),
                1 if h.get("is_major") else 0,
            ),
        )


def insert_cap(
    conn: sqlite3.Connection,
    club_id: int,
    cap_photo_path: str,
    stadium_photo_path: Optional[str] = None,
    acquired_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO caps
            (club_id, cap_photo_path, stadium_photo_path, acquired_date, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            club_id,
            cap_photo_path,
            _clean(stadium_photo_path),
            _clean(acquired_date),
            _clean(notes),
        ),
    )
    return cur.lastrowid


def save_cap_entry(club: dict, honours: list[dict], cap: dict) -> int:
    """One transaction: upsert club, replace its honours, insert the cap.

    Nothing here runs until the user confirms in the UI. Returns the new cap id.
    """
    with connect() as conn:
        club_id = upsert_club(conn, club)
        replace_honours(conn, club_id, honours)
        cap_id = insert_cap(
            conn,
            club_id=club_id,
            cap_photo_path=cap["cap_photo_path"],
            stadium_photo_path=cap.get("stadium_photo_path"),
            acquired_date=cap.get("acquired_date"),
            notes=cap.get("notes"),
        )
    return cap_id


# --------------------------------------------------------------------------- #
# Dashboard reads
# All geo breakdowns come from caps JOIN clubs, so they count caps you own,
# not clubs in the abstract.
# --------------------------------------------------------------------------- #

def _rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    return conn.execute(sql, params).fetchall()


def total_caps(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM caps").fetchone()["n"]


def distinct_clubs(conn: sqlite3.Connection) -> int:
    return conn.execute(
        "SELECT COUNT(DISTINCT club_id) AS n FROM caps"
    ).fetchone()["n"]


def caps_by(conn: sqlite3.Connection, geo_field: str) -> list[sqlite3.Row]:
    """Cap counts grouped by a club geo field. `geo_field` is validated, not raw."""
    allowed = {"continent", "country", "region_state"}
    if geo_field not in allowed:
        raise ValueError(f"Unsupported geo field: {geo_field}")
    return _rows(
        conn,
        f"""
        SELECT COALESCE(NULLIF(c.{geo_field}, ''), 'Unknown') AS label,
               COUNT(*) AS caps
        FROM caps cp
        JOIN clubs c ON c.id = cp.club_id
        GROUP BY label
        ORDER BY caps DESC, label ASC
        """,
    )


def caps_per_club(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return _rows(
        conn,
        """
        SELECT c.name AS label, COUNT(*) AS caps
        FROM caps cp
        JOIN clubs c ON c.id = cp.club_id
        GROUP BY c.id
        ORDER BY caps DESC, c.name ASC
        """,
    )


def oldest_club(conn: sqlite3.Connection) -> Optional[sqlite3.Row]:
    return conn.execute(
        """
        SELECT c.name, c.founded_year
        FROM clubs c
        WHERE c.founded_year IS NOT NULL
          AND c.id IN (SELECT DISTINCT club_id FROM caps)
        ORDER BY c.founded_year ASC
        LIMIT 1
        """
    ).fetchone()


def total_major_titles(conn: sqlite3.Connection) -> int:
    """Sum of major (is_major=1) title counts across the clubs you own caps for.

    Counted once per club (via DISTINCT club_id) so a club with two caps does not
    double its trophy count.
    """
    val = conn.execute(
        """
        SELECT COALESCE(SUM(titles_count), 0) AS n
        FROM honours
        WHERE is_major = 1
          AND club_id IN (SELECT DISTINCT club_id FROM caps)
        """
    ).fetchone()["n"]
    return val or 0


def top_countries(conn: sqlite3.Connection, limit: int = 5) -> list[sqlite3.Row]:
    return _rows(
        conn,
        """
        SELECT COALESCE(NULLIF(c.country, ''), 'Unknown') AS label,
               COUNT(*) AS caps
        FROM caps cp
        JOIN clubs c ON c.id = cp.club_id
        GROUP BY label
        ORDER BY caps DESC, label ASC
        LIMIT ?
        """,
        (limit,),
    )
