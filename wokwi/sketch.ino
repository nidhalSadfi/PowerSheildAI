/* ============================================================================
 * PowerShield AI  —  ESP32 Retrofit Monitoring Node   (Wokwi simulation)
 * ----------------------------------------------------------------------------
 * Simulated device:  a retrofit monitoring box bolted onto REFRIGERATION
 *                     COMPRESSOR B in a food / pharmaceutical cold-storage
 *                     factory.
 *
 * It reads virtual sensors, runs a scenario state-machine (so the whole demo
 * story can be produced with two buttons), converts everything to realistic
 * industrial units, drives 3 status LEDs, and publishes a telemetry JSON
 * message over MQTT every 2 seconds.
 *
 *   Wokwi ESP32 -> MQTT broker -> FastAPI subscriber -> Database + AI
 *
 * Telemetry topic :  powershield/factory-1/compressor-b/telemetry
 * Status topic    :  powershield/factory-1/compressor-b/status
 * Power events    :  powershield/factory-1/power/events
 * Command topic   :  powershield/factory-1/compressor-b/cmd   (optional inbound)
 *
 * Sensor mapping (per the To-Do list):
 *   Motor temperature   -> DHT22            (live nudge on the simulated value)
 *   Bearing vibration   -> MPU6050          (live nudge on the simulated value)
 *   Supply voltage      -> Potentiometer 1  (manual trim)
 *   Motor current       -> Potentiometer 2  (manual trim)
 *   Cooling pressure    -> Potentiometer 3  (manual trim)
 *   Normal/degradation  -> MODE  push button
 *   Outage / restore    -> POWER push button
 *   Local status        -> Green / Yellow / Red LEDs
 * ==========================================================================*/

#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <DHT.h>

// ---------------------------------------------------------------- identity ---
#define DEVICE_ID   "esp32-compressor-b"
#define FACTORY_ID  "factory-1"
#define MACHINE_ID  "compressor-b"

// ------------------------------------------------------------------- Wi-Fi ---
const char* WIFI_SSID = "Wokwi-GUEST";   // Wokwi's built-in internet gateway
const char* WIFI_PASS = "";              // open network

// -------------------------------------------------------------------- MQTT ---
// Public test broker. Reachable from the Wokwi-GUEST network. For production
// swap in your own broker + credentials (never hard-code real secrets here).
const char*    MQTT_HOST = "broker.hivemq.com";
const uint16_t MQTT_PORT = 1883;

const char* TOPIC_TELEMETRY = "powershield/factory-1/compressor-b/telemetry";
const char* TOPIC_STATUS    = "powershield/factory-1/compressor-b/status";
const char* TOPIC_POWER     = "powershield/factory-1/power/events";
const char* TOPIC_CMD       = "powershield/factory-1/compressor-b/cmd";

// -------------------------------------------------------------------- pins ---
#define PIN_DHT        15
#define PIN_SDA        21
#define PIN_SCL        22
#define PIN_POT_V      34    // supply voltage trim  (ADC1, input-only)
#define PIN_POT_I      35    // motor current trim   (ADC1, input-only)
#define PIN_POT_P      32    // cooling pressure trim
#define PIN_LED_G      25
#define PIN_LED_Y      26
#define PIN_LED_R      27
#define PIN_BTN_MODE   18    // NORMAL -> BEARING_DEGRADATION -> UNDERVOLTAGE
#define PIN_BTN_POWER  19    // (grid ok) -> OUTAGE -> POWER_RESTORED

#define DHTTYPE DHT22

// ------------------------------------------------------ simulation tuning ---
// Nominal healthy operating point (matches the "normal ranges" in the spec).
const float V_NOM   = 400.0;   // supply voltage      [V]
const float I_NOM   = 41.0;    // motor current       [A]
const float T_NOM   = 54.0;    // motor temperature   [degC]
const float VIB_NOM = 2.1;     // bearing vibration   [mm/s]
const float P_NOM   = 8.0;     // cooling pressure    [bar]

// Progressive bearing-degradation trends (per simulated hour).
const float VIB_TREND = 0.21;  // mm/s per sim-hour
const float T_TREND   = 0.9;   // degC  per sim-hour
const float SEC_PER_SIM_HOUR = 5.0;   // 5 real seconds == 1 simulated hour

// Under-voltage operating point.
const float UV_V      = 320.0; // sagged voltage [V] (below the 340 V limit)
const float UV_I      = 53.0;  // current rises under low voltage [A]
const float UV_TBUMP  = 6.0;   // extra motor heating [degC]
const float BEARING_I = 42.0;  // current in plain bearing-degradation

// Local-status thresholds (on-device "obvious" limits).
const float T_WARN = 70.0,  T_CRIT = 85.0;
const float VIB_WARN = 4.5, VIB_CRIT = 7.0;
const float V_LOW = 340.0,  P_LOW = 6.0;

const unsigned long PUBLISH_MS = 2000;   // one telemetry message every 2 s
const uint16_t      DEBOUNCE   = 40;     // button debounce [ms]

// ----------------------------------------------------------- scenario state --
enum MechState  { MECH_NORMAL = 0, MECH_BEARING = 1, MECH_UNDERVOLT = 2 };
enum PowerState { PWR_NORMAL  = 0, PWR_OUTAGE   = 1, PWR_RESTORED  = 2 };

MechState  mechState  = MECH_NORMAL;
PowerState powerState = PWR_NORMAL;
float degradationHours = 0.0;   // accumulated mechanical wear (persists!)

// --------------------------------------------------------- published values --
float tempC      = T_NOM;   // eased baseline (smoothly follows the target)
float outTemp    = T_NOM;
float outVib     = VIB_NOM;
float outVoltage = V_NOM;
float outCurrent = I_NOM;
float outPress   = P_NOM;
bool  outRunning = true;
char  scenarioStr[24] = "normal";

// ------------------------------------------------------------------ objects --
WiFiClient      espClient;
PubSubClient    mqtt(espClient);
DHT             dht(PIN_DHT, DHTTYPE);
Adafruit_MPU6050 mpu;
bool mpuOk = false;

// potentiometer boot references (auto-zeroed so start position == neutral)
int potRefV = 0, potRefI = 0, potRefP = 0;

unsigned long lastPublishMs = 0;
unsigned long lastSimMs     = 0;
bool          forcePublish  = false;
String        mqttClientId;

// ============================================================================
//  small helpers
// ============================================================================
static inline float clampf(float v, float lo, float hi) {
  return v < lo ? lo : (v > hi ? hi : v);
}

// zero-mean noise in +/- scale
static inline float noisef(float scale) {
  return ((float)random(-1000, 1001) / 1000.0f) * scale;
}

// potentiometer trim relative to its boot position -> +/- span (approx)
static float potTrim(int pin, int ref, float span) {
  int raw = analogRead(pin);
  return ((float)(raw - ref) / 4095.0f) * span;
}

// vibration contribution from the MPU6050 (deviation of |accel| from gravity)
static float readVibrationDeviation() {
  if (!mpuOk) return 0.0f;
  sensors_event_t a, g, t;
  mpu.getEvent(&a, &g, &t);
  float m = sqrtf(a.acceleration.x * a.acceleration.x +
                  a.acceleration.y * a.acceleration.y +
                  a.acceleration.z * a.acceleration.z);
  return fabsf(m - 9.81f);
}

// debounced falling edge (button pressed, INPUT_PULLUP => LOW when pressed)
static bool buttonFell(uint8_t pin, uint8_t idx) {
  static bool     stable[2]  = { HIGH, HIGH };
  static bool     lastRaw[2] = { HIGH, HIGH };
  static uint32_t tLast[2]   = { 0, 0 };
  bool raw = digitalRead(pin);
  if (raw != lastRaw[idx]) { lastRaw[idx] = raw; tLast[idx] = millis(); }
  bool fell = false;
  if ((millis() - tLast[idx]) > DEBOUNCE && raw != stable[idx]) {
    stable[idx] = raw;
    if (raw == LOW) fell = true;
  }
  return fell;
}

// ============================================================================
//  scenario helpers
// ============================================================================
static const char* mechName(MechState s) {
  switch (s) {
    case MECH_BEARING:   return "bearing_degradation";
    case MECH_UNDERVOLT: return "undervoltage";
    default:             return "normal";
  }
}

// The single published "scenario" label. Power events win over the mech state.
static void computeScenarioLabel() {
  if      (powerState == PWR_OUTAGE)   strcpy(scenarioStr, "outage");
  else if (powerState == PWR_RESTORED) strcpy(scenarioStr, "power_restored");
  else                                 strcpy(scenarioStr, mechName(mechState));
}

static const char* localStatus() {
  bool crit = (!outRunning) || outTemp > T_CRIT || outVib > VIB_CRIT;
  bool warn = outRunning && (outTemp > T_WARN || outVib > VIB_WARN ||
                             outVoltage < V_LOW || outPress < P_LOW);
  if (crit) return "red";
  if (warn) return "yellow";
  return "green";
}

static void publishPowerEvent(const char* ev) {
  char buf[192];
  snprintf(buf, sizeof(buf),
           "{\"factory_id\":\"%s\",\"machine_id\":\"%s\",\"event\":\"%s\","
           "\"voltage_v\":%.1f,\"uptime_s\":%lu}",
           FACTORY_ID, MACHINE_ID, ev, outVoltage, millis() / 1000UL);
  mqtt.publish(TOPIC_POWER, buf);
  Serial.printf("[power] %s\n", ev);
}

static void applyCommand(const String& cmd) {
  if      (cmd == "normal")             { mechState = MECH_NORMAL;   powerState = PWR_NORMAL; degradationHours = 0; }
  else if (cmd == "bearing_degradation"){ mechState = MECH_BEARING;  powerState = PWR_NORMAL; }
  else if (cmd == "undervoltage")       { mechState = MECH_UNDERVOLT; powerState = PWR_NORMAL; }
  else if (cmd == "outage")             { powerState = PWR_OUTAGE; }
  else if (cmd == "power_restored")     { powerState = PWR_RESTORED; }
  else if (cmd == "reset")              { mechState = MECH_NORMAL;   powerState = PWR_NORMAL; degradationHours = 0; }
  else return;
  forcePublish = true;
  Serial.printf("[cmd] scenario -> %s\n", cmd.c_str());
}

// ============================================================================
//  buttons
// ============================================================================
static void handleButtons() {
  if (buttonFell(PIN_BTN_MODE, 0)) {
    mechState = (MechState)((mechState + 1) % 3);
    if (mechState == MECH_NORMAL) {            // wrap == clean reset of the demo
      degradationHours = 0;
      powerState = PWR_NORMAL;
      publishPowerEvent("NORMAL");
    } else if (mechState == MECH_UNDERVOLT) {
      publishPowerEvent("UNDERVOLTAGE");
    }
    forcePublish = true;
    Serial.printf("[btn] MODE  -> mech=%s\n", mechName(mechState));
  }

  if (buttonFell(PIN_BTN_POWER, 1)) {
    powerState = (PowerState)((powerState + 1) % 3);
    if      (powerState == PWR_OUTAGE)   publishPowerEvent("OUTAGE");
    else if (powerState == PWR_RESTORED) publishPowerEvent("POWER_RESTORED");
    else                                 publishPowerEvent("NORMAL");
    forcePublish = true;
    Serial.printf("[btn] POWER -> power=%d\n", (int)powerState);
  }
}

// ============================================================================
//  simulation
// ============================================================================
static void updateSimulation() {
  unsigned long now = millis();
  float dt = (now - lastSimMs) / 1000.0f;
  if (dt <= 0) dt = 0.001f;
  lastSimMs = now;

  // ---- accumulate mechanical wear (persists through outage & restore) ----
  bool degrading = (mechState == MECH_BEARING || mechState == MECH_UNDERVOLT);
  if (mechState == MECH_NORMAL) degradationHours = 0.0f;
  if (degrading && powerState != PWR_OUTAGE) {
    degradationHours += dt / SEC_PER_SIM_HOUR;
    degradationHours = clampf(degradationHours, 0.0f, 60.0f);
  }

  // ---- scenario baselines -------------------------------------------------
  float baseV = V_NOM, baseI = I_NOM;
  float baseVib = VIB_NOM + VIB_TREND * degradationHours;   // grows with wear
  float baseT   = T_NOM   + T_TREND   * degradationHours;
  float baseP   = P_NOM   - 0.03f * degradationHours;
  bool  run     = true;

  if (mechState == MECH_UNDERVOLT) { baseV = UV_V; baseI = UV_I; baseT += UV_TBUMP; }
  else if (mechState == MECH_BEARING) { baseI = BEARING_I; }

  if (powerState == PWR_OUTAGE) {
    run = false; baseV = 0; baseI = 0; baseVib = 0; baseP = 5.0;   // motor stopped
  } else if (powerState == PWR_RESTORED) {
    run = true; baseV = V_NOM;   // grid healthy again, but the bearing is still worn
  }

  // ---- temperature eases toward its target (ambient when powered down) ----
  float targetT = run ? baseT : 30.0f;
  float k = clampf(dt / 3.0f, 0.0f, 1.0f);      // ~3 s time constant
  tempC += (targetT - tempC) * k;

  // ---- live sensor + manual-trim contributions ----------------------------
  float dhtT   = dht.readTemperature();                     // NaN-safe below
  float dhtNud = isnan(dhtT) ? 0.0f : (dhtT - 24.0f) * 0.2f; // move DHT to nudge
  float accDev = readVibrationDeviation();                  // move MPU to nudge

  float trimV = run ? potTrim(PIN_POT_V, potRefV, 240.0f) : 0.0f;
  float trimI = run ? potTrim(PIN_POT_I, potRefI, 80.0f)  : 0.0f;
  float trimP = run ? potTrim(PIN_POT_P, potRefP, 8.0f)   : 0.0f;

  // ---- final published values (with a little noise so it looks alive) -----
  outTemp     = clampf(tempC + dhtNud + noisef(0.3f), 20.0f, 95.0f);
  outVib      = clampf(baseVib + accDev * 0.4f + (run ? noisef(0.08f) : 0.0f), 0.0f, 12.0f);
  outVoltage  = run ? clampf(baseV + trimV + noisef(2.0f), 0.0f, 480.0f) : 0.0f;
  outCurrent  = run ? clampf(baseI + trimI + noisef(0.6f), 0.0f, 120.0f) : 0.0f;
  outPress    = clampf(baseP + trimP + noisef(0.05f), 0.0f, 12.0f);
  outRunning  = run;

  computeScenarioLabel();
}

// ============================================================================
//  LEDs  (local equipment status)
// ============================================================================
static void updateLeds(bool linkReady) {
  if (!linkReady) {                       // connection-status indicator: blink Y
    bool on = (millis() / 150) % 2;
    digitalWrite(PIN_LED_G, LOW);
    digitalWrite(PIN_LED_Y, on);
    digitalWrite(PIN_LED_R, LOW);
    return;
  }
  const char* s = localStatus();
  digitalWrite(PIN_LED_G, s[0] == 'g');
  digitalWrite(PIN_LED_Y, s[0] == 'y');
  digitalWrite(PIN_LED_R, s[0] == 'r');
}

// ============================================================================
//  MQTT publish
// ============================================================================
static void publishTelemetry() {
  char buf[352];
  snprintf(buf, sizeof(buf),
    "{\"device_id\":\"%s\",\"factory_id\":\"%s\",\"machine_id\":\"%s\","
    "\"temperature_c\":%.1f,\"vibration_mm_s\":%.2f,\"voltage_v\":%.1f,"
    "\"current_a\":%.1f,\"pressure_bar\":%.2f,\"machine_running\":%s,"
    "\"scenario\":\"%s\"}",
    DEVICE_ID, FACTORY_ID, MACHINE_ID,
    outTemp, outVib, outVoltage, outCurrent, outPress,
    outRunning ? "true" : "false", scenarioStr);

  bool ok = mqtt.publish(TOPIC_TELEMETRY, buf);
  Serial.printf("%s %s\n", ok ? "[tx]" : "[!!]", buf);
}

static void publishStatus() {
  char buf[224];
  snprintf(buf, sizeof(buf),
    "{\"device_id\":\"%s\",\"machine_id\":\"%s\",\"online\":true,"
    "\"local_status\":\"%s\",\"scenario\":\"%s\",\"rssi\":%d}",
    DEVICE_ID, MACHINE_ID, localStatus(), scenarioStr, WiFi.RSSI());
  mqtt.publish(TOPIC_STATUS, buf, true);   // retained
}

// inbound command handler (lets the dashboard / backend drive the scenario)
static void onMqttMessage(char* topic, byte* payload, unsigned int len) {
  String cmd;
  for (unsigned int i = 0; i < len; i++) cmd += (char)payload[i];
  cmd.trim();
  applyCommand(cmd);
}

// ============================================================================
//  connectivity
// ============================================================================
static void connectWifi() {
  Serial.printf("[wifi] connecting to %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    updateLeds(false);          // blink yellow while connecting
    delay(150);
    Serial.print(".");
  }
  Serial.printf("\n[wifi] connected, ip=%s\n", WiFi.localIP().toString().c_str());
}

static bool connectMqtt() {
  if (mqtt.connected()) return true;
  Serial.printf("[mqtt] connecting to %s:%u ... ", MQTT_HOST, MQTT_PORT);
  // last-will: mark the device offline if the connection drops
  char will[128];
  snprintf(will, sizeof(will),
           "{\"device_id\":\"%s\",\"machine_id\":\"%s\",\"online\":false}",
           DEVICE_ID, MACHINE_ID);
  if (mqtt.connect(mqttClientId.c_str(), TOPIC_STATUS, 1, true, will)) {
    Serial.println("connected");
    mqtt.subscribe(TOPIC_CMD);
    publishStatus();
    return true;
  }
  Serial.printf("failed rc=%d\n", mqtt.state());
  return false;
}

// ============================================================================
//  setup / loop
// ============================================================================
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== PowerShield AI  |  ESP32 node: compressor-b ===");

  pinMode(PIN_LED_G, OUTPUT);
  pinMode(PIN_LED_Y, OUTPUT);
  pinMode(PIN_LED_R, OUTPUT);
  pinMode(PIN_BTN_MODE,  INPUT_PULLUP);
  pinMode(PIN_BTN_POWER, INPUT_PULLUP);

  analogReadResolution(12);           // 0..4095
  dht.begin();

  Wire.begin(PIN_SDA, PIN_SCL);
  mpuOk = mpu.begin();
  if (mpuOk) {
    mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
    mpu.setGyroRange(MPU6050_RANGE_500_DEG);
    mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
    Serial.println("[mpu] MPU6050 ready");
  } else {
    Serial.println("[mpu] MPU6050 not found - vibration uses simulated value only");
  }

  // auto-zero the potentiometers so their start position is "neutral"
  potRefV = analogRead(PIN_POT_V);
  potRefI = analogRead(PIN_POT_I);
  potRefP = analogRead(PIN_POT_P);

  mqttClientId  = "powershield-compb-";
  mqttClientId += String((uint32_t)(ESP.getEfuseMac() & 0xFFFFFF), HEX);

  connectWifi();
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setKeepAlive(30);
  mqtt.setCallback(onMqttMessage);
  connectMqtt();

  lastSimMs = millis();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWifi();

  bool link = mqtt.connected();
  if (!link) {
    static unsigned long lastTry = 0;
    if (millis() - lastTry > 2000) { lastTry = millis(); link = connectMqtt(); }
  }
  mqtt.loop();

  handleButtons();
  updateSimulation();
  updateLeds(link);

  unsigned long now = millis();
  if (link && (forcePublish || now - lastPublishMs >= PUBLISH_MS)) {
    lastPublishMs = now;
    forcePublish  = false;
    publishTelemetry();
    publishStatus();
  }

  delay(20);
}
