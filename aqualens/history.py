from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from .schemas import WaterQualityAssessment

DEFAULT_DB = Path(os.getenv("AQUALENS_DB", "data/aqualens.db"))


def _connect(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    return connection


def initialize(db_path: Path = DEFAULT_DB) -> None:
    with _connect(db_path) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS assessments (
                sample_id TEXT PRIMARY KEY,
                assessed_at TEXT NOT NULL,
                captured_at TEXT,
                location TEXT,
                turbidity_ntu REAL,
                ph REAL,
                tds_mg_l REAL,
                wqi INTEGER,
                status TEXT NOT NULL,
                rubric_version TEXT NOT NULL,
                payload TEXT NOT NULL,
                assessment_type TEXT,
                rating TEXT,
                image_score INTEGER,
                sensor_score INTEGER,
                entry_id INTEGER
            )
        """)
        cols = {c["name"]: c["notnull"] for c in con.execute("PRAGMA table_info(assessments)")}
        if cols.get("turbidity_ntu") or "entry_id" not in cols:
            old = [c for c in cols if c in ("sample_id", "assessed_at", "captured_at", "location", "turbidity_ntu", "ph", "tds_mg_l", "wqi", "status", "rubric_version", "payload")]
            names = ", ".join(old)
            con.execute("ALTER TABLE assessments RENAME TO assessments_old")
            con.execute("""
                CREATE TABLE assessments (
                    sample_id TEXT PRIMARY KEY, assessed_at TEXT NOT NULL, captured_at TEXT, location TEXT,
                    turbidity_ntu REAL, ph REAL, tds_mg_l REAL, wqi INTEGER, status TEXT NOT NULL, rubric_version TEXT NOT NULL, payload TEXT NOT NULL,
                    assessment_type TEXT, rating TEXT, image_score INTEGER, sensor_score INTEGER, entry_id INTEGER
                )
            """)
            con.execute(f"INSERT INTO assessments ({names}) SELECT {names} FROM assessments_old")
            con.execute("DROP TABLE assessments_old")
        con.execute("""
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                body TEXT NOT NULL,
                location TEXT,
                captured_at TEXT NOT NULL,
                turbidity REAL,
                ph REAL,
                tds REAL,
                cues TEXT NOT NULL DEFAULT '[]',
                samples INTEGER,
                source TEXT,
                image BLOB,
                image_name TEXT,
                is_seed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)
        if any(c["name"] in ("turbidity", "image") and c["notnull"] for c in con.execute("PRAGMA table_info(entries)")):
            con.execute("ALTER TABLE entries RENAME TO entries_old")
            con.execute("""
                CREATE TABLE entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, location TEXT, captured_at TEXT NOT NULL,
                    turbidity REAL, ph REAL, tds REAL, cues TEXT NOT NULL DEFAULT '[]', samples INTEGER, source TEXT,
                    image BLOB, image_name TEXT, is_seed INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
                )
            """)
            con.execute("INSERT INTO entries SELECT * FROM entries_old")
            con.execute("DROP TABLE entries_old")


def save_entry(body: str, location: str | None, captured_at: datetime, turbidity: float | None, ph: float | None, tds: float | None, image: bytes | None, image_name: str | None,
               cues: list[str] | None = None, samples: int | None = None, source: str | None = None, is_seed: bool = False, db_path: Path = DEFAULT_DB) -> int:
    initialize(db_path)
    with _connect(db_path) as con:
        cursor = con.execute(
            "INSERT INTO entries (body, location, captured_at, turbidity, ph, tds, cues, samples, source, image, image_name, is_seed, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (body, location, captured_at.isoformat(), turbidity, ph, tds, json.dumps(cues or []), samples, source, image, image_name, int(is_seed), datetime.now().isoformat()),
        )
        return cursor.lastrowid


def load_entries(db_path: Path = DEFAULT_DB) -> list[dict]:
    initialize(db_path)
    with _connect(db_path) as con:
        rows = con.execute("SELECT * FROM entries ORDER BY captured_at").fetchall()
    return [{**dict(r), "cues": json.loads(r["cues"])} for r in rows]


def delete_entry(entry_id: int, db_path: Path = DEFAULT_DB) -> None:
    initialize(db_path)
    with _connect(db_path) as con:
        con.execute("DELETE FROM entries WHERE id=?", (entry_id,))
        con.execute("DELETE FROM assessments WHERE entry_id=?", (entry_id,))


def load_entry_image(entry_id: int, db_path: Path = DEFAULT_DB) -> tuple[str, bytes] | None:
    initialize(db_path)
    with _connect(db_path) as con:
        row = con.execute("SELECT image_name, image FROM entries WHERE id=? AND image IS NOT NULL", (entry_id,)).fetchone()
    return (row["image_name"], row["image"]) if row else None


def seed_entries_if_empty(seeds: list[dict], db_path: Path = DEFAULT_DB) -> None:
    initialize(db_path)
    with _connect(db_path) as con:
        con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        if con.execute("SELECT 1 FROM entries WHERE is_seed=1 LIMIT 1").fetchone():
            con.execute("INSERT OR IGNORE INTO meta VALUES ('seeded', '1')")
            con.execute("UPDATE entries SET captured_at = strftime('%Y-%m-%dT%H:%M:%S', date(created_at, '-1 day') || ' ' || time(captured_at)) WHERE is_seed=1")
            return
        if con.execute("SELECT 1 FROM meta WHERE key='seeded'").fetchone():
            return
        con.execute("INSERT INTO meta VALUES ('seeded', '1')")
    for s in seeds:
        save_entry(is_seed=True, db_path=db_path, **s)


def assessment_type(assessment: WaterQualityAssessment) -> str:
    agent = assessment.agent
    if agent is None:
        return "Image + sensor"
    has_image = agent.image_applicable and agent.scores.image_score is not None
    has_sensor = agent.scores.sensor_score is not None
    return "Image + sensor" if has_image and has_sensor else "Image only" if has_image else "Sensor only"


def save_assessment(assessment: WaterQualityAssessment, captured_at: str | None, location: str | None, db_path: Path = DEFAULT_DB, entry_id: int | None = None) -> None:
    if assessment.water_quality_index is None:
        raise ValueError("Cannot save an assessment without a score")
    sensors, agent = assessment.sensor_summary, assessment.agent
    initialize(db_path)
    with _connect(db_path) as con:
        con.execute("""
            INSERT INTO assessments
            (sample_id, assessed_at, captured_at, location, turbidity_ntu, ph, tds_mg_l, wqi, status, rubric_version, payload, assessment_type, rating, image_score, sensor_score, entry_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(sample_id) DO UPDATE SET
              assessed_at=excluded.assessed_at, captured_at=excluded.captured_at, location=excluded.location,
              turbidity_ntu=excluded.turbidity_ntu, ph=excluded.ph, tds_mg_l=excluded.tds_mg_l,
              wqi=excluded.wqi, status=excluded.status, rubric_version=excluded.rubric_version, payload=excluded.payload,
              assessment_type=excluded.assessment_type, rating=excluded.rating, image_score=excluded.image_score,
              sensor_score=excluded.sensor_score, entry_id=excluded.entry_id
        """, (
            assessment.sample_id, assessment.assessed_at.isoformat(), captured_at, location,
            sensors.turbidity_ntu if sensors else None, sensors.ph if sensors else None, sensors.tds_mg_l if sensors else None,
            assessment.water_quality_index, assessment.water_quality_status, assessment.rubric_version, assessment.model_dump_json(),
            assessment_type(assessment), agent.scores.rating if agent else None, agent.scores.image_score if agent else None,
            agent.scores.sensor_score if agent else None, entry_id,
        ))


def load_history(db_path: Path = DEFAULT_DB) -> pd.DataFrame:
    initialize(db_path)
    with _connect(db_path) as con:
        rows = con.execute("SELECT * FROM assessments ORDER BY COALESCE(captured_at, assessed_at)").fetchall()
    return pd.DataFrame([dict(row) for row in rows])


def load_assessment(sample_id: str, db_path: Path = DEFAULT_DB) -> WaterQualityAssessment | None:
    with _connect(db_path) as con:
        row = con.execute("SELECT payload FROM assessments WHERE sample_id=?", (sample_id,)).fetchone()
    return WaterQualityAssessment.model_validate(json.loads(row["payload"])) if row else None
