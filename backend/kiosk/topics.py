"""Canonical MQTT topic names and payload contracts for PRISM Kiosk."""
import re
_SAFE = re.compile(r"^[A-Za-z0-9_-]{1,48}$")
_ALLOWED = {"status", "heartbeat", "rfid", "button", "ack", "event", "command", "progress", "result"}
def device_topic(device_id: str, suffix: str) -> str:
    if not isinstance(device_id, str) or not _SAFE.fullmatch(device_id):
        raise ValueError("Invalid device id")
    if suffix not in _ALLOWED:
        raise ValueError("Invalid topic suffix")
    return f"prism/device/{device_id}/{suffix}"

TOPIC_SUFFIXES = {
    "status": "ESP32 -> broker -> backend; {device_id, online, firmware_version, rssi, ts}",
    "heartbeat": "ESP32 -> broker -> backend; {device_id, uptime_s, free_heap, ts}",
    "rfid": "ESP32 -> broker -> backend; {device_id, card_uid, ts}",
    "button": "ESP32 -> broker -> backend; {device_id, action: start_scan, ts}",
    "command": "backend -> broker -> ESP32; {command_id, action, message, ts}",
    "progress": "backend -> broker -> ESP32; {scan_id, stage, percent, message}",
    "result": "backend -> broker -> ESP32; {scan_id, band, label, similarity_pct, needs_review}",
    "ack": "ESP32 -> broker -> backend; {command_id, ok, message, ts}",
    "event": "ESP32 -> broker -> backend; {event, message, ts}",
}
