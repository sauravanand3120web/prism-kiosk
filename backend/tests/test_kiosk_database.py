import tempfile
import unittest
from pathlib import Path
from kiosk.database import KioskDatabase

class KioskDatabaseTests(unittest.TestCase):
    def test_student_device_scan_and_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = KioskDatabase(str(Path(tmp) / "kiosk.sqlite3"))
            sid = db.add_student("a1b2c3", "STU-001", "Test Student")
            self.assertEqual(db.get_student_by_card("A1B2C3")["id"], sid)
            db.upsert_device("kiosk-01", "Bench Kiosk", "Lab 1")
            scan = db.create_scan(sid, "kiosk-01", "image", "page.jpg")
            db.update_scan(scan, status="done", ocr_confidence=91.5, ocr_text_chars=120)
            db.save_result(scan, "job-1", {"report":{"band":"look","label":"Worth a look"},
                                           "overall":{"similarity_pct":12.5,"review_count":2}})
            row = db.get_scan(scan)
            self.assertEqual(row["risk_band"], "look")
            self.assertEqual(row["student_code"], "STU-001")
            self.assertNotIn("document_text", row["report"])
            self.assertEqual(len(db.list_scans()), 1)

    def test_retention_purges_old_scans_but_keeps_student(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = KioskDatabase(str(Path(tmp) / "kiosk.sqlite3"))
            sid = db.add_student("a1b2c3", "STU-001", "Test Student")
            scan = db.create_scan(sid, None, "pdf-upload", "old.pdf")
            with db.connect() as c:
                c.execute("UPDATE scans SET created_at=? WHERE id=?", (1, scan))
            self.assertEqual(db.purge_old_records(30), 1)
            self.assertEqual(db.list_scans(), [])
            self.assertIsNotNone(db.get_student_by_card("A1B2C3"))

    def test_unknown_card_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = KioskDatabase(str(Path(tmp) / "kiosk.sqlite3"))
            self.assertIsNone(db.get_student_by_card("NOPE"))

if __name__ == "__main__":
    unittest.main()
