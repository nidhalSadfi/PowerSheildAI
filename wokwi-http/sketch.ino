/* ============================================================================
 * PowerShield AI  —  Wokwi ESP32 telemetry node
 * ----------------------------------------------------------------------------
 * Retrofit monitoring node for  factory-1 / compressor-b  (device esp32-
 * compressor-b). Hybrid design:
 *   - Compressor B is the RICH node: 7 operator-selectable scenarios (buttons /
 *     serial), 3 live pots, 4 status LEDs, smooth value ramps.
 *   - The other 5 factory machines are emitted as simple BACKGROUND telemetry
 *     every cycle so the backend's factory-wide recovery/generator demo stays
 *     live.
 *
 *   ESP32 (Wokwi) --(Wokwi Private IoT Gateway)--> POST /api/telemetry
 *
 * RUN WITH: the Wokwi *VS Code* extension + Wokwi Private IoT Gateway (wokwigw).
 * The browser (wokwi.com) cannot reach a private LAN address.
 *
 * TELEMETRY CONTRACT (verified against the live backend TelemetryIn schema):
 *   required : machine_id, voltage_v, current_a
 *   optional : source(enum MOCK|WOKWI|REAL), scenario, generator_on, timestamp,
 *              motor_temperature_c, bearing_vibration_mm_s, cooling_pressure_bar
 *   NOTE: the backend uses motor_temperature_c / bearing_vibration_mm_s /
 *   cooling_pressure_bar. Sending temperature_c / vibration_mm_s / pressure_bar
 *   returns 201 but the values are SILENTLY DROPPED (stored null) — so we use
 *   the backend names. device_id / sequence / uptime_ms are NOT backend fields;
 *   they are tracked locally for the serial/status output only.
 *
 * DECISION-SUPPORT BOUNDARY: this node only reports sensors + the operator-
 * selected scenario. It never computes health, anomaly, restart-risk, or
 * generator allocation — the FastAPI backend owns those decisions.
 * ==========================================================================*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <time.h>

// ---------------------------------------------------------------- identity ---
#define DEVICE_ID   "esp32-compressor-b"   // local only (not a backend field)
#define FACTORY_ID  "factory-1"            // local only

// ------------------------------------------------------------------- Wi-Fi ---
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";

// ------------------------------------------- backend URL (single source) -----
// BACKEND_IP must be reachable from the Wokwi gateway network. Never localhost.
const char* TELEMETRY_URL = "http://10.24.1.163:8000/api/telemetry";

// -------------------------------------------------------------------- pins ---
#define PIN_POT_GRID    34   // grid voltage        (ADC1, input-only)
#define PIN_POT_VIB     35   // compressor-b vibration trim
#define PIN_POT_TEMP    32   // compressor-b temperature trim
#define PIN_BTN_NEXT    18   // next scenario
#define PIN_BTN_PREV    19   // previous scenario
#define PIN_LED_GREEN   25   // wifi + backend healthy
#define PIN_LED_YELLOW  26   // warning / retrying / stale
#define PIN_LED_RED     27   // critical / backend offline
#define PIN_LED_BLUE    14   // generator mode

// ------------------------------------------------------------------ timing ---
const unsigned long SEND_INTERVAL_MS   = 2000;     // configurable send period
const unsigned long BACKOFF_MS[]       = {1000, 2000, 4000, 8000, 10000};
const unsigned long STATUS_EVERY_MS    = 10000;
const unsigned long HTTP_CONNECT_TO_MS = 1500;
const unsigned long HTTP_TIMEOUT_MS    = 1500;
const unsigned long WIFI_CONNECT_TO_MS = 15000;
const unsigned long WIFI_RETRY_MS      = 3000;

// --------------------------------------------------------------- scenarios ---
enum Scenario {
  SC_NORMAL = 0, SC_EARLY, SC_ADVANCED, SC_UNDERVOLT,
  SC_OUTAGE, SC_RESTORED, SC_GENERATOR, SC_COUNT
};
const char* SCEN_NAMES[SC_COUNT] = {
  "NORMAL", "EARLY_BEARING_DEGRADATION", "ADVANCED_BEARING_DEGRADATION",
  "UNDERVOLTAGE", "OUTAGE", "POWER_RESTORED", "GENERATOR_MODE"
};

// ------------------------------------------------------------- Wi-Fi state ---
enum WifiState { WIFI_IDLE, WIFI_CONNECTING, WIFI_ONLINE, WIFI_RETRY_WAIT };
WifiState wifiState = WIFI_IDLE;
unsigned long wifiTimer = 0;

// ----------------------------------------------------- backend availability --
enum BackendState { BK_ONLINE, BK_STALE, BK_OFFLINE };

// --------------------------------------------------------------- machines ----
struct Machine {
  const char* id;
  float curLo, curHi;   // normal current range [A]
  bool  essential;      // stays powered during outage/generator
  bool  isCompB;        // rich, scenario+pot-driven node
  bool  hasThermal;     // sends motor_temp / vibration / pressure
};
Machine machines[] = {
  { "compressor-b",      38.0f, 44.0f, false, true,  true  },  // index 0 (rich)
  { "emergency-systems", 34.0f, 38.0f, true,  false, false },
  { "compressor-a",      38.0f, 44.0f, false, false, true  },
  { "cold-storage-a",    60.0f, 66.0f, false, false, false },
  { "cold-storage-b",    60.0f, 66.0f, false, false, false },
  { "packaging-line",    80.0f, 90.0f, false, false, false },
};
const int N_MACHINES = sizeof(machines) / sizeof(machines[0]);
const int COMPB = 0;

// ---------------------------------------------------------------- runtime ----
Scenario scenario = SC_NORMAL;
bool     paused   = false;
bool     debug    = false;

// eased simulation state (compressor-b + shared grid)
float g_grid = 400, g_cbTemp = 54, g_cbVib = 2.1, g_cbCurrent = 41, g_cbPressure = 8.0;
bool  g_powered = true, g_genOn = false;
unsigned long lastSimMs = 0;

// potentiometer boot references (auto-zeroed so start position == neutral)
int potRefVib = 0, potRefTemp = 0;

// send / retry / bookkeeping (sequence, counters are LOCAL only)
unsigned long nextAttempt = 0, lastSuccessMs = 0, lastStatusMs = 0;
unsigned long seq = 0, totalSent = 0, totalFailed = 0;
int  failStreak = 0, lastHttp = 0;
bool timeSynced = false;

struct Reading { float voltage, current, temp, vib, pressure; bool hasThermal; };
struct Targets { float grid; bool powered, genOn; float cbTemp, cbVib, cbCurrent, cbPressure; };

// ============================================================================
//  helpers
// ============================================================================
static inline float clampf(float v, float lo, float hi) {
  return v < lo ? lo : (v > hi ? hi : v);
}
static float randf(float lo, float hi) {
  return lo + (float)random(0, 10001) / 10000.0f * (hi - lo);
}
static inline float noisef(float s) { return randf(-s, s); }
static float mapPot(int raw, float lo, float hi) {
  raw = raw < 0 ? 0 : (raw > 4095 ? 4095 : raw);
  return lo + ((float)raw / 4095.0f) * (hi - lo);
}
static float potTrim(int pin, int ref, float span) {
  return ((float)(analogRead(pin) - ref) / 4095.0f) * span;
}
static void ease(float& v, float target, float dt, float tau) {
  float k = dt / tau;
  if (k > 1) k = 1;
  v += (target - v) * k;
}

static bool wifiConnected() { return wifiState == WIFI_ONLINE && WiFi.status() == WL_CONNECTED; }

static const char* wifiStateName() {
  switch (wifiState) {
    case WIFI_ONLINE:     return "CONNECTED";
    case WIFI_CONNECTING: return "CONNECTING";
    case WIFI_RETRY_WAIT: return "RETRY";
    default:              return "DISCONNECTED";
  }
}
static BackendState backendState() {
  if (lastSuccessMs == 0) return BK_OFFLINE;
  unsigned long age = millis() - lastSuccessMs;
  if (age < 10000) return BK_ONLINE;
  if (age < 30000) return BK_STALE;
  return BK_OFFLINE;
}
static const char* backendStateName(BackendState b) {
  return b == BK_ONLINE ? "ONLINE" : (b == BK_STALE ? "STALE" : "OFFLINE");
}
static const char* httpMsg(int code) {
  if (code >= 200 && code < 300) return "accepted";
  if (code > 0) return "http error";
  switch (code) {
    case -1:  return "connection refused";
    case -11: return "read timeout";
    default:  return "connection failed";
  }
}
static bool isoTime(char* buf, size_t n) {
  time_t now = time(nullptr);
  if (now < 1700000000) return false;          // NTP not synced yet
  struct tm tmv;
  gmtime_r(&now, &tmv);
  strftime(buf, n, "%Y-%m-%dT%H:%M:%SZ", &tmv);
  return true;
}

// ============================================================================
//  scenario -> targets
// ============================================================================
static Targets scenarioTargets() {
  Targets t; t.powered = true; t.genOn = false;
  float pot = mapPot(analogRead(PIN_POT_GRID), 0.0f, 420.0f);  // manual grid in mech scenarios
  switch (scenario) {
    case SC_NORMAL:    t.grid = pot;  t.cbTemp = 54; t.cbVib = 2.1; t.cbCurrent = 41; t.cbPressure = 8.0; break;
    case SC_EARLY:     t.grid = pot;  t.cbTemp = 65; t.cbVib = 4.2; t.cbCurrent = 44; t.cbPressure = 7.8; break;
    case SC_ADVANCED:  t.grid = pot;  t.cbTemp = 82; t.cbVib = 7.2; t.cbCurrent = 50; t.cbPressure = 7.3; break;
    case SC_UNDERVOLT: t.grid = 310;  t.cbTemp = 66; t.cbVib = 3.5; t.cbCurrent = 50; t.cbPressure = 7.7; break;
    case SC_OUTAGE:    t.grid = 1.5;  t.powered = false; t.cbTemp = 35; t.cbVib = 0; t.cbCurrent = 0; t.cbPressure = 6.0; break;
    case SC_RESTORED:  t.grid = 400;  t.powered = false; t.cbTemp = 45; t.cbVib = 0; t.cbCurrent = 0; t.cbPressure = 6.5; break;
    case SC_GENERATOR: t.grid = 396;  t.powered = false; t.genOn = true; t.cbTemp = 45; t.cbVib = 0; t.cbCurrent = 0; t.cbPressure = 6.5; break;
    default: t.grid = pot; t.cbTemp = 54; t.cbVib = 2.1; t.cbCurrent = 41; t.cbPressure = 8.0; break;
  }
  return t;
}

// ease persistent state toward the active scenario's targets (called every loop)
static void updateSim() {
  unsigned long now = millis();
  float dt = (now - lastSimMs) / 1000.0f;
  if (dt <= 0) return;
  lastSimMs = now;
  Targets t = scenarioTargets();
  g_powered = t.powered;
  g_genOn   = t.genOn;
  ease(g_grid,       t.grid,       dt, 1.0f);
  ease(g_cbTemp,     t.cbTemp,     dt, 2.5f);   // gradual mechanical ramps
  ease(g_cbVib,      t.cbVib,      dt, 2.5f);
  ease(g_cbCurrent,  t.cbCurrent,  dt, 1.5f);
  ease(g_cbPressure, t.cbPressure, dt, 1.5f);
}

static void snapValues() {   // used by "reset": jump instantly to targets
  Targets t = scenarioTargets();
  g_grid = t.grid; g_cbTemp = t.cbTemp; g_cbVib = t.cbVib;
  g_cbCurrent = t.cbCurrent; g_cbPressure = t.cbPressure;
}

// ============================================================================
//  build a reading for one machine
// ============================================================================
static Reading computeReading(int i) {
  const Machine& m = machines[i];
  Reading r; r.hasThermal = m.hasThermal;
  r.voltage = clampf(g_grid + noisef(1.5f), 0, 480);   // shared grid

  if (m.isCompB) {
    float vibTrim  = potTrim(PIN_POT_VIB,  potRefVib,  8.0f);   // live push on top
    float tempTrim = potTrim(PIN_POT_TEMP, potRefTemp, 45.0f);
    r.current  = clampf(g_cbCurrent + noisef(0.5f), 0, 120);
    r.temp     = clampf(g_cbTemp + tempTrim + noisef(0.3f), 20, 105);
    r.vib      = clampf(g_cbVib  + vibTrim  + noisef(0.06f), 0, 12);
    r.pressure = clampf(g_cbPressure + noisef(0.05f), 0, 12);
  } else {
    bool running = m.essential || g_powered;
    float mult   = (scenario == SC_UNDERVOLT) ? 1.2f : 1.0f;   // elevated current
    r.current = running ? clampf(randf(m.curLo, m.curHi) * mult, 0, 150) : randf(0.0f, 0.2f);
    if (m.hasThermal) {                                        // compressor-a (healthy)
      r.temp     = running ? randf(50, 58) : 40.0f;
      r.vib      = running ? randf(1.8f, 2.5f) : randf(0.0f, 0.05f);
      r.pressure = randf(7.8f, 8.2f);
    }
  }
  return r;
}

// ============================================================================
//  JSON (bounded snprintf; optional fields appended only when present)
// ============================================================================
static void buildJson(char* buf, size_t n, const char* id, const Reading& r, bool genOn) {
  int len = snprintf(buf, n,
    "{\"machine_id\":\"%s\",\"source\":\"WOKWI\",\"scenario\":\"%s\","
    "\"voltage_v\":%.1f,\"current_a\":%.1f",
    id, SCEN_NAMES[scenario], r.voltage, r.current);
  if (r.hasThermal)
    len += snprintf(buf + len, n - len,
      ",\"motor_temperature_c\":%.1f,\"bearing_vibration_mm_s\":%.2f,\"cooling_pressure_bar\":%.2f",
      r.temp, r.vib, r.pressure);
  len += snprintf(buf + len, n - len, ",\"generator_on\":%s", genOn ? "true" : "false");
  char ts[32];
  if (isoTime(ts, sizeof(ts)))
    len += snprintf(buf + len, n - len, ",\"timestamp\":\"%s\"", ts);
  snprintf(buf + len, n - len, "}");
}

// POST one payload; updates counters and lastHttp. Returns HTTP status.
static int postOne(const char* body, const char* id) {
  HTTPClient http;
  http.setConnectTimeout(HTTP_CONNECT_TO_MS);
  http.setTimeout(HTTP_TIMEOUT_MS);
  if (!http.begin(TELEMETRY_URL)) return -1000;
  http.addHeader("Content-Type", "application/json");
  int code = http.POST((uint8_t*)body, strlen(body));
  http.end();                                    // always close
  lastHttp = code;
  if (code >= 200 && code < 300) totalSent++; else totalFailed++;
  if (debug) Serial.printf("  [json %s] %s\n", id, body);
  return code;
}

// One send tick: compressor-b (rich) always; the other 5 unless we are probing
// a down backend (cheap single-POST probe to avoid 6x failing timeouts).
static bool sendCycle() {
  bool probing = (failStreak > 0);
  int ok = 0;

  Reading r = computeReading(COMPB);
  char body[340];
  buildJson(body, sizeof(body), machines[COMPB].id, r, g_genOn);
  Serial.printf("[TX %lu] scenario=%s V=%.1f I=%.1f T=%.1f Vib=%.2f P=%.1f\n",
                seq, SCEN_NAMES[scenario], r.voltage, r.current, r.temp, r.vib, r.pressure);
  int code = postOne(body, machines[COMPB].id);
  if (code >= 200 && code < 300) { ok++; Serial.printf("[HTTP %d] telemetry accepted\n", code); }
  else                            Serial.printf("[HTTP ERROR] %s (code %d)\n", httpMsg(code), code);

  if (!probing) {
    for (int i = 1; i < N_MACHINES; i++) {
      Reading ri = computeReading(i);
      buildJson(body, sizeof(body), machines[i].id, ri, g_genOn);
      int c = postOne(body, machines[i].id);
      if (c >= 200 && c < 300) ok++;
    }
  }
  return ok > 0;
}

// ============================================================================
//  Wi-Fi state machine (non-blocking)
// ============================================================================
static void onWifiConnected() {
  Serial.printf("[WIFI] Connected: %s\n", WiFi.localIP().toString().c_str());
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");   // request UTC via NTP
  Serial.println("[TIME] NTP requested (UTC)");
}

static void wifiTick() {
  switch (wifiState) {
    case WIFI_IDLE:
      Serial.println("[WIFI] Connecting...");
      WiFi.mode(WIFI_STA);
      WiFi.begin(WIFI_SSID, WIFI_PASS);
      wifiState = WIFI_CONNECTING; wifiTimer = millis();
      break;
    case WIFI_CONNECTING:
      if (WiFi.status() == WL_CONNECTED) { wifiState = WIFI_ONLINE; onWifiConnected(); }
      else if (millis() - wifiTimer > WIFI_CONNECT_TO_MS) {
        Serial.printf("[WIFI] Connect timeout\n[WIFI] Retry scheduled in %lu seconds\n", WIFI_RETRY_MS / 1000);
        WiFi.disconnect(true); wifiState = WIFI_RETRY_WAIT; wifiTimer = millis();
      }
      break;
    case WIFI_ONLINE:
      if (WiFi.status() != WL_CONNECTED) {
        Serial.printf("[WIFI] Disconnected\n[WIFI] Retry scheduled in %lu seconds\n", WIFI_RETRY_MS / 1000);
        wifiState = WIFI_RETRY_WAIT; wifiTimer = millis();
      }
      break;
    case WIFI_RETRY_WAIT:
      if (millis() - wifiTimer > WIFI_RETRY_MS) wifiState = WIFI_IDLE;
      break;
  }
}

// ============================================================================
//  scenario control (buttons + serial)
// ============================================================================
static void setScenario(Scenario s) {
  if (s == scenario) return;
  scenario = s;
  Serial.printf("[SCENARIO] %s\n", SCEN_NAMES[scenario]);
}
static void nextScenario() { setScenario((Scenario)((scenario + 1) % SC_COUNT)); }
static void prevScenario() { setScenario((Scenario)((scenario + SC_COUNT - 1) % SC_COUNT)); }

static bool buttonFell(uint8_t pin, uint8_t idx) {
  static bool     stable[2]  = { HIGH, HIGH };
  static bool     lastRaw[2] = { HIGH, HIGH };
  static uint32_t tLast[2]   = { 0, 0 };
  bool raw = digitalRead(pin);
  if (raw != lastRaw[idx]) { lastRaw[idx] = raw; tLast[idx] = millis(); }
  if ((millis() - tLast[idx]) > 40 && raw != stable[idx]) {
    stable[idx] = raw;
    if (raw == LOW) return true;
  }
  return false;
}
static void handleButtons() {
  if (buttonFell(PIN_BTN_NEXT, 0)) nextScenario();
  if (buttonFell(PIN_BTN_PREV, 1)) prevScenario();
}

static void printHelp() {
  Serial.println(F("[HELP] n=next p=prev  0..6=scenario  a=pause r=resume x=reset d=debug h=help"));
  Serial.println(F("       0 NORMAL 1 EARLY 2 ADVANCED 3 UNDERVOLTAGE 4 OUTAGE 5 POWER_RESTORED 6 GENERATOR_MODE"));
}
static void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c >= '0' && c <= '6') { setScenario((Scenario)(c - '0')); continue; }
    switch (c) {
      case 'n': nextScenario(); break;
      case 'p': prevScenario(); break;
      case 'a': paused = true;  Serial.println("[SIM] paused");  break;
      case 'r': paused = false; Serial.println("[SIM] resumed"); break;
      case 'x': setScenario(SC_NORMAL); snapValues(); Serial.println("[SIM] reset"); break;
      case 'd': debug = !debug; Serial.printf("[SIM] debug=%d\n", debug); break;
      case 'h': printHelp(); break;
      default: break;   // ignore CR/LF/space
    }
  }
}

// ============================================================================
//  LEDs
// ============================================================================
static void updateLeds() {
  BackendState bs = backendState();
  bool up = wifiConnected();
  digitalWrite(PIN_LED_BLUE, g_genOn ? HIGH : LOW);   // generator mode

  bool red = !up || bs == BK_OFFLINE || scenario == SC_ADVANCED || scenario == SC_OUTAGE;
  bool yel = !red && (bs == BK_STALE || failStreak > 0 ||
                      wifiState == WIFI_CONNECTING || wifiState == WIFI_RETRY_WAIT ||
                      scenario == SC_EARLY || scenario == SC_UNDERVOLT || scenario == SC_RESTORED);
  digitalWrite(PIN_LED_RED,    red ? HIGH : LOW);
  digitalWrite(PIN_LED_YELLOW, yel ? HIGH : LOW);
  digitalWrite(PIN_LED_GREEN, (!red && !yel) ? HIGH : LOW);
}

// ============================================================================
//  send scheduler (exponential backoff) + status line
// ============================================================================
static void maybeSend() {
  if (!wifiConnected() || paused) return;
  if (millis() < nextAttempt) return;

  seq++;
  bool ok = sendCycle();
  if (ok) {
    if (failStreak > 0) Serial.println("[HTTP] backend recovered");
    failStreak = 0;
    lastSuccessMs = millis();
    nextAttempt = millis() + SEND_INTERVAL_MS;
  } else {
    if (failStreak < 100) failStreak++;
    unsigned long d = BACKOFF_MS[failStreak - 1 < 4 ? failStreak - 1 : 4];
    Serial.printf("[RETRY] next attempt in %lu seconds\n", d / 1000);
    nextAttempt = millis() + d;
  }
}

static void maybePrintStatus() {
  if (millis() - lastStatusMs < STATUS_EVERY_MS) return;
  lastStatusMs = millis();
  if (!timeSynced && wifiConnected()) {
    char tmp[32];
    if (isoTime(tmp, sizeof(tmp))) { timeSynced = true; Serial.printf("[TIME] NTP synced: %s\n", tmp); }
  }
  Serial.printf("[STATUS] wifi=%s backend=%s sent=%lu failed=%lu last_http=%d scenario=%s\n",
                wifiStateName(), backendStateName(backendState()),
                totalSent, totalFailed, lastHttp, SCEN_NAMES[scenario]);
}

// ============================================================================
//  setup / loop
// ============================================================================
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println(F("PowerShield AI Wokwi Node"));
  Serial.println(F("Device: esp32-compressor-b"));
  Serial.println(F("Machine: compressor-b"));
  Serial.printf ("Backend: %s\n", TELEMETRY_URL);
  Serial.printf ("Send interval: %lu ms\n", SEND_INTERVAL_MS);
  printHelp();

  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_YELLOW, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_LED_BLUE, OUTPUT);
  pinMode(PIN_BTN_NEXT, INPUT_PULLUP);
  pinMode(PIN_BTN_PREV, INPUT_PULLUP);
  pinMode(PIN_POT_GRID, INPUT);
  pinMode(PIN_POT_VIB,  INPUT);
  pinMode(PIN_POT_TEMP, INPUT);

  analogReadResolution(12);
  randomSeed(analogRead(PIN_POT_GRID) ^ micros());
  potRefVib  = analogRead(PIN_POT_VIB);    // auto-zero the trim pots
  potRefTemp = analogRead(PIN_POT_TEMP);

  lastSimMs = millis();
  // wifiState starts IDLE; wifiTick() drives the connection non-blocking.
}

void loop() {
  wifiTick();          // non-blocking Wi-Fi state machine
  handleButtons();
  handleSerial();
  updateSim();         // smooth value ramps toward scenario targets
  updateLeds();
  maybeSend();         // send on schedule with exponential backoff
  maybePrintStatus();  // periodic [STATUS] line
  delay(10);           // keep the loop responsive without busy-spinning
}
