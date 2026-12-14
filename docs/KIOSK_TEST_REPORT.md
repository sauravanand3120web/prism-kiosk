# PRISM Kiosk test report

This file records reproducible software checks. Hardware checks are intentionally not marked passed without a physical device.

| Check | Expected | Result |
|---|---|---|
| SQLite student/card CRUD | Enroll and retrieve a normalized RFID UID | Automated unit test |
| SQLite scan/result persistence | Save and retrieve scan metadata/result JSON | Automated unit test |
| MQTT topic validation | Reject invalid device IDs and suffixes | Automated unit test |
| Python syntax | All backend Python files compile | Run `python -m compileall -q backend` from repo root |
| Existing P.R.I.S.M tests | Original matcher/API regression suite passes | Run `cd backend; pytest` |
| MQTT broker + simulator | RFID/button/status messages route through broker | Requires local Mosquitto; manual simulator test |
| OCR | Camera/image text extraction and confidence warnings | Requires Tesseract binary and test images |
| ESP32/RFID/button | Physical RFID UID and button events | Requires ESP32 and RC522 hardware |
| Camera capture | Host webcam returns a valid frame | Requires attached webcam |

Do not interpret the automated software tests as a physical-hardware certification. Record the board revision, wiring, broker version and camera model when completing the hardware checks.


## Execution notes (2026-12-13)

- Environment: Python 3.13.5, Node.js 22.16.0, Tesseract 5.5.0.
- Full backend pytest suite: passed. The suite includes kiosk SQLite, MQTT topic validation, RFID session handling, admin API authorization and generated-image OCR tests.
- `python -m compileall -q backend tools`: passed.
- `node --check frontend/js/kiosk.js`: passed.
- Docker, Mosquitto broker, Paho runtime, Arduino CLI and physical ESP32/RC522/OLED/webcam were not available in the execution environment. Broker messaging, firmware compilation and physical capture therefore remain unverified. Install `backend/requirements-kiosk.txt` before running the MQTT simulator or live MQTT bridge.
