#!/usr/bin/env python3
"""
PowerShield backend MQTT subscriber (paho-mqtt).

Run this on the PC that hosts the FastAPI backend. It connects to the SAME
broker the Wokwi ESP32 publishes to, subscribes to every PowerShield topic, and
hands each message to a callback. Right now it just prints; the marked spot is
where you plug in "store to DB / run the AI" for Phase 7.

Install once:   pip install paho-mqtt
Run:            python3 backend_mqtt_subscriber.py
Override host:  MQTT_HOST=192.168.1.50 python3 backend_mqtt_subscriber.py
"""

import json
import os

import paho.mqtt.client as mqtt

# Must match wokwi/sketch.ino. Override with env vars if you use your own broker.
MQTT_HOST = os.environ.get("MQTT_HOST", "broker.hivemq.com")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("MQTT_USER") or None
MQTT_PASS = os.environ.get("MQTT_PASS") or None

TOPIC_FILTER = "powershield/factory-1/#"   # everything for this factory


def handle_telemetry(machine_id, data):
    # >>> Phase 7 integration point <<<
    # e.g. save to SQLite, run rules + Isolation Forest, update machine health.
    print(f"  telemetry[{machine_id}] "
          f"T={data['temperature_c']}C vib={data['vibration_mm_s']}mm/s "
          f"V={data['voltage_v']}V I={data['current_a']}A "
          f"P={data['pressure_bar']}bar run={data['machine_running']} "
          f"scenario={data['scenario']}")


def handle_status(machine_id, data):
    print(f"  status[{machine_id}] online={data.get('online')} "
          f"local={data.get('local_status')}")


def handle_power_event(data):
    print(f"  power-event: {data.get('event')} (machine={data.get('machine_id')})")


def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        print(f"[ok] connected to {MQTT_HOST}:{MQTT_PORT}")
        client.subscribe(TOPIC_FILTER)
        print(f"[ok] subscribed to {TOPIC_FILTER}\n")
    else:
        print(f"[!!] connect failed: {reason_code}")


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))
    except Exception:
        print(f"[skip] non-JSON on {msg.topic}: {msg.payload!r}")
        return

    print(f"» {msg.topic}")
    if msg.topic.endswith("/telemetry"):
        handle_telemetry(data.get("machine_id", "?"), data)
    elif msg.topic.endswith("/status"):
        handle_status(data.get("machine_id", "?"), data)
    elif msg.topic.endswith("/events"):
        handle_power_event(data)


def main():
    # paho-mqtt 2.x API; falls back to 1.x if that's what's installed.
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    except AttributeError:
        client = mqtt.Client()

    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.on_connect = on_connect
    client.on_message = on_message

    print(f"[..] connecting to {MQTT_HOST}:{MQTT_PORT} ...")
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_forever()   # reconnects automatically


if __name__ == "__main__":
    main()
