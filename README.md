# PowerShield AI

Prototype that decides **which machines to restart after a power outage** in a
food / pharmaceutical cold-storage factory — and which to keep stopped because
restarting could cause damage.

Target end-to-end flow (from the To-Do list):

```
Wokwi ESP32 → virtual sensors → MQTT → FastAPI → Rules + Isolation Forest
→ machine health & failure risk → power outage → generator allocation
→ safe restart recommendation → React dashboard
```

## Status

| Area | State |
|------|-------|
| **Wokwi ESP32 device + firmware** | ✅ done — [`wokwi/`](wokwi/) |
| **MQTT telemetry pipeline** | ✅ done + verified against a live broker |
| MQTT test tooling (listener + mock publisher) | ✅ done — [`tools/`](tools/) |
| FastAPI backend / DB / AI / React dashboard | ⬜ not started (later phases) |

The current milestone — **"one sensor reading travels from Wokwi to the
backend"** — works: see [`wokwi/README.md`](wokwi/README.md).

## Quick start

```bash
# 1) Watch the MQTT broker (bare Python 3, no dependencies)
python3 tools/mqtt_listen.py

# 2) Either open wokwi/ in the Wokwi simulator, OR mock the device:
python3 tools/mock_esp32_publisher.py
```

You'll see telemetry like `{"temperature_c": 55.7, "vibration_mm_s": 2.58,
"scenario": "bearing_degradation", ...}` arriving on
`powershield/factory-1/compressor-b/telemetry`.

## Layout

```
wokwi/     ESP32 simulation: diagram.json, sketch.ino, libraries.txt, wokwi.toml
tools/     Zero-dependency MQTT listener + mock ESP32 publisher (verification)
docs/      (reserved)
```

The MQTT broker, topics, and telemetry schema the backend must subscribe to are
documented in [`wokwi/README.md`](wokwi/README.md#5-mqtt).
