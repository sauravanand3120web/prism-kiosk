"""Image preprocessing and OCR. Tesseract is optional at import time."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import shutil
import tempfile
import os

@dataclass
class OCRResult:
    text: str
    mean_confidence: float
    warnings: list[str]
    page_count: int = 1

class OCRError(RuntimeError):
    pass

def tesseract_available() -> bool:
    try:
        import pytesseract
        return bool(shutil.which("tesseract") or getattr(pytesseract.pytesseract, "tesseract_cmd", None))
    except ImportError:
        return False

def image_to_text(image_bytes: bytes, language: str = "eng") -> OCRResult:
    if not image_bytes:
        raise OCRError("The submitted image is empty.")
    try:
        import cv2
        import numpy as np
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise OCRError("OCR dependencies are missing. Install backend/requirements-kiosk.txt.") from exc
    if not (shutil.which("tesseract") or Path(pytesseract.pytesseract.tesseract_cmd).exists()):
        raise OCRError("Tesseract executable was not found. Install Tesseract and configure PATH.")
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise OCRError("The uploaded file is not a readable image.")
    h, w = image.shape[:2]
    if h * w > 25_000_000:
        raise OCRError("Image dimensions exceed the 25-megapixel processing limit.")
    if min(h, w) < 500:
        image = cv2.resize(image, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    denoised = cv2.bilateralFilter(gray, 9, 75, 75)
    threshold = cv2.adaptiveThreshold(denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                      cv2.THRESH_BINARY, 31, 11)
    pil = Image.fromarray(threshold)
    try:
        data = pytesseract.image_to_data(pil, lang=language, config="--oem 3 --psm 6",
                                         output_type=pytesseract.Output.DICT)
        text = pytesseract.image_to_string(pil, lang=language, config="--oem 3 --psm 6").strip()
    except Exception as exc:
        raise OCRError(f"Tesseract could not process this page: {exc}") from exc
    confidences = []
    for value in data.get("conf", []):
        try:
            score = float(value)
            if score >= 0: confidences.append(score)
        except (TypeError, ValueError):
            pass
    mean_conf = round(sum(confidences)/len(confidences), 1) if confidences else 0.0
    warnings = []
    if len(text) < 80:
        warnings.append("Very little text was extracted; retake the photo with the page flat, well-lit and in focus.")
    if mean_conf < 45:
        warnings.append("OCR confidence is low. Recognition errors can reduce matching accuracy; review the extracted text.")
    if not text:
        warnings.append("No readable text was detected.")
    return OCRResult(text=text, mean_confidence=mean_conf, warnings=warnings)

def capture_camera_frame(camera_index: int = 0) -> bytes:
    try:
        import cv2
    except ImportError as exc:
        raise OCRError("OpenCV is not installed.") from exc
    cap = cv2.VideoCapture(camera_index)
    try:
        if not cap.isOpened():
            raise OCRError("Camera is unavailable. Connect a webcam or use PDF/image upload.")
        ok, frame = cap.read()
        if not ok or frame is None:
            raise OCRError("Camera did not return a frame.")
        ok, encoded = cv2.imencode(".jpg", frame)
        if not ok:
            raise OCRError("Could not encode camera frame.")
        return encoded.tobytes()
    finally:
        cap.release()
