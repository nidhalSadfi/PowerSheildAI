# PowerShield — Wokwi ESP32 → HTTP telemetry (LAN backend)

Simulated retrofit monitor on **Refrigeration Compressor B**. Every 2 seconds it
`HTTP POST`s a telemetry JSON to a teammate's FastAPI backend on the local
network:

```
POST http://10.24.1.163:8000/api/telemetry
Content-Type: application/json

{
  "machine_id": "compressor-b",
  "source": "WOKWI",
  "voltage_v": 400.2,
  "current_a": 41.3,
  "motor_temperature_c": 55.1,
  "bearing_vibration_mm_s": 2.2,
  "cooling_pressure_bar": 8.01
}
```

> **Fixed contract** — field names, units, and the endpoint must not change, and
> `machine_id` stays `compressor-b`. The sketch builds this exact body.

---

## ⚠️ Must use the VS Code extension + Private IoT Gateway

`10.24.1.163` is a **private LAN** address. The browser simulator (wokwi.com)
sends traffic through Wokwi's cloud and **cannot reach it**. You must run this
with the **Wokwi VS Code extension** together with the **Wokwi Private IoT
Gateway (`wokwigw`)**, which bridges the simulated ESP32 onto this PC's real
network (traffic is NAT'd through this machine).

---

## Step 0 — Pre-flight: can THIS PC reach the backend?

Run this on the PC that will run `wokwigw` (the simulated device egresses
through it, so if this PC can't reach the backend, the ESP32 can't either):

```bash
curl http://10.24.1.163:8000/api/health
```

- ✅ Returns `{"status":"ok"}` → good, continue.
- ❌ **Hangs and times out** → the backend machine's **firewall** is dropping the
  connection (open TCP 8000 inbound on the backend host). Not a sketch problem.
- ❌ **Fails fast** ("Couldn't connect to server", connection refused) → the
  backend isn't listening on `:8000` yet, or it's bound to `127.0.0.1` instead of
  `0.0.0.0`, or this PC isn't on the `10.24.1.0/24` LAN.

> Heads-up: when this project was generated, the check **failed fast** from the
> generating machine (`curl: (7) Couldn't connect to server`), so verify it from
> your actual PC before you flash.

## Step 1 — Build

```bash
cd wokwi-http
pio run          # produces .pio/build/esp32dev/firmware.{bin,elf}
```

No external libraries — `WiFi.h` / `HTTPClient.h` come with the ESP32 core.

## Step 2 — Start the Private IoT Gateway

Install once (pick one):

```bash
go install github.com/wokwi/wokwigw@latest
# or download a prebuilt binary from https://github.com/wokwi/wokwigw/releases
```

Run it and leave it running:

```bash
wokwigw
```

It prints the gateway address and NATs the simulated device onto your LAN.

## Step 3 — Start the simulation

In VS Code: `F1` → **Wokwi: Start Simulator** (uses `wokwi.toml`). Open the
**Serial Monitor** at 115200 baud. You should see:

```
[wifi] connected, ip=...
[201] accepted   {"machine_id":"compressor-b", ... }
```

---

## Reading the serial output

| Line | Meaning |
|------|---------|
| `[201] accepted ...` | backend accepted the reading ✅ |
| `[422] validation error body: {...}` | backend rejected it — the printed body is the structured validation error |
| `[<code>] unexpected ...` | some other HTTP status + response body |
| `[err] POST failed: ...` | transport error (no connection) — check `wokwigw` is running and Step 0 passes |

## Demo: simulate bearing degradation

Two potentiometers feed the mechanical channels:

| Potentiometer | ESP32 pin | Drives | Range |
|---------------|-----------|--------|-------|
| POT 1 | GPIO 34 | `bearing_vibration_mm_s` | 1.8 → 10 mm/s |
| POT 2 | GPIO 35 | `motor_temperature_c` | 50 → 95 °C |

At the **minimum** position each sits at the low end of normal (1.8 mm/s / 50 °C);
nudge them up for a mid-normal resting point, or **turn them up during the demo**
to push vibration and temperature into degradation territory. Voltage, current,
and pressure are generated with small random noise inside their normal bands
(390–410 V, 38–44 A, 7.8–8.2 bar).

## Changing the backend address

Edit one line in [`sketch.ino`](sketch.ino):

```cpp
const char* TELEMETRY_URL = "http://10.24.1.163:8000/api/telemetry";
```
