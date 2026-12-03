/*
 * FORTRESS vibration sensor node — ESP32 + SW-420 vibration sensor
 * ---------------------------------------------------------------
 * Sends vibration readings to the FORTRESS controller's /vibration
 * endpoint over Wi-Fi. When the controller sees a high level it runs the
 * full intrusion response (data backup + Recycle Bin + red HUD alert).
 *
 * WIRING (SW-420 vibration sensor module -> ESP32)
 *   SW-420 VCC  -> ESP32 3V3
 *   SW-420 GND  -> ESP32 GND
 *   SW-420 DO   -> ESP32 GPIO 27   (digital: HIGH/LOW, set point by the pot)
 *   SW-420 AO   -> ESP32 GPIO 34   (analog, optional; 34 is input-only ADC)
 *   (A piezo disc instead of SW-420: wire it across AO/GND with a 1M resistor.)
 *
 * SETUP
 *   1. Arduino IDE -> Boards Manager -> install "esp32".
 *   2. Set WIFI_SSID / WIFI_PASS and CONTROLLER_IP (the laptop's Wi-Fi IP,
 *      the same IP you open on the phone, e.g. 192.168.1.50).
 *   3. Tune the blue pot on the SW-420 so DO only goes HIGH on a real knock.
 *   4. Flash. Open Serial Monitor at 115200 to watch readings.
 *
 * The controller decides what counts as a threat (VIBRATION_THRESHOLD there),
 * so this node just reports honestly.
 */

#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_SSID    = "YOUR_WIFI_NAME";
const char* WIFI_PASS    = "YOUR_WIFI_PASSWORD";
const char* CONTROLLER_IP = "192.168.1.50";   // laptop's Wi-Fi IP
const int   CONTROLLER_PORT = 5001;

const int PIN_DO = 27;   // SW-420 digital out
const int PIN_AO = 34;   // SW-420 analog out (input-only ADC pin)

// How often to report. On a digital knock we report immediately; otherwise
// we send a heartbeat so the HUD's tamper meter stays live.
const unsigned long HEARTBEAT_MS = 1000;
unsigned long lastSend = 0;

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(400);
    Serial.print(".");
  }
  Serial.printf("\nConnected. IP: %s\n", WiFi.localIP().toString().c_str());
}

void postVibration(int level, bool triggered) {
  if (WiFi.status() != WL_CONNECTED) { connectWiFi(); return; }
  HTTPClient http;
  String url = String("http://") + CONTROLLER_IP + ":" + CONTROLLER_PORT + "/vibration";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  String body = String("{\"level\":") + level +
                ",\"triggered\":" + (triggered ? "true" : "false") + "}";
  int code = http.POST(body);
  if (code > 0) {
    Serial.printf("POST /vibration level=%d trig=%d -> HTTP %d\n", level, triggered, code);
  } else {
    Serial.printf("POST failed: %s\n", http.errorToString(code).c_str());
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_DO, INPUT);
  analogReadResolution(12);            // 0..4095
  connectWiFi();
  Serial.println("FORTRESS vibration node ready.");
}

void loop() {
  bool knock = digitalRead(PIN_DO) == HIGH;
  int raw = analogRead(PIN_AO);        // 0..4095
  int level = map(raw, 0, 4095, 0, 1023);   // report on the familiar 0..1023 scale

  if (knock) {
    // Immediate report on a digital trigger.
    postVibration(level, true);
    delay(150);                        // brief debounce
    return;
  }

  if (millis() - lastSend >= HEARTBEAT_MS) {
    lastSend = millis();
    postVibration(level, false);
  }
  delay(20);
}
