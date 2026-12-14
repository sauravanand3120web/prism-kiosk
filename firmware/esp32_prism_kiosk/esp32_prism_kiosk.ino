/*
 * PRISM Kiosk - ESP32 + MFRC522 RFID + push button + status LED
 * Hardware: ESP32 DevKit, RC522 (3.3V only), momentary button, LED + 220R.
 * MQTT transports identity events only; the manuscript is captured by the host camera.
 * Configure Wi-Fi/MQTT credentials below or via a private secrets header.
 */
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <SPI.h>
#include <MFRC522.h>
#include <ArduinoJson.h>
#include <time.h>
#include <string.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define WIFI_SSID       "CHANGE_ME"
#define WIFI_PASSWORD   "CHANGE_ME"
#define MQTT_HOST       "192.168.1.10"  // broker reachable by ESP32
#define MQTT_PORT       1883
#define MQTT_USERNAME   ""  // unique per-device broker user
#define MQTT_PASSWORD   ""
#define MQTT_USE_TLS    false
// For TLS, paste the broker CA certificate below and set MQTT_USE_TLS=true, MQTT_PORT=8883.
static const char MQTT_CA_CERT[] PROGMEM = "-----BEGIN CERTIFICATE-----\nPASTE_CA_CERTIFICATE_HERE\n-----END CERTIFICATE-----\n";
#define DEVICE_ID       "kiosk-01"
#define FIRMWARE_VERSION "1.0.0"
#define NTP_SERVER_1 "pool.ntp.org"
#define NTP_SERVER_2 "time.google.com"

// RC522 SPI pins for common ESP32 DevKit wiring
#define RFID_SS_PIN  5
#define RFID_RST_PIN 4
#define BUTTON_PIN   27  // button to GND; INPUT_PULLUP
#define LED_PIN      2
#define USE_OLED     true
#define OLED_SDA_PIN 21
#define OLED_SCL_PIN 22

WiFiClient wifiClient;
WiFiClientSecure tlsClient;
PubSubClient mqtt(wifiClient);
MFRC522 rfid(RFID_SS_PIN, RFID_RST_PIN);
Adafruit_SSD1306 display(128, 64, &Wire, -1);
bool oledReady = false;
String topic(const char *suffix) { return String("prism/device/") + DEVICE_ID + "/" + suffix; }
uint32_t unixTimestamp() { time_t now; time(&now); return now > 1700000000 ? (uint32_t)now : 0; }
unsigned long lastHeartbeat = 0;
unsigned long lastWifiAttempt = 0;
String screenMessage = "PRISM Kiosk Ready";

void publishJson(const String &suffix, JsonDocument &doc, bool retained=false) {
  if (!mqtt.connected()) return;
  char payload[384];
  size_t n = serializeJson(doc, payload, sizeof(payload));
  mqtt.publish(topic(suffix).c_str(), payload, retained);
}
void publishStatus() {
  StaticJsonDocument<192> doc;
  doc["device_id"] = DEVICE_ID; doc["online"] = true;
  doc["firmware_version"] = FIRMWARE_VERSION; doc["rssi"] = WiFi.RSSI();
  doc["ts"] = unixTimestamp(); doc["uptime_ms"] = millis(); publishJson("status", doc, true);
}
void publishEvent(const char *suffix, const char *key, const String &value) {
  StaticJsonDocument<192> doc; doc[key] = value; doc["device_id"] = DEVICE_ID;
  doc["ts"] = unixTimestamp(); doc["uptime_ms"] = millis(); publishJson(suffix, doc);
}
void showMessage(const String &message) {
  screenMessage = message; Serial.println("DISPLAY: " + message);
  if (oledReady) { display.clearDisplay(); display.setTextSize(1); display.setTextColor(SSD1306_WHITE); display.setCursor(0, 0); display.println(message); display.display(); }
}
void mqttCallback(char *rawTopic, byte *rawPayload, unsigned int length) {
  StaticJsonDocument<384> doc;
  if (deserializeJson(doc, rawPayload, length)) return;
  String incomingTopic(rawTopic);
  const char *action = doc["action"] | "";
  if (incomingTopic.endsWith("/progress")) { showMessage(String((const char*)(doc["message"] | "Working..."))); return; }
  if (incomingTopic.endsWith("/result")) { showMessage(String("Review: ") + (const char*)(doc["label"] | "Result ready")); return; }
  if (!strcmp(action, "show_message")) showMessage(String((const char*)(doc["message"] | "PRISM")));
  else if (!strcmp(action, "show_error")) showMessage(String("Error: ") + (const char*)(doc["message"] | "Unknown"));
  else if (!strcmp(action, "show_result")) showMessage(String((const char*)(doc["message"] | "Result ready")));
  StaticJsonDocument<192> ack; ack["command_id"] = doc["command_id"] | "";
  ack["ok"] = true; ack["message"] = "command received"; ack["ts"] = unixTimestamp();
  publishJson("ack", ack);
}
void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  if (millis() - lastWifiAttempt < 10000) return;
  lastWifiAttempt = millis(); WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}
void connectMqtt() {
  if (mqtt.connected() || WiFi.status() != WL_CONNECTED) return;
  String clientId = String(DEVICE_ID) + "-" + String((uint32_t)ESP.getEfuseMac(), HEX);
  String willPayload = String("{\"device_id\":\"") + DEVICE_ID +
      "\",\"online\":false,\"firmware_version\":\"" + FIRMWARE_VERSION + "\"}";
  bool connected = (strlen(MQTT_USERNAME) > 0)
      ? mqtt.connect(clientId.c_str(), MQTT_USERNAME, MQTT_PASSWORD,
                     topic("status").c_str(), 1, true, willPayload.c_str())
      : mqtt.connect(clientId.c_str(), nullptr, nullptr,
                     topic("status").c_str(), 1, true, willPayload.c_str());
  if (connected) {
    mqtt.subscribe(topic("command").c_str(), 1);
    mqtt.subscribe(topic("progress").c_str(), 1);
    mqtt.subscribe(topic("result").c_str(), 1); publishStatus();
  }
}
void setup() {
  Serial.begin(115200); pinMode(BUTTON_PIN, INPUT_PULLUP); pinMode(LED_PIN, OUTPUT);
  configTime(0, 0, NTP_SERVER_1, NTP_SERVER_2);
  SPI.begin(); rfid.PCD_Init();
  if (USE_OLED) { Wire.begin(OLED_SDA_PIN, OLED_SCL_PIN); oledReady = display.begin(SSD1306_SWITCHCAPVCC, 0x3C); if (!oledReady) Serial.println("OLED not detected; using Serial Monitor"); }
  if (MQTT_USE_TLS) { tlsClient.setCACert(MQTT_CA_CERT); mqtt.setClient(tlsClient); }
  mqtt.setServer(MQTT_HOST, MQTT_PORT); mqtt.setCallback(mqttCallback);
  mqtt.setBufferSize(512); connectWifi(); showMessage("Tap student RFID card");
}
void loop() {
  connectWifi(); if (!mqtt.connected()) connectMqtt(); mqtt.loop();
  digitalWrite(LED_PIN, mqtt.connected() ? HIGH : (millis()/500)%2);
  if (millis() - lastHeartbeat > 30000 && mqtt.connected()) {
    lastHeartbeat = millis(); StaticJsonDocument<160> doc;
    doc["device_id"] = DEVICE_ID; doc["uptime_s"] = millis()/1000;
    doc["free_heap"] = ESP.getFreeHeap(); doc["firmware_version"] = FIRMWARE_VERSION;
    doc["ts"] = unixTimestamp(); doc["uptime_ms"] = millis(); publishJson("heartbeat", doc);
  }
  if (rfid.PICC_IsNewCardPresent() && rfid.PICC_ReadCardSerial()) {
    String uid; for (byte i=0; i<rfid.uid.size; i++) { if (rfid.uid.uidByte[i] < 0x10) uid += "0"; uid += String(rfid.uid.uidByte[i], HEX); }
    uid.toUpperCase(); StaticJsonDocument<160> doc; doc["device_id"] = DEVICE_ID;
    doc["card_uid"] = uid; doc["ts"] = unixTimestamp(); doc["uptime_ms"] = millis(); publishJson("rfid", doc);
    showMessage("Card read. Press scan"); rfid.PICC_HaltA(); rfid.PCD_StopCrypto1(); delay(700);
  }
  static bool wasPressed = false; bool pressed = digitalRead(BUTTON_PIN) == LOW;
  if (pressed && !wasPressed) { publishEvent("button", "action", "start_scan"); showMessage("Capturing page..."); }
  wasPressed = pressed; delay(10);
}
