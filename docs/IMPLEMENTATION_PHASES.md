# PRISM Kiosk implementation phases

| Phase | Scope | Delivered | Verification status |
|---|---|---|---|
| 1 — Source audit and architecture | Inspect the existing P.R.I.S.M. pipeline, identify safe integration points and preserve original matching behaviour | Kiosk adapter reuses `worker.CheckRunner`; original web checker remains separate and kiosk mode defaults off | Source/API integration reviewed; original backend suite remains green |
| 2 — Backend and data layer | RFID enrollment, SQLite records, OCR intake, API endpoints, MQTT bridge | `backend/kiosk/`, `backend/app/settings.py`, `backend/app/factory.py`, admin-key-protected endpoints, retention policy | Unit/API tests pass; real broker not available in test environment |
| 3 — IoT hardware and messaging | ESP32 firmware, RFID/button, device feedback, MQTT topics and no-hardware simulation | `firmware/esp32_prism_kiosk/`, `mosquitto/`, `tools/kiosk_simulator.py`, `docs/MQTT_TOPICS.md` | Firmware source reviewed; not compiled/flashed; simulator syntax checked but live MQTT not run |
| 4 — Kiosk user interface | Student enrollment, manual intake, scan status/history and result detail | `frontend/kiosk.html`, `frontend/js/kiosk.js`, `frontend/css/kiosk.css` | JavaScript syntax check passes; browser/hardware interaction not tested end-to-end |
| 5 — Validation, documentation and packaging | Tests, setup/wiring guide, limitations, GitHub-ready archive | Kiosk tests, `docs/PRISM_KIOSK_SETUP.md`, `docs/KIOSK_TEST_REPORT.md`, this phase record | Full backend pytest suite and generated-image OCR tests pass; physical device/broker/camera validation remains outstanding |

**Completion boundary:** the software source package is ready for review and GitHub upload. It is not a certified working hardware build until the owner flashes the ESP32, provisions Mosquitto credentials/ACLs, connects the RC522/OLED/button/webcam, and completes the hardware checks in `KIOSK_TEST_REPORT.md`.
