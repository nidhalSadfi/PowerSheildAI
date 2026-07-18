# Connecting the backend PC to the Wokwi telemetry

The Wokwi ESP32 publishes to a **public MQTT broker on the internet**, not your
LAN. So the backend PC just needs to subscribe to the same broker + topics. It
does **not** need to be on the same LAN as the Wokwi machine — only online.

## Connection card (hand this to the backend)

| Setting | Value |
|---------|-------|
| Broker host | `broker.hivemq.com` |
| Broker port | `1883` (plain TCP, no TLS, no auth) |
| Subscribe to | `powershield/factory-1/#` |
| Telemetry topic | `powershield/factory-1/compressor-b/telemetry` |
| Status topic (retained) | `powershield/factory-1/compressor-b/status` |
| Power events topic | `powershield/factory-1/power/events` |
| Command topic (publish to remote-drive the sim) | `powershield/factory-1/compressor-b/cmd` |

## Telemetry payload

```json
{
  "device_id": "esp32-compressor-b",
  "factory_id": "factory-1",
  "machine_id": "compressor-b",
  "temperature_c": 64.3,
  "vibration_mm_s": 4.7,
  "voltage_v": 348.0,
  "current_a": 49.2,
  "pressure_bar": 7.1,
  "machine_running": true,
  "scenario": "bearing_degradation"
}
```

## Run it on the backend PC

```bash
pip install paho-mqtt
python3 tools/backend_mqtt_subscriber.py
```

You should see the same telemetry lines the Wokwi serial monitor prints. That is
the whole pipe working: `Wokwi → MQTT → backend`.

---

## Two ways to run the broker

### Path 1 — public broker (default, works now)
Nothing to install. Both the ESP32 and the backend point at `broker.hivemq.com`.
Downside: it's shared and world-readable — fine for a demo, not for production.

### Path 2 — private broker on your LAN
Keeps traffic on your network, but note the Wokwi limitation:

- The **online** simulator (wokwi.com) can only reach *public* hosts, so it
  cannot talk to a `192.168.x.x` broker on your LAN.
- To use a LAN broker you must run the **Wokwi VS Code extension** together with
  the **Wokwi Private IoT Gateway** (`wokwigw`) on the Wokwi machine — that
  bridges the simulated ESP32 onto your real LAN.

Then:

1. Install Mosquitto on the backend PC and note its LAN IP (e.g. `192.168.1.50`).
2. In `wokwi/sketch.ino` change:
   ```cpp
   const char*    MQTT_HOST = "192.168.1.50";   // backend PC LAN IP
   const uint16_t MQTT_PORT = 1883;
   ```
   (add `mqtt.setServer(...)` credentials if your broker requires auth).
3. Point the backend subscriber at the same broker:
   ```bash
   MQTT_HOST=192.168.1.50 python3 tools/backend_mqtt_subscriber.py
   ```

If you want privacy without the gateway hassle, a middle option is a free
**HiveMQ Cloud** (or similar) broker with username/password — public reachability
like Path 1, but authenticated and not world-readable.
