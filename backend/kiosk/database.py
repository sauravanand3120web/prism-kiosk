"""SQLite persistence for PRISM Kiosk operational records.

The original P.R.I.S.M job store remains responsible for ephemeral matching jobs.
This database stores kiosk-specific student, device, scan and result metadata.
"""
from __future__ import annotations
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional

class KioskDatabase:
    def __init__(self, path: str = "data/prism_kiosk.sqlite3"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.initialize()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA journal_mode=WAL")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self):
        schema = """
        CREATE TABLE IF NOT EXISTS students (
          id TEXT PRIMARY KEY, card_uid TEXT NOT NULL UNIQUE,
          student_code TEXT NOT NULL UNIQUE, display_name TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS devices (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, location TEXT,
          online INTEGER NOT NULL DEFAULT 0, last_seen REAL,
          firmware_version TEXT, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS scans (
          id TEXT PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(id),
          device_id TEXT, input_kind TEXT NOT NULL, status TEXT NOT NULL,
          filename TEXT, ocr_confidence REAL, ocr_text_chars INTEGER DEFAULT 0,
          warning TEXT, created_at REAL NOT NULL, completed_at REAL
        );
        CREATE INDEX IF NOT EXISTS scans_created_idx ON scans(created_at DESC);
        CREATE TABLE IF NOT EXISTS results (
          id TEXT PRIMARY KEY, scan_id TEXT NOT NULL UNIQUE REFERENCES scans(id) ON DELETE CASCADE,
          job_id TEXT, risk_band TEXT, similarity_pct REAL, review_count INTEGER,
          report_json TEXT NOT NULL, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS device_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT, event_type TEXT NOT NULL,
          payload_json TEXT NOT NULL, created_at REAL NOT NULL
        );
        """
        with self._lock, self.connect() as c:
            c.executescript(schema)

    def add_student(self, card_uid: str, student_code: str, display_name: str):
        card_uid = (card_uid or "").strip().upper()
        student_code = (student_code or "").strip()
        display_name = (display_name or "").strip()
        if not card_uid or len(card_uid) > 64 or not student_code or len(student_code) > 64:
            raise ValueError("Card UID and student code must be non-empty and within 64 characters.")
        if not display_name or len(display_name) > 120:
            raise ValueError("Student display name must be non-empty and within 120 characters.")
        sid = uuid.uuid4().hex
        with self._lock, self.connect() as c:
            c.execute("""INSERT INTO students(id,card_uid,student_code,display_name,created_at)
                         VALUES(?,?,?,?,?)""",
                      (sid, card_uid, student_code, display_name, time.time()))
        return sid

    def get_student_by_card(self, card_uid: str):
        with self.connect() as c:
            row = c.execute("SELECT * FROM students WHERE card_uid=? AND active=1",
                            (card_uid.strip().upper(),)).fetchone()
            return dict(row) if row else None

    def upsert_device(self, device_id: str, name: str = "PRISM Kiosk", location: str = ""):
        now = time.time()
        with self._lock, self.connect() as c:
            c.execute("""INSERT INTO devices(id,name,location,online,last_seen,created_at)
                         VALUES(?,?,?,1,?,?)
                         ON CONFLICT(id) DO UPDATE SET name=excluded.name,
                         location=excluded.location, online=1,last_seen=excluded.last_seen""",
                      (device_id, name, location, now, now))

    def set_device_status(self, device_id: str, online: bool, firmware_version: str = ""):
        now = time.time()
        with self._lock, self.connect() as c:
            c.execute("""INSERT INTO devices(id,name,online,last_seen,firmware_version,created_at)
                         VALUES(?, ?, ?, ?, ?, ?)
                         ON CONFLICT(id) DO UPDATE SET online=excluded.online,
                         last_seen=excluded.last_seen,
                         firmware_version=COALESCE(NULLIF(excluded.firmware_version,''),devices.firmware_version)""",
                      (device_id, device_id, int(online), now, firmware_version, now))

    def log_event(self, device_id: Optional[str], event_type: str, payload: dict[str, Any]):
        with self._lock, self.connect() as c:
            c.execute("INSERT INTO device_events(device_id,event_type,payload_json,created_at) VALUES(?,?,?,?)",
                      (device_id, event_type, json.dumps(payload, ensure_ascii=False), time.time()))

    def create_scan(self, student_id: str, device_id: Optional[str], input_kind: str,
                    filename: str = "", status: str = "processing"):
        scan_id = uuid.uuid4().hex
        with self._lock, self.connect() as c:
            c.execute("""INSERT INTO scans(id,student_id,device_id,input_kind,status,filename,created_at)
                         VALUES(?,?,?,?,?,?,?)""",
                      (scan_id, student_id, device_id, input_kind, status, filename, time.time()))
        return scan_id

    def update_scan(self, scan_id: str, **fields):
        allowed = {"status", "ocr_confidence", "ocr_text_chars", "warning", "completed_at"}
        if set(fields) - allowed:
            raise ValueError("Unsupported scan fields")
        if not fields:
            return
        fields["completed_at"] = fields.get("completed_at", time.time()) if fields.get("status") in ("done","error") else fields.get("completed_at")
        fields = {k:v for k,v in fields.items() if v is not None}
        sql = ", ".join(f"{k}=?" for k in fields)
        with self._lock, self.connect() as c:
            c.execute(f"UPDATE scans SET {sql} WHERE id=?", (*fields.values(), scan_id))

    def save_result(self, scan_id: str, job_id: str, result: dict):
        # Keep the review evidence, but do not duplicate the entire submitted manuscript
        # or parser offsets in the operational database.
        stored_result = dict(result)
        stored_result.pop("document_text", None)
        stored_result.pop("paragraphs", None)
        report = result.get("report") or {}
        overall = result.get("overall") or {}
        with self._lock, self.connect() as c:
            c.execute("""INSERT OR REPLACE INTO results
                (id,scan_id,job_id,risk_band,similarity_pct,review_count,report_json,created_at)
                VALUES(?,?,?,?,?,?,?,?)""",
                (uuid.uuid4().hex, scan_id, job_id, report.get("band"),
                 overall.get("similarity_pct"), overall.get("review_count"),
                 json.dumps(stored_result, ensure_ascii=False), time.time()))

    def get_scan(self, scan_id: str):
        with self.connect() as c:
            row = c.execute("""SELECT s.*, st.student_code,st.display_name,d.name AS device_name,
                r.job_id,r.risk_band,r.similarity_pct,r.review_count,r.report_json
                FROM scans s JOIN students st ON st.id=s.student_id
                LEFT JOIN devices d ON d.id=s.device_id
                LEFT JOIN results r ON r.scan_id=s.id WHERE s.id=?""", (scan_id,)).fetchone()
            if not row: return None
            out = dict(row)
            if out.get("report_json"):
                out["report"] = json.loads(out.pop("report_json"))
            return out

    def list_scans(self, limit: int = 50):
        with self.connect() as c:
            rows = c.execute("""SELECT s.id,s.status,s.input_kind,s.filename,s.ocr_confidence,
                s.created_at,s.completed_at,st.student_code,st.display_name,d.name AS device_name,
                r.job_id,r.risk_band,r.similarity_pct,r.review_count
                FROM scans s JOIN students st ON st.id=s.student_id
                LEFT JOIN devices d ON d.id=s.device_id LEFT JOIN results r ON r.scan_id=s.id
                ORDER BY s.created_at DESC LIMIT ?""", (max(1,min(limit,200)),)).fetchall()
            return [dict(r) for r in rows]


    def purge_old_records(self, retention_days: int = 30):
        """Delete old scan/result/event rows; retain student and device registrations."""
        cutoff = time.time() - max(1, int(retention_days)) * 86400
        with self._lock, self.connect() as c:
            scan_count = c.execute("SELECT COUNT(*) FROM scans WHERE created_at < ?", (cutoff,)).fetchone()[0]
            c.execute("DELETE FROM scans WHERE created_at < ?", (cutoff,))
            c.execute("DELETE FROM device_events WHERE created_at < ?", (cutoff,))
            return int(scan_count)

    def list_devices(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM devices ORDER BY name").fetchall()]
