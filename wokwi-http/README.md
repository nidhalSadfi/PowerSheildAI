# PowerShield — Wokwi ESP32 telemetry node (compressor-b + factory)

Retrofit monitoring node for **factory-1 / compressor-b** (device
`esp32-compressor-b`). **Hybrid** design:

- **Compressor B** = the rich node: 7 operator-selectable scenarios (buttons /
  serial), 3 live pots, 4 status LEDs, smooth value ramps.
- The other **5 machines** are emitted as simple background telemetry every
  cycle, so the backend's factory-wide recovery / generator-allocation demo
  stays live.

```
ESP32 (Wokwi) ──(Wokwi Private IoT Gateway)──► POST http://10.24.1.163:8000/api/telemetry
```

> **Run with the Wokwi VS Code extension + `wokwigw`**, never wokwi.com — the
> browser routes through Wokwi's cloud and cannot reach a private LAN address.

---

## Circuit components
- 1× ESP32 DevKit-v1
- 3× potentiometer (grid voltage, Compressor-B vibration, Compressor-B temperature)
- 2× push button (next / previous scenario)
- 4× LED + 330 Ω resistor (green / yellow / red / blue)

## Pin mapping
| Function | Part | ESP32 pin |
|---|---|---|
| Grid voltage (all machines) | pot_grid | GPIO 34 |
| Compressor-B vibration trim | pot_vib | GPIO 35 |
| Compressor-B temperature trim | pot_temp | GPIO 32 |
| Next scenario | btn_next | GPIO 18 |
| Previous scenario | btn_prev | GPIO 19 |
| Green LED — WiFi+backend healthy | led_g | GPIO 25 |
| Yellow LED — warning / retrying / stale | led_y | GPIO 26 |
| Red LED — critical / backend offline | led_r | GPIO 27 |
| Blue LED — generator mode | led_b | GPIO 14 |

Pots are ADC1 (input-only). Buttons use `INPUT_PULLUP` (pressed = LOW). The
vibration/temperature pots are **auto-zeroed at boot** and act as an *additive
live trim* on top of the active scenario (turn them up to push Compressor B's
fault further). The grid pot is a direct 0–420 V control used in the NORMAL /
EARLY / ADVANCED scenarios; the power scenarios (UNDERVOLTAGE / OUTAGE /
POWER_RESTORED / GENERATOR_MODE) set the grid voltage themselves.

## Backend URL configuration
One place only, top of `sketch.ino`:
```cpp
const char* TELEMETRY_URL = "http://10.24.1.163:8000/api/telemetry";
```
`BACKEND_IP` must be reachable from the Wokwi gateway network. **Never** use
`localhost` / `127.0.0.1` when the backend runs on another PC. The URL is
printed once at startup.

## How to start
```bash
# 0) sanity — from the PC that runs wokwigw:
curl http://10.24.1.163:8000/api/health        # must return {"status":"ok",...}
# 1) build
cd wokwi-http && pio run
# 2) gateway (leave running)
wokwigw
# 3) VS Code:  F1 → "Wokwi: Start Simulator"   (open the Serial Monitor, 115200)
```

## How to select scenarios
**Buttons:** NEXT / PREV cycle through the 7 scenarios.
**Serial monitor (type a key):**
| key | action | key | action |
|---|---|---|---|
| `n` / `p` | next / previous | `a` / `r` | pause / resume telemetry |
| `0`..`6` | jump to scenario | `x` | reset to NORMAL |
| `d` | toggle full-JSON debug | `h` | help |

`0 NORMAL · 1 EARLY_BEARING_DEGRADATION · 2 ADVANCED_BEARING_DEGRADATION · 3 UNDERVOLTAGE · 4 OUTAGE · 5 POWER_RESTORED · 6 GENERATOR_MODE`

The active scenario is printed whenever it changes: `[SCENARIO] UNDERVOLTAGE`.

## Scenario behaviour (Compressor B)
| Scenario | Grid V | Comp-B temp | Comp-B vib | Comp-B current | State / LED |
|---|---|---|---|---|---|
| NORMAL | pot (≈400) | ~54 °C | ~2.1 mm/s | ~41 A | green |
| EARLY_BEARING_DEGRADATION | pot | →65 °C | →4.2 mm/s | →44 A | yellow |
| ADVANCED_BEARING_DEGRADATION | pot | →82 °C | →7.2 mm/s | →50 A | red |
| UNDERVOLTAGE | 310 V | ~66 °C | ~3.5 mm/s | ~50 A (elevated) | yellow |
| OUTAGE | ~1.5 V | cooling | ~0 | ~0 (stopped) | red |
| POWER_RESTORED | ~400 V | cooling | ~0 | ~0 (awaits restart) | yellow |
| GENERATOR_MODE | ~396 V | cooling | ~0 | ~0 (awaits decision) | blue |

Values ease gradually toward targets (bearing ramps take ~2–3 s so degradation
is visible). Compressor B **stays stopped** in POWER_RESTORED / GENERATOR_MODE —
the backend owns the restart decision (this node never decides restart safety).

## Telemetry schema (exact backend contract, verified live)
`POST /api/telemetry`, `Content-Type: application/json`:
```json
{
  "machine_id": "compressor-b",
  "source": "WOKWI",
  "scenario": "ADVANCED_BEARING_DEGRADATION",
  "voltage_v": 399.0,
  "current_a": 50.2,
  "motor_temperature_c": 82.4,
  "bearing_vibration_mm_s": 7.21,
  "cooling_pressure_bar": 7.30,
  "generator_on": false,
  "timestamp": "2026-07-18T14:36:58Z"
}
```
- **Required:** `machine_id`, `voltage_v`, `current_a`.
- Compressors add `motor_temperature_c` / `bearing_vibration_mm_s` /
  `cooling_pressure_bar`; non-compressors omit them.
- `timestamp` is included only if NTP syncs; otherwise omitted and the backend
  stamps server-side (no fabricated wall-clock).

> **Contract note (documented mismatch):** the request schema example that used
> `temperature_c` / `vibration_mm_s` / `pressure_bar` does **not** match the
> backend. Posting those names returns `201` but the values are silently stored
> as `null`. This node uses the backend names `motor_temperature_c` /
> `bearing_vibration_mm_s` / `cooling_pressure_bar` (confirmed against the live
> `TelemetryIn` schema). `device_id`, `sequence`, `uptime_ms`, `machine_running`
> are **not** backend fields — they are tracked locally for the serial/status
> line only, not sent.

## Expected serial output
Startup:
```
PowerShield AI Wokwi Node
Device: esp32-compressor-b
Machine: compressor-b
Backend: http://10.24.1.163:8000/api/telemetry
Send interval: 2000 ms
[WIFI] Connecting...
[WIFI] Connected: 10.13.37.2
[TIME] NTP requested (UTC)
```
Per cycle (concise; full JSON only with `d` debug on):
```
[TX 12] scenario=EARLY_BEARING_DEGRADATION V=398.1 I=44.8 T=64.2 Vib=4.46 P=7.9
[HTTP 201] telemetry accepted
[STATUS] wifi=CONNECTED backend=ONLINE sent=68 failed=0 last_http=201 scenario=EARLY_BEARING_DEGRADATION
```

### Sample: retry / recovery (backend restarts mid-run)
```
[TX 40] scenario=NORMAL V=399.6 I=41.2 T=54.1 Vib=2.09 P=8.0
[HTTP ERROR] connection refused (code -1)
[RETRY] next attempt in 1 seconds
[HTTP ERROR] connection refused (code -1)
[RETRY] next attempt in 2 seconds
[HTTP ERROR] connection refused (code -1)
[RETRY] next attempt in 4 seconds
[STATUS] wifi=CONNECTED backend=OFFLINE sent=40 failed=3 last_http=-1 scenario=NORMAL
[HTTP 201] telemetry accepted
[HTTP] backend recovered
[STATUS] wifi=CONNECTED backend=ONLINE sent=46 failed=3 last_http=201 scenario=NORMAL
```
(While the backend is down the node probes with a single Compressor-B POST on
the backoff schedule instead of hammering all six.)

## Retry behaviour
- **Non-blocking Wi-Fi state machine** (`IDLE → CONNECTING → ONLINE → RETRY_WAIT`).
  Never blocks the loop; reconnects automatically; prints state + IP; does **not**
  reboot when Wi-Fi is temporarily down.
- **HTTP:** send every 2 s; connection + request timeouts (1.5 s); only 2xx =
  delivered; `http.end()` always. On failure → **exponential backoff**
  1 → 2 → 4 → 8 → 10 s (max), reset to 2 s on the first success.
- **No unbounded queue** — only the latest fresh sample is sent each tick; failed
  samples are dropped, not buffered.
- **Backend availability** tracked from last-success age: `ONLINE` < 10 s,
  `STALE` 10–30 s, `OFFLINE` > 30 s — shown in `[STATUS]` and on the LEDs.

## Troubleshooting

**`[HTTP ERROR] connection refused` / nothing arrives:**
- Backend not listening. On the backend PC: `uvicorn app.main:app --host 0.0.0.0 --port 8000` (bind `0.0.0.0`, **not** `127.0.0.1` — localhost binding answers the backend's own `curl` but refuses every LAN client).
- Verify from the `wokwigw` PC: `curl http://10.24.1.163:8000/api/health`.
- Fast refuse = not listening / wrong bind / wrong LAN. Timeout instead = firewall dropping inbound 8000 on the backend PC.

**After a backend restart:** nothing to do — the node keeps retrying with backoff
and prints `[HTTP] backend recovered` when it's back. It never freezes.

**`WiFi Error: Access point not found`:** `wokwigw` isn't running / not detected.
Start `wokwigw` **before** the simulation, on the same machine as the VS Code
extension, then restart the sim.

**Sim starts before backend:** fine — it retries with backoff until the backend
answers.
