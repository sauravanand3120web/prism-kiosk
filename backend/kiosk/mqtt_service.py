"""MQTT bridge. Import-safe when paho-mqtt is not installed."""
from __future__ import annotations
import json, logging
from .topics import device_topic
log = logging.getLogger(__name__)

class MQTTBridge:
    def __init__(self, host, port, username, password, client_id, event_handler,
                 keepalive=30, tls=False):
        self.host, self.port = host, int(port)
        self.username, self.password = username, password
        self.client_id, self.event_handler = client_id, event_handler
        self.keepalive, self.tls = keepalive, tls
        self.client = None
        self.connected = False

    def start(self):
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            log.warning("paho-mqtt is not installed; MQTT integration is disabled")
            return False
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.client_id)
        except (AttributeError, TypeError):
            client = mqtt.Client(client_id=self.client_id)
        if self.username:
            client.username_pw_set(self.username, self.password or None)
        if self.tls:
            client.tls_set()
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        self.client = client
        try:
            client.connect_async(self.host, self.port, self.keepalive)
            client.loop_start()
            return True
        except Exception:
            log.exception("Unable to start MQTT connection")
            return False

    def stop(self):
        if self.client:
            try:
                self.client.loop_stop()
                self.client.disconnect()
            except Exception:
                log.exception("MQTT shutdown error")

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        code = getattr(reason_code, "value", reason_code)
        self.connected = int(code) == 0
        if self.connected:
            client.subscribe("prism/device/+/status", qos=1)
            client.subscribe("prism/device/+/heartbeat", qos=0)
            client.subscribe("prism/device/+/rfid", qos=1)
            client.subscribe("prism/device/+/button", qos=1)
            client.subscribe("prism/device/+/ack", qos=1)
            client.subscribe("prism/device/+/event", qos=1)
            log.info("Connected to MQTT broker %s:%s", self.host, self.port)

    def _on_disconnect(self, client, userdata, disconnect_flags=None, reason_code=None, properties=None):
        self.connected = False
        log.warning("MQTT disconnected; client loop will attempt reconnect")

    def _on_message(self, client, userdata, message):
        try:
            payload = json.loads(message.payload.decode("utf-8"))
            parts = message.topic.split("/")
            if len(parts) != 4 or parts[0:2] != ["prism", "device"]:
                return
            device_id, event_type = parts[2], parts[3]
            if isinstance(payload, dict):
                self.event_handler(device_id, event_type, payload)
        except Exception:
            log.exception("Invalid MQTT message on %s", message.topic)

    def publish(self, device_id: str, suffix: str, payload: dict, qos=1, retain=False):
        if not self.client or not self.connected:
            return False
        try:
            info = self.client.publish(device_topic(device_id, suffix),
                                       json.dumps(payload, ensure_ascii=False),
                                       qos=qos, retain=retain)
            return info.rc == 0
        except Exception:
            log.exception("MQTT publish failed")
            return False
