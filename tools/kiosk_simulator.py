#!/usr/bin/env python3
"""Simulate a PRISM ESP32 kiosk over MQTT; useful without physical hardware."""
from __future__ import annotations
import argparse, json, signal, sys, time
try:
    import paho.mqtt.client as mqtt
except ImportError:
    raise SystemExit("Install MQTT client: pip install paho-mqtt")

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--host", default="127.0.0.1"); p.add_argument("--port", type=int, default=1883)
p.add_argument("--device", default="kiosk-sim-01"); p.add_argument("--username", default=""); p.add_argument("--password", default="")
p.add_argument("--card", default="A1B2C3D4", help="RFID UID to simulate")
a = p.parse_args(); root = f"prism/device/{a.device}/"
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{a.device}-sim")
if a.username: client.username_pw_set(a.username, a.password or None)
def pub(suffix, payload, qos=1):
    payload.setdefault("device_id", a.device); payload.setdefault("ts", int(time.time()))
    client.publish(root+suffix, json.dumps(payload), qos=qos)
def on_connect(c, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print(f"Connected to {a.host}:{a.port}; device={a.device}")
        c.subscribe(root+"command", qos=1); c.subscribe(root+"progress", qos=1); c.subscribe(root+"result", qos=1)
        pub("status", {"online": True, "firmware_version": "simulator-1.0", "rssi": -42}, 1)
def on_message(c, userdata, msg):
    try: data=json.loads(msg.payload.decode())
    except Exception: return
    print("BACKEND COMMAND:", data)
    if data.get("action") in ("show_message", "show_error", "show_result"):
        pub("ack", {"command_id": data.get("command_id", ""), "ok": True, "message": "simulated display updated"})
client.on_connect=on_connect; client.on_message=on_message
client.connect(a.host,a.port,30); client.loop_start()
try:
    print("Commands: r = tap RFID, b = press scan button, h = heartbeat, q = quit")
    while True:
        cmd=input("> ").strip().lower()
        if cmd == "r": pub("rfid", {"card_uid": a.card}); print("RFID event sent")
        elif cmd == "b": pub("button", {"action":"start_scan"}); print("Button event sent")
        elif cmd == "h": pub("heartbeat", {"uptime_s":int(time.monotonic()),"free_heap":50000,"firmware_version":"simulator-1.0"},0)
        elif cmd == "q": break
        else: print("Use r, b, h, or q")
except (EOFError, KeyboardInterrupt): pass
finally:
    pub("status", {"online":False,"firmware_version":"simulator-1.0"}); client.loop_stop(); client.disconnect()
