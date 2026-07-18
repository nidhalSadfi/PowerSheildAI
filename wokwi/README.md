# PowerShield AI — Wokwi ESP32 Monitoring Node

Simulates the retrofit monitoring box installed on **Refrigeration Compressor B**.
It reads virtual sensors, runs the full demo scenario story, converts everything
to industrial units, drives 3 status LEDs, and **publishes telemetry over MQTT
every 2 seconds**.

```
Wokwi ESP32  ──►  MQTT broker  ──►  FastAPI subscriber  ──►  Database + AI
```

---

## 1. Run it (online — no install, recommended)

1. Open <https://wokwi.com> → **New Project** → **ESP32**.
2. Replace `diagram.json` with [`diagram.json`](diagram.json).
3. Replace `sketch.ino` with [`sketch.ino`](sketch.ino).
4. Click the **Library Manager** (📦) and add the libraries listed in
   [`libraries.txt`](libraries.txt): `PubSubClient`, `DHT sensor library`,
   `Adafruit Unified Sensor`, `Adafruit MPU6050`, `Adafruit BusIO`.
5. Press **▶ Start**. Open the **Serial Monitor** (115200 baud) — you'll see
   `[wifi] connected`, `[mqtt] connected`, then a `[tx] {...}` line every 2 s.

> Wokwi connects to the internet through its built-in **`Wokwi-GUEST`** network,
> so the ESP32 can reach the public broker with no extra setup.

## 2. Run it (VS Code Wokwi extension)

Needs a compiled firmware, so build with PlatformIO first:

```bash
cd wokwi
pio run                       # produces .pio/build/esp32dev/firmware.{bin,elf}
# then: F1 → "Wokwi: Start Simulator"   (uses wokwi.toml)
```

---

## 3. Circuit

| Industrial value      | Wokwi part        | ESP32 pin |
|-----------------------|-------------------|-----------|
| Motor temperature     | DHT22             | GPIO 15   |
| Bearing vibration     | MPU6050 (I²C)     | SDA 21 / SCL 22 |
| Supply voltage (trim) | Potentiometer 1   | GPIO 34   |
| Motor current (trim)  | Potentiometer 2   | GPIO 35   |
| Cooling pressure (trim)| Potentiometer 3  | GPIO 32   |
| Local status: healthy | Green LED         | GPIO 25   |
| Local status: warning | Yellow LED        | GPIO 26   |
| Local status: critical| Red LED           | GPIO 27   |
| **MODE** button       | Push button       | GPIO 18   |
| **POWER** button      | Push button       | GPIO 19   |

The potentiometers are **manual trims**, not physical sensors — they let an
operator nudge voltage / current / pressure live. They auto-zero at boot, so
their starting position is always "neutral".

---

## 4. Driving the demo (the two buttons)

The firmware is a scenario **state machine** so the whole story is reproducible.

**MODE button** — steps the mechanical/degradation state:

`normal → bearing_degradation → undervoltage → (back to normal = reset)`

**POWER button** — steps the grid state:

`grid ok → outage → power_restored → (back to grid ok)`

Key detail for the demo: **bearing wear is persistent**. Once you enter
`bearing_degradation`, vibration and temperature keep climbing (~0.21 mm/s and
~0.9 °C per simulated hour; 1 sim-hour = 5 real seconds). That wear is *retained*
through outage and power restoration — so after the power comes back, Compressor
B still reports a degraded bearing. That is exactly why the AI recommends **not**
restarting it.

Recommended jury walkthrough:

| Step | Action | What to point at |
|------|--------|------------------|
| 1 | start | green LED, normal values, no anomaly |
| 2 | press **MODE** (→ bearing_degradation) | vibration & temperature slowly rising, **still below** critical thresholds |
| 3 | wait ~20 s | AI anomaly score rises / bearing health falls before any simple threshold trips |
| 4 | press **MODE** (→ undervoltage) | voltage sags < 340 V, current & temperature rise faster |
| 5 | press **POWER** (→ outage) | voltage = 0, `machine_running:false`, red LED |
| 6 | press **POWER** (→ power_restored) | grid back, **but bearing still degraded** → restart risk high |
| 7 | press **MODE** until normal | clean reset, repeat |

The LEDs mirror local status: **green** healthy · **yellow** warning
(elevated vib/temp, undervoltage, low pressure) · **red** critical (outage or a
value past a critical limit). While connecting, the yellow LED blinks.

---

## 5. MQTT

**Broker:** `broker.hivemq.com:1883` (public test broker — swap for your own +
auth in production; never hard-code real secrets in firmware).

**Topics**

| Topic | Payload |
|-------|---------|
| `powershield/factory-1/compressor-b/telemetry` | telemetry JSON (below), every 2 s |
| `powershield/factory-1/compressor-b/status`    | retained device/local status |
| `powershield/factory-1/power/events`           | power event on each state change |
| `powershield/factory-1/compressor-b/cmd`       | **inbound** — send `normal` / `bearing_degradation` / `undervoltage` / `outage` / `power_restored` / `reset` to remote-drive the sim |

**Telemetry format** (matches the spec exactly):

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

The device also sets an MQTT **last-will** on the status topic, so if it drops
offline the broker publishes `{"online": false}` for the backend to notice.

---

## 6. Verify the pipe without the backend

Two zero-dependency helpers live in [`../tools`](../tools) (bare Python 3, no
`pip install` needed):

```bash
# terminal 1 — watch everything the ESP32 publishes
python3 tools/mqtt_listen.py

# terminal 2 — mock the ESP32 (same schema + scenario timeline) if you don't
#              want to open the browser, or to feed the backend during dev
python3 tools/mock_esp32_publisher.py
```

Run the Wokwi sim and `mqtt_listen.py` together and you'll see the live
`temperature_c` / `vibration_mm_s` climb during bearing degradation — that is the
"one sensor reading travels from Wokwi to the backend" milestone, proven.

For the real FastAPI subscriber later, use `paho-mqtt` (see
[`../tools/requirements.txt`](../tools/requirements.txt)) subscribing to
`powershield/factory-1/#`.
