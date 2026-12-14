# PRISM Kiosk MQTT contract

All messages are UTF-8 JSON objects. Device IDs may contain letters, digits, `_` and `-`; slash and MQTT wildcards are forbidden. Broker authentication is mandatory (`allow_anonymous false`). Use unique credentials per ESP32 in a deployed installation and restrict ACLs to that device's topics.

| Topic | Direction | QoS | Payload |
|---|---|---:|---|
| `prism/device/{id}/status` | ESP32 → backend | 1 | `{"device_id":"kiosk-01","online":true,"firmware_version":"0.1.0","rssi":-58,"ts":1730000000}` |
| `prism/device/{id}/heartbeat` | ESP32 → backend | 0 | `{"device_id":"kiosk-01","uptime_s":120,"free_heap":180000,"ts":1730000000}` |
| `prism/device/{id}/rfid` | ESP32 → backend | 1 | `{"device_id":"kiosk-01","card_uid":"A1B2C3D4","ts":1730000000}` |
| `prism/device/{id}/button` | ESP32 → backend | 1 | `{"device_id":"kiosk-01","action":"start_scan","ts":1730000000}` |
| `prism/device/{id}/command` | backend → ESP32 | 1 | `{"command_id":"uuid","action":"show_message","message":"Tap card"}` |
| `prism/device/{id}/progress` | backend → ESP32 | 1 | `{"scan_id":"uuid","stage":"matching","percent":45,"message":"Checking sources"}` |
| `prism/device/{id}/result` | backend → ESP32 | 1 | `{"scan_id":"uuid","band":"look","label":"Worth a look","similarity_pct":23.4,"needs_review":true}` |
| `prism/device/{id}/ack` | ESP32 → backend | 1 | `{"command_id":"uuid","ok":true,"message":"Displayed"}` |
| `prism/device/{id}/event` | ESP32 → backend | 1 | `{"event":"button_debounce","message":"physical scan requested","ts":1730000000}` |

The `ts` fields are Unix seconds (UTC); the ESP32 requests NTP time from `pool.ntp.org` / `time.google.com` and sends `0` until time is synchronized. `uptime_ms` is a separate monotonic device counter. The ESP32 should publish a retained `status` message on connect and heartbeat periodically. Never include student names, assignment text, passwords or report contents in MQTT payloads. Only the backend maps RFID UIDs to student records.
