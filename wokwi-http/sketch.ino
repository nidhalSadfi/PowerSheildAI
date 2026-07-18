/* ============================================================================
 * PowerShield AI  —  Wokwi ESP32  ->  HTTP telemetry to a LAN backend
 * ----------------------------------------------------------------------------
 * Simulated retrofit monitor on REFRIGERATION COMPRESSOR B. Every 2 seconds it
 * POSTs a telemetry JSON to the teammate's FastAPI backend on the local network.
 *
 *   ESP32 (Wokwi) --(Wokwi Private IoT Gateway)--> http://10.24.1.163:8000
 *
 * IMPORTANT: run this with the Wokwi *VS Code* extension while the Wokwi Private
 * IoT Gateway (wokwigw) is running on this PC. The browser version (wokwi.com)
 * routes traffic through Wokwi's cloud and CANNOT reach a private LAN address.
 *
 * Fixed contract (do not rename / add fields; machine_id stays "compressor-b"):
 *   { "machine_id","source","voltage_v","current_a","motor_temperature_c",
 *     "bearing_vibration_mm_s","cooling_pressure_bar" }
 *
 * Two potentiometers let you drive a live "bearing degradation" demo:
 *   POT on GPIO34 -> bearing_vibration_mm_s   (1.8  -> 10  mm/s)
 *   POT on GPIO35 -> motor_temperature_c      (50   -> 95  degC)
 * Turn them up to push those values out of the normal band.
 * ==========================================================================*/

#include <WiFi.h>
#include <HTTPClient.h>

// ---- Wi-Fi (Wokwi) ---------------------------------------------------------
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";                 // open network, no password

// ---- Backend endpoint (fixed contract) -------------------------------------
const char* TELEMETRY_URL = "http://10.24.1.163:8000/api/telemetry";

// ---- Pins ------------------------------------------------------------------
#define PIN_POT_VIB   34    // bearing vibration  (ADC1, input-only)
#define PIN_POT_TEMP  35    // motor temperature  (ADC1, input-only)

// ---- Timing ----------------------------------------------------------------
const unsigned long POST_INTERVAL_MS = 2000;   // one POST every 2 s
unsigned long lastPost = 0;

// uniform random float in [lo, hi]
static float randf(float lo, float hi) {
  return lo + (float)random(0, 10001) / 10000.0f * (hi - lo);
}

// map a 12-bit ADC reading (0..4095) to [outLo, outHi]
static float mapPot(int raw, float outLo, float outHi) {
  if (raw < 0) raw = 0;
  if (raw > 4095) raw = 4095;
  return outLo + ((float)raw / 4095.0f) * (outHi - outLo);
}

static void connectWifi() {
  Serial.printf("[wifi] connecting to %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(200);
    Serial.print(".");
  }
  Serial.printf("\n[wifi] connected, ip=%s\n", WiFi.localIP().toString().c_str());
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== PowerShield | Wokwi HTTP telemetry -> compressor-b ===");
  Serial.printf("[cfg] POST %s every %lu ms\n", TELEMETRY_URL, POST_INTERVAL_MS);

  analogReadResolution(12);                 // 0..4095
  randomSeed(analogRead(PIN_POT_VIB) ^ micros());

  pinMode(PIN_POT_VIB, INPUT);
  pinMode(PIN_POT_TEMP, INPUT);

  connectWifi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWifi();

  if (millis() - lastPost < POST_INTERVAL_MS) return;
  lastPost = millis();

  // --- electrical values: small random noise around the normal band --------
  float voltage  = randf(390.0f, 410.0f);   // 390-410 V
  float current  = randf(38.0f, 44.0f);     // 38-44 A
  float pressure = randf(7.8f, 8.2f);       // 7.8-8.2 bar

  // --- mechanical values: driven by the potentiometers (+ tiny noise) ------
  // pot at minimum => low end of normal (1.8 mm/s, 50 C); turn up to degrade.
  float vibration   = mapPot(analogRead(PIN_POT_VIB),  1.8f, 10.0f) + randf(-0.03f, 0.03f);
  float temperature = mapPot(analogRead(PIN_POT_TEMP), 50.0f, 95.0f) + randf(-0.15f, 0.15f);

  // --- build the exact JSON body (field names/units are a fixed contract) --
  char body[256];
  snprintf(body, sizeof(body),
    "{\"machine_id\":\"compressor-b\",\"source\":\"WOKWI\","
    "\"voltage_v\":%.1f,\"current_a\":%.1f,\"motor_temperature_c\":%.1f,"
    "\"bearing_vibration_mm_s\":%.2f,\"cooling_pressure_bar\":%.2f}",
    voltage, current, temperature, vibration, pressure);

  // --- POST it -------------------------------------------------------------
  HTTPClient http;
  http.setConnectTimeout(3000);             // don't stall the loop if unreachable
  http.setTimeout(3000);
  http.begin(TELEMETRY_URL);
  http.addHeader("Content-Type", "application/json");

  int code = http.POST((uint8_t*)body, strlen(body));

  if (code == 201) {
    Serial.printf("[201] accepted   %s\n", body);
  } else if (code == 422) {
    // structured validation error -> print the response body so you can see it
    Serial.printf("[422] validation error body: %s\n", http.getString().c_str());
  } else if (code > 0) {
    Serial.printf("[%d] unexpected   %s\n", code, http.getString().c_str());
  } else {
    // negative == transport error (no connection). Check gateway + backend.
    Serial.printf("[err] POST failed: %s  (is wokwigw running and can this PC reach the backend?)\n",
                  http.errorToString(code).c_str());
  }

  http.end();
}
