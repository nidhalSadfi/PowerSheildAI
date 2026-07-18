#!/usr/bin/env python3
"""
Mock of the Wokwi ESP32 node — publishes the exact same telemetry schema and
scenario progression as wokwi/sketch.ino, without needing a browser.

Use it to (a) prove the MQTT pipe works right now, and (b) feed realistic data
to the FastAPI backend / dashboard while you develop them.

    python3 tools/mock_esp32_publisher.py               # auto demo timeline, loops
    python3 tools/mock_esp32_publisher.py --scenario bearing_degradation
    python3 tools/mock_esp32_publisher.py --duration 30 # run 30 s then stop

Zero dependencies: runs on a bare Python 3.
"""

import argparse
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mqtt_mini import MiniMQTT  # noqa: E402

DEVICE_ID = "esp32-compressor-b"
FACTORY_ID = "factory-1"
MACHINE_ID = "compressor-b"

TOPIC_TELEMETRY = "powershield/factory-1/compressor-b/telemetry"
TOPIC_STATUS = "powershield/factory-1/compressor-b/status"
TOPIC_POWER = "powershield/factory-1/power/events"

# --- simulation constants (kept in sync with sketch.ino) --------------------
V_NOM, I_NOM, T_NOM, VIB_NOM, P_NOM = 400.0, 41.0, 54.0, 2.1, 8.0
VIB_TREND, T_TREND = 0.21, 0.9
SEC_PER_SIM_HOUR = 5.0
UV_V, UV_I, UV_TBUMP, BEARING_I = 320.0, 53.0, 6.0, 42.0
T_WARN, T_CRIT, VIB_WARN, VIB_CRIT, V_LOW, P_LOW = 70.0, 85.0, 4.5, 7.0, 340.0, 6.0

# scenario -> hold seconds, for the auto demo timeline
DEMO_TIMELINE = [
    ("normal", 6),
    ("bearing_degradation", 24),
    ("undervoltage", 10),
    ("outage", 6),
    ("power_restored", 8),
]
MECH = {"normal", "bearing_degradation", "undervoltage"}


def clampf(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def local_status(t):
    crit = (not t["machine_running"]) or t["temperature_c"] > T_CRIT or t["vibration_mm_s"] > VIB_CRIT
    warn = t["machine_running"] and (
        t["temperature_c"] > T_WARN or t["vibration_mm_s"] > VIB_WARN
        or t["voltage_v"] < V_LOW or t["pressure_bar"] < P_LOW)
    return "red" if crit else ("yellow" if warn else "green")


class Sim:
    def __init__(self):
        self.level = 0.0        # accumulated bearing wear (sim-hours)
        self.temp = T_NOM       # eased temperature baseline

    def step(self, scenario, dt):
        # accumulate / reset mechanical wear
        if scenario == "normal":
            self.level = 0.0
        elif scenario in ("bearing_degradation", "undervoltage"):
            self.level = clampf(self.level + dt / SEC_PER_SIM_HOUR, 0.0, 60.0)
        # (outage / power_restored: wear frozen but retained)

        base_v, base_i = V_NOM, I_NOM
        base_vib = VIB_NOM + VIB_TREND * self.level
        base_t = T_NOM + T_TREND * self.level
        base_p = P_NOM - 0.03 * self.level
        run = True

        if scenario == "undervoltage":
            base_v, base_i, base_t = UV_V, UV_I, base_t + UV_TBUMP
        elif scenario == "bearing_degradation":
            base_i = BEARING_I

        if scenario == "outage":
            run, base_v, base_i, base_vib, base_p = False, 0.0, 0.0, 0.0, 5.0
        elif scenario == "power_restored":
            run, base_v = True, V_NOM

        target_t = base_t if run else 30.0
        self.temp += (target_t - self.temp) * clampf(dt / 3.0, 0.0, 1.0)

        return {
            "device_id": DEVICE_ID,
            "factory_id": FACTORY_ID,
            "machine_id": MACHINE_ID,
            "temperature_c": round(clampf(self.temp + random.uniform(-0.3, 0.3), 20, 95), 1),
            "vibration_mm_s": round(clampf(base_vib + (random.uniform(-0.08, 0.08) if run else 0), 0, 12), 2),
            "voltage_v": round(clampf(base_v + (random.uniform(-2, 2) if run else 0), 0, 480), 1),
            "current_a": round(clampf(base_i + (random.uniform(-0.6, 0.6) if run else 0), 0, 120), 1),
            "pressure_bar": round(clampf(base_p + random.uniform(-0.05, 0.05), 0, 12), 2),
            "machine_running": run,
            "scenario": scenario,
        }


def power_event_name(scenario):
    return {"outage": "OUTAGE", "power_restored": "POWER_RESTORED",
            "undervoltage": "UNDERVOLTAGE", "normal": "NORMAL"}.get(scenario)


def main():
    ap = argparse.ArgumentParser(description="PowerShield mock ESP32 publisher")
    ap.add_argument("--host", default="broker.hivemq.com")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--interval", type=float, default=2.0, help="seconds between messages")
    ap.add_argument("--scenario", default=None,
                    help="hold one scenario instead of running the demo timeline")
    ap.add_argument("--duration", type=float, default=0.0, help="stop after N seconds (0 = run forever)")
    args = ap.parse_args()

    cid = "powershield-mock-%d" % (int(time.time()) % 100000)
    client = MiniMQTT(args.host, args.port, cid).connect()
    print("[mock] connected to %s:%d as %s" % (args.host, args.port, cid))
    print("[mock] publishing to %s every %.1fs\n" % (TOPIC_TELEMETRY, args.interval), flush=True)

    sim = Sim()
    start = time.time()
    last = start
    seg_idx, seg_start = 0, start
    scenario = args.scenario or DEMO_TIMELINE[0][0]
    last_event = None

    def publish_event(scn):
        nonlocal last_event
        ev = power_event_name(scn)
        if ev and ev != last_event:
            client.publish(TOPIC_POWER, json.dumps({
                "factory_id": FACTORY_ID, "machine_id": MACHINE_ID,
                "event": ev, "uptime_s": int(time.time() - start)}))
            print("[mock] power event -> %s" % ev, flush=True)
            last_event = ev

    publish_event(scenario)
    try:
        while True:
            now = time.time()
            if args.duration and now - start >= args.duration:
                break

            # advance the demo timeline unless a fixed scenario was requested
            if not args.scenario:
                hold = DEMO_TIMELINE[seg_idx][1]
                if now - seg_start >= hold:
                    seg_idx = (seg_idx + 1) % len(DEMO_TIMELINE)
                    seg_start = now
                    scenario = DEMO_TIMELINE[seg_idx][0]
                    print("\n[mock] --- scenario: %s ---" % scenario, flush=True)
                    publish_event(scenario)

            dt = now - last
            last = now
            t = sim.step(scenario, dt)
            client.publish(TOPIC_TELEMETRY, json.dumps(t))
            client.publish(TOPIC_STATUS, json.dumps({
                "device_id": DEVICE_ID, "machine_id": MACHINE_ID, "online": True,
                "local_status": local_status(t), "scenario": scenario}), retain=True)
            print("[tx] %s  | status=%s" % (json.dumps(t), local_status(t)), flush=True)

            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[mock] stopped")
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()
