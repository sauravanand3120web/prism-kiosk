"""Coordinates RFID identity, OCR, existing P.R.I.S.M jobs and device feedback."""
from __future__ import annotations
import logging, time, uuid, threading
from pathlib import Path
from .database import KioskDatabase
from .ocr import image_to_text, capture_camera_frame
from worker import CheckRequest
log = logging.getLogger(__name__)

class KioskService:
    def __init__(self, db: KioskDatabase, runner, mqtt=None, reference_dir="reference_library",
                 camera_index=0, academic_enabled=True):
        self.db, self.runner, self.mqtt = db, runner, mqtt
        self.reference_dir = Path(reference_dir)
        self.camera_index = camera_index
        self.academic_enabled = academic_enabled
        self.pending_students = {}  # device_id -> (student_id, timestamp)
        self.pending_ttl_seconds = 120
        self._pending_lock = threading.Lock()

    def _publish(self, device_id, suffix, payload):
        if self.mqtt and device_id:
            self.mqtt.publish(device_id, suffix, payload)

    def _consume_pending_student(self, device_id: str):
        with self._pending_lock:
            pending = self.pending_students.pop(device_id, None)
        if not pending:
            return None
        student_id, created_at = pending
        if time.time() - created_at > self.pending_ttl_seconds:
            return None
        return student_id

    def handle_mqtt_event(self, device_id: str, event_type: str, payload: dict):
        self.db.log_event(device_id, event_type, payload)
        if event_type == "status":
            self.db.set_device_status(device_id, bool(payload.get("online", True)),
                                      str(payload.get("firmware_version", "")))
        elif event_type == "heartbeat":
            self.db.set_device_status(device_id, True, str(payload.get("firmware_version", "")))
        elif event_type == "rfid":
            uid = str(payload.get("card_uid", "")).strip().upper()
            student = self.db.get_student_by_card(uid)
            if not student:
                self._publish(device_id, "command", {"command_id": uuid.uuid4().hex,
                    "action": "show_message", "message": "Unknown card"})
                return
            with self._pending_lock:
                self.pending_students[device_id] = (student["id"], time.time())
            self._publish(device_id, "command", {"command_id": uuid.uuid4().hex,
                "action": "show_message", "message": f"Welcome {student['display_name'][:16]}. Press scan"})
        elif event_type == "button" and payload.get("action") == "start_scan":
            student_id = self._consume_pending_student(device_id)
            if not student_id:
                self._publish(device_id, "command", {"command_id": uuid.uuid4().hex,
                    "action": "show_message", "message": "Tap student card first"})
                return
            try:
                frame = capture_camera_frame(self.camera_index)
                self.submit_image(student_id, device_id, frame, "camera-capture.jpg")
            except Exception as exc:
                log.exception("Kiosk capture failed for device %s", device_id)
                self._publish(device_id, "command", {"command_id": uuid.uuid4().hex,
                    "action": "show_error", "message": str(exc)[:64] or "Capture failed"})

    def _reference_uploads(self):
        refs = []
        if self.reference_dir.exists():
            for p in sorted(self.reference_dir.iterdir()):
                if p.is_file() and p.suffix.lower() in (".pdf", ".txt", ".md"):
                    try:
                        raw = p.read_bytes()
                        if raw:
                            refs.append((p.name, raw))
                    except OSError:
                        log.warning("Could not read reference file %s", p)
        return refs

    def submit_text(self, student_id: str, device_id: str | None, text: str,
                    input_kind: str, filename: str, ocr_confidence=None, warning=None, warnings=None):
        if not text or len(text.strip()) < 40:
            raise ValueError("Not enough readable text was extracted. Rescan or upload a clearer file.")
        scan_id = self.db.create_scan(student_id, device_id, input_kind, filename)
        refs = self._reference_uploads()
        use_academic = self.academic_enabled and not refs
        base_warnings = list(warnings or [])
        if input_kind in ("camera", "image"):
            base_warnings.insert(0, "OCR-derived text: recognition errors can reduce matching accuracy.")
        if warning:
            base_warnings.append(warning)
        req = CheckRequest(
            paper=(Path(filename).stem + ".txt", text.encode("utf-8")),
            references=refs,
            use_academic=use_academic,
            base_warnings=base_warnings,
        )
        try:
            rec, future = self.runner.start(req, owner=f"kiosk:{student_id}")
        except Exception:
            self.db.update_scan(scan_id, status="error", warning="Could not queue originality check.")
            raise
        self.db.update_scan(scan_id, ocr_confidence=ocr_confidence, ocr_text_chars=len(text))
        future.add_done_callback(lambda _f: self._finish_scan(scan_id, rec.id))
        self._publish(device_id, "progress", {"scan_id": scan_id, "stage": "matching", "percent": 45,
                                              "message": "Checking against available sources"})
        return {"scan_id": scan_id, "job_id": rec.id, "status": "queued"}

    def _finish_scan(self, scan_id: str, job_id: str):
        rec = self.runner.status(job_id)
        if rec is None:
            self.db.update_scan(scan_id, status="error", warning="Matching job expired.")
            return
        if rec.status != "done" or not rec.result:
            message = rec.error or "Matching failed."
            self.db.update_scan(scan_id, status="error", warning=message)
            row = self.db.get_scan(scan_id)
            self._publish(row.get("device_id") if row else None, "command", {
                "command_id": uuid.uuid4().hex, "action": "show_error", "message": message[:64]})
            return
        self.db.save_result(scan_id, job_id, rec.result)
        self.db.update_scan(scan_id, status="done")
        row = self.db.get_scan(scan_id)
        device_id = row.get("device_id") if row else None
        report = rec.result.get("report") or {}
        overall = rec.result.get("overall") or {}
        band = report.get("band", "look")
        label = report.get("label", "Needs review")
        self._publish(device_id, "result", {"scan_id": scan_id, "band": band, "label": label,
            "similarity_pct": overall.get("similarity_pct"), "needs_review": True})
        self._publish(device_id, "progress", {"scan_id": scan_id, "stage": "complete", "percent": 100,
            "message": "Result available on dashboard"})

    def submit_image(self, student_id: str, device_id: str | None, image_bytes: bytes, filename: str):
        ocr = image_to_text(image_bytes)
        warning = " ".join(ocr.warnings) if ocr.warnings else None
        return self.submit_text(student_id, device_id, ocr.text, "camera" if device_id else "image",
                                filename, ocr.mean_confidence, warning)

    def submit_pdf_text(self, student_id: str, filename: str, extracted_text: str, warnings=None):
        return self.submit_text(student_id, None, extracted_text, "pdf-upload", filename, warnings=warnings)
