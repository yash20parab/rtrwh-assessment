"""Small SQLite store for assessment history (stdlib only)."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def db_path() -> Path:
    return Path(os.environ.get("RTRWH_DB", Path(__file__).parent.parent / "data" / "rtrwh.db"))


@contextmanager
def _conn():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS assessments ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, site_name TEXT NOT NULL,"
            "input_json TEXT NOT NULL, result_json TEXT NOT NULL)"
        )
        yield con
        con.commit()
    finally:
        con.close()


def save(site_name: str, inputs: dict, result: dict) -> int:
    with _conn() as con:
        cur = con.execute(
            "INSERT INTO assessments (created_at, site_name, input_json, result_json) VALUES (?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), site_name, json.dumps(inputs), json.dumps(result)),
        )
        return int(cur.lastrowid)


def list_recent(limit: int = 50) -> list[dict]:
    with _conn() as con:
        rows = con.execute("SELECT id, created_at, site_name, result_json FROM assessments ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        res = json.loads(r["result_json"])
        out.append({
            "id": r["id"], "created_at": r["created_at"], "site_name": r["site_name"],
            "roof_area_m2": res["inputs"]["roof_area_m2"],
            "gross_m3_per_year": res["runoff"]["gross_m3_per_year"],
            "recommendation": res["recommendation"]["summary"],
        })
    return out


def get(assessment_id: int) -> dict | None:
    with _conn() as con:
        r = con.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    if r is None:
        return None
    return {"id": r["id"], "created_at": r["created_at"], "site_name": r["site_name"],
            "inputs": json.loads(r["input_json"]), "result": json.loads(r["result_json"])}
