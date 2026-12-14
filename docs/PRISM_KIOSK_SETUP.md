# PRISM Kiosk — build, setup and operation

PRISM Kiosk is an IoT intake station built as an adapter around the existing P.R.I.S.M. originality-check pipeline. The ESP32 reads an RFID card and button; a host computer (laptop/Raspberry Pi) captures the page with a USB camera, runs OCR, then submits extracted text to the existing matcher. MQTT carries device events and short status messages, never manuscript images.

## Architecture

```mermaid
flowchart LR
  RFID[MFRC522 RFID] --> ESP[ESP32 kiosk]
  BTN[Scan button] --> ESP
  ESP <-->|MQTT| BROKER[Mosquitto broker]
  BROKER <-->|MQTT| API[FastAPI kiosk adapter]
  CAM[USB webcam] --> API
  API --> OCR[OpenCV + Tesseract OCR]
  OCR --> MATCH[Existing P.R.I.S.M CheckRunner]
  MATCH --> DB[(Kiosk SQLite metadata/results)]
  API --> DASH[Kiosk dashboard]
```

The ESP32 does not process or transmit documents. A camera must be connected to the computer running the FastAPI backend. If no camera is available, the dashboard accepts a PDF/TXT/Markdown file or a page image. Scanned PDFs should be uploaded as page images if they have no selectable text.

## Hardware bill of materials

- ESP32 DevKit (3.3 V logic)
- MFRC522 RFID reader and compatible 13.56 MHz cards/tags
- Momentary push button
- LED and 220 Ω resistor (optional status indicator)
- USB webcam connected to the backend computer
- Host computer/Raspberry Pi, Wi-Fi access point and MQTT broker
- 0.96-inch I2C SSD1306 OLED (128×64) for on-device prompts; Serial Monitor remains available for diagnostics.

### Wiring (ESP32 DevKit example)

| Module | Signal | ESP32 pin |
|---|---|---:|
| RC522 | SDA/SS | GPIO 5 |
| RC522 | SCK | GPIO 18 |
| RC522 | MOSI | GPIO 23 |
| RC522 | MISO | GPIO 19 |
| RC522 | RST | GPIO 4 |
| RC522 | 3.3V / GND | 3V3 / GND |
| Button | one side / other side | GPIO 27 / GND |
| OLED | SDA / SCL / VCC / GND | GPIO 21 / GPIO 22 / 3V3 / GND |
| LED | anode through 220 Ω / cathode | GPIO 2 / GND |

**Important:** RC522 is a 3.3 V device. Do not connect its VCC to 5 V. Pin assignments are for the common ESP32 DevKit and can differ on other boards.

## 1. Backend installation (Windows PowerShell)

From the repository root:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-kiosk.txt
```

Install the Tesseract OCR executable separately. On Windows, install the official UB Mannheim Tesseract build, then ensure its install directory is on PATH (commonly `C:\Program Files\Tesseract-OCR`). Verify:

```powershell
tesseract --version
python -c "import cv2,pytesseract; print(cv2.__version__, pytesseract.get_tesseract_version())"
```

If PATH is not available to the Python process, set `pytesseract.pytesseract.tesseract_cmd` in your local environment-specific deployment wrapper; do not commit machine-specific paths.

Copy `.env.kiosk.example` to `backend/.env` (or export the variables in the shell) and replace the enrollment token and MQTT credentials. The names are prefixed `PRISM_`; the example includes `PRISM_KIOSK_ENABLED=true`. Keep `.env` out of Git.

Start the backend:

```powershell
cd backend
uvicorn main:app --host 127.0.0.1 --port 8000
```

Start the static frontend in a second PowerShell window:

```powershell
cd frontend
python _serve.py 3000
```

Open `http://127.0.0.1:3000/kiosk.html`. The original `index.html` originality-checker remains available.

## 2. MQTT broker

Use Mosquitto 2.x on the same LAN or a trusted server. The broker must be reachable by both the backend and ESP32. Configure a password file and ACL; never use anonymous access on a shared network. Example ACL policy is in `mosquitto/acl.example`. For a local Docker broker from the repository root, run:

```powershell
Copy-Item .\mosquitto\acl.example .\mosquitto\acl
docker run --rm -it -v "${PWD}\mosquitto:/mosquitto/config" eclipse-mosquitto:2 mosquitto_passwd -c /mosquitto/config/password_file prism_backend
docker run --rm -it -v "${PWD}\mosquitto:/mosquitto/config" eclipse-mosquitto:2 mosquitto_passwd /mosquitto/config/password_file kiosk_esp32_01
docker compose -f deploy/kiosk-mosquitto-compose.yml up -d
```

The commands prompt for passwords. Add another broker user and matching ACL block for each additional device. The compose file publishes port 1883 for a trusted lab LAN only; do not port-forward it to the public internet. Restrict each device to writing only its own status/heartbeat/RFID/button/ack/event topics and reading only its own command/progress/result topics.

Set `PRISM_KIOSK_RETENTION_DAYS` to choose the scan/event retention window (1–3650 days; default 30). Set `PRISM_KIOSK_MQTT_HOST`, `PRISM_KIOSK_MQTT_PORT`, `PRISM_KIOSK_MQTT_USERNAME`, `PRISM_KIOSK_MQTT_PASSWORD`, and `PRISM_KIOSK_MQTT_TLS` for the backend. For a broker on another machine, use that machine's LAN IP rather than `127.0.0.1`.

## 3. Flash the ESP32

1. Install Arduino IDE 2.x and the Espressif ESP32 board package.
2. Install Arduino libraries: **PubSubClient**, **MFRC522**, **ArduinoJson**, **Adafruit GFX Library**, and **Adafruit SSD1306**.
3. Open `firmware/esp32_prism_kiosk/esp32_prism_kiosk.ino`.
4. Set Wi-Fi SSID/password, broker IP, port, the provisioned per-device `MQTT_USERNAME`/`MQTT_PASSWORD`, and unique `DEVICE_ID` at the top. Use the same device ID in the Mosquitto ACL. Do not commit personal Wi-Fi credentials.
5. Select the correct ESP32 board/serial port and upload.
6. Open Serial Monitor at 115200 baud. Confirm Wi-Fi and broker connectivity; the status LED is steady when MQTT is connected and blinks while disconnected.

The starter sketch uses plain MQTT on port 1883 for a trusted local lab network. For deployment beyond a trusted LAN, set `MQTT_USE_TLS=true`, use port 8883, and replace the `MQTT_CA_CERT` placeholder with the broker CA certificate. The sketch uses certificate validation; do not use an insecure TLS bypass.

## 4. Enroll students and scan

1. Open the kiosk dashboard and enter the configured `PRISM_KIOSK_ENROLLMENT_TOKEN` in the admin key field.
2. Enroll the student's RFID UID, student code and display name. UID values are normalized to uppercase.
3. Tap the enrolled card on the ESP32. The backend replies with a welcome command.
4. Press the button. The backend captures one frame from the configured camera index, performs OCR in memory and queues the existing P.R.I.S.M check.
5. The device receives a progress/result notification; the dashboard shows scan history and the report details.

No student manuscript image is written to disk by the OCR code. The SQLite database stores student/device metadata, OCR confidence/character count, scan status and the matching review result (the full extracted manuscript text and parser offsets are deliberately not duplicated in the result JSON). Scan/result/event rows older than `PRISM_KIOSK_RETENTION_DAYS` (default 30) are purged when the backend starts; student and device registrations are retained until administratively removed. Configure filesystem encryption, access control, retention and backups appropriate to your institution. The original P.R.I.S.M job store remains in-memory/TTL-based unless its separate Postgres configuration is enabled.

## 5. Test without hardware

Install the backend requirements (including `paho-mqtt`) and run a local Mosquitto broker. In another terminal:

```powershell
python tools/kiosk_simulator.py --host 127.0.0.1 --device kiosk-sim-01 --card A1B2C3D4
```

Type `r` to simulate an RFID tap, `b` to simulate the scan button, `h` for heartbeat and `q` to quit. Enroll `A1B2C3D4` in the dashboard first. The simulator exercises the MQTT event path, not the physical camera or OCR hardware.

## API surface

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/kiosk/status` | MQTT/OCR status and devices |
| POST | `/api/kiosk/students` | Enroll RFID card; requires `X-Kiosk-Admin-Key` |
| POST | `/api/kiosk/devices/{device_id}/capture` | Capture camera frame for pending RFID student |
| POST | `/api/kiosk/scans/image` | OCR image upload; requires admin key |
| POST | `/api/kiosk/scans/pdf` | Text-based PDF/TXT/MD upload; requires admin key |
| GET | `/api/kiosk/scans` | Recent scans; requires admin key |
| GET | `/api/kiosk/scans/{scan_id}` | Scan details/result; requires admin key |

## Limitations and safety

- OCR can misread handwriting, low-resolution photos, skewed pages, tables and non-English text. The default language is English (`eng`). Install trained language packs and explicitly configure supported languages before claiming multilingual OCR support.
- OCR confidence is a quality hint, not a probability that the extracted text is correct. Review extracted text before relying on a match report.
- A matching result is an originality screening aid. Similarity is not proof of plagiarism or misconduct; every flagged passage requires human review.
- The camera index is configured on the backend host. Multiple kiosks need separate host-side capture workers/camera routing; this starter assumes one attached camera.
- RFID UIDs can be cloned and are not cryptographic authentication. For high-assurance identity, add a campus identity-provider check or secure-card challenge/response; do not treat the UID alone as proof of identity.
- The ESP32 firmware is a reference implementation. Actual wiring, RFID reader variants, Wi-Fi quality, broker ACLs, TLS and camera compatibility must be tested on the target hardware.
- The default kiosk integration is **disabled** to preserve the original web app's deployment behaviour. Enable it explicitly with `PRISM_KIOSK_ENABLED=true`.
