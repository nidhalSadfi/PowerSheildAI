# Wokwi ESP32 integration (optional)

The backend is fully functional **without** Wokwi: the internal simulator
produces the same telemetry through the same pipeline. A Wokwi ESP32 (or any
real device) can be added later without backend changes.

## Endpoint

```
POST http://<backend-host>:8000/api/telemetry
Content-Type: application/json
```

## Payload schema

Identical for `MOCK`, `WOKWI` and `REAL` sources — all three go through the
same validation, storage, power-event and rules pipeline:

```json
{
  "machine_id": "compressor-b",
  "source": "WOKWI",
  "timestamp": "2026-07-18T12:00:00Z",
  "voltage_v": 400.2,
  "current_a": 41.3,
  "motor_temperature_c": 55.1,
  "bearing_vibration_mm_s": 2.2,
  "cooling_pressure_bar": 8.01,
  "generator_on": false
}
```

Notes:

- `machine_id` must be one of the seeded machines (`GET /api/machines`).
- `timestamp` is optional (server UTC time is used when omitted) and must be
  ISO-8601; naive values are treated as UTC.
- `motor_temperature_c`, `bearing_vibration_mm_s`, `cooling_pressure_bar` are
  optional for non-compressor machines.
- Validation errors return a structured body:
  `{"error": {"code": "VALIDATION_ERROR", "message": …, "details": […]}}`.

## Sketch outline (ESP32 / Arduino)

```cpp
#include <WiFi.h>
#include <HTTPClient.h>

void sendTelemetry(float v, float a, float temp, float vib, float bar) {
  HTTPClient http;
  http.begin("http://<backend-host>:8000/api/telemetry");
  http.addHeader("Content-Type", "application/json");
  String body = String("{\"machine_id\":\"compressor-b\",\"source\":\"WOKWI\"") +
    ",\"voltage_v\":" + v + ",\"current_a\":" + a +
    ",\"motor_temperature_c\":" + temp +
    ",\"bearing_vibration_mm_s\":" + vib +
    ",\"cooling_pressure_bar\":" + bar + "}";
  http.POST(body);
  http.end();
}
```

Send one reading every ~2 s to match the internal simulator cadence.

## Caveats

- Pause the internal simulator (`POST /api/simulation/pause`) while an
  external device feeds the same machine, otherwise both write telemetry.
- Factory-level power events are derived from the `emergency-systems` bus
  feed; a device that only reports Compressor B does not change the grid
  state. Set `generator_on: true` to signal generator operation.
- MQTT is intentionally not required; a thin MQTT→REST adapter can be added
  later without touching the pipeline.
- Backend tests never depend on Wokwi.
