"""HTTP endpoints for kiosk enrollment, OCR intake and scan history."""
from __future__ import annotations
from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile
from pathlib import Path
import hmac
from worker import QueueFull

router = APIRouter(prefix="/api/kiosk", tags=["PRISM Kiosk"])

def _require_admin(request: Request, supplied: str):
    expected = getattr(request.app.state, "kiosk_enrollment_token", "")
    if not expected or not hmac.compare_digest(supplied or "", expected):
        raise HTTPException(403, "A valid kiosk admin key is required.")

def _service(request: Request):
    service = getattr(request.app.state, "kiosk_service", None)
    if service is None:
        raise HTTPException(503, "Kiosk service is not configured.")
    return service

@router.get("/status")
def kiosk_status(request: Request):
    service = _service(request)
    mqtt = service.mqtt
    return {"mqtt_connected": bool(mqtt and mqtt.connected),
            "ocr_available": __import__("kiosk.ocr", fromlist=["tesseract_available"]).tesseract_available(),
            "devices": service.db.list_devices()}

@router.post("/students")
def enroll_student(request: Request, card_uid: str = Form(...),
                   student_code: str = Form(...), display_name: str = Form(...),
                   x_kiosk_admin_key: str = Header(default="", alias="X-Kiosk-Admin-Key")):
    service = _service(request)
    _require_admin(request, x_kiosk_admin_key)
    try:
        sid = service.db.add_student(card_uid, student_code, display_name)
        return {"student_id": sid, "status": "enrolled"}
    except Exception as exc:
        raise HTTPException(409, "Card UID or student code already exists.") from exc

@router.post("/devices/{device_id}/capture")
def capture_device(request: Request, device_id: str,
                   x_kiosk_admin_key: str = Header(default="", alias="X-Kiosk-Admin-Key")):
    _require_admin(request, x_kiosk_admin_key)
    service = _service(request)
    student_id = service._consume_pending_student(device_id)
    if not student_id:
        raise HTTPException(401, "Student must tap a registered RFID card first.")
    try:
        from kiosk.ocr import capture_camera_frame
        raw = capture_camera_frame(service.camera_index)
        return service.submit_image(student_id, device_id, raw, "camera-capture.jpg")
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc

@router.post("/scans/image")
async def scan_image(request: Request, card_uid: str = Form(...),
                     file: UploadFile = File(...),
                     x_kiosk_admin_key: str = Header(default="", alias="X-Kiosk-Admin-Key")):
    _require_admin(request, x_kiosk_admin_key)
    service = _service(request)
    student = service.db.get_student_by_card(card_uid)
    if not student:
        raise HTTPException(401, "Unknown RFID card.")
    raw = await file.read()
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(413, "Image exceeds 15 MB.")
    try:
        return service.submit_image(student["id"], None, raw, file.filename or "page.jpg")
    except QueueFull as exc:
        raise HTTPException(503, "The originality-check queue is full. Try again shortly.") from exc
    except Exception as exc:
        raise HTTPException(422, str(exc)) from exc

@router.post("/scans/pdf")
async def scan_pdf(request: Request, card_uid: str = Form(...),
                   file: UploadFile = File(...),
                   x_kiosk_admin_key: str = Header(default="", alias="X-Kiosk-Admin-Key")):
    _require_admin(request, x_kiosk_admin_key)
    service = _service(request)
    student = service.db.get_student_by_card(card_uid)
    if not student:
        raise HTTPException(401, "Unknown RFID card.")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".pdf", ".txt", ".md"):
        raise HTTPException(400, "Only PDF, TXT or Markdown files are supported.")
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(413, "File exceeds 20 MB.")
    from services.document_parser import parse_document
    try:
        parsed = parse_document(file.filename or "assignment.pdf", raw)
        if not parsed.text.strip():
            raise HTTPException(422, "No readable text found. For scanned PDFs, upload page images or enable PDF OCR.")
        return service.submit_pdf_text(student["id"], file.filename or "assignment", parsed.text, warnings=parsed.warnings)
    except HTTPException:
        raise
    except QueueFull as exc:
        raise HTTPException(503, "The originality-check queue is full. Try again shortly.") from exc
    except Exception as exc:
        raise HTTPException(422, f"Document parsing failed: {exc}") from exc

@router.get("/scans")
def scan_history(request: Request, limit: int = 50,
                 x_kiosk_admin_key: str = Header(default="", alias="X-Kiosk-Admin-Key")):
    _require_admin(request, x_kiosk_admin_key)
    return _service(request).db.list_scans(limit)

@router.get("/scans/{scan_id}")
def scan_detail(request: Request, scan_id: str,
                x_kiosk_admin_key: str = Header(default="", alias="X-Kiosk-Admin-Key")):
    _require_admin(request, x_kiosk_admin_key)
    row = _service(request).db.get_scan(scan_id)
    if not row:
        raise HTTPException(404, "Scan not found.")
    return row
