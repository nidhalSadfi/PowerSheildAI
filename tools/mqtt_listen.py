#!/usr/bin/env python3
"""
Subscribe to the PowerShield MQTT topics and print every message.

Use this to confirm the Wokwi ESP32 (or the mock publisher) is actually putting
telemetry on the broker — the "one sensor reading travels from Wokwi to the
backend" milestone. Zero dependencies: runs on a bare Python 3.

    python3 tools/mqtt_listen.py
    python3 tools/mqtt_listen.py --topic powershield/factory-1/compressor-b/telemetry
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mqtt_mini import MiniMQTT  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="PowerShield MQTT listener")
    ap.add_argument("--host", default="broker.hivemq.com")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--topic", default="powershield/factory-1/#",
                    help="topic filter (default: all PowerShield factory-1 topics)")
    ap.add_argument("--client-id", default=None)
    args = ap.parse_args()

    cid = args.client_id or ("powershield-listener-%d" % (int(time.time()) % 100000))
    client = MiniMQTT(args.host, args.port, cid).connect()
    client.subscribe(args.topic)
    print("[listen] connected to %s:%d" % (args.host, args.port))
    print("[listen] subscribed to '%s' — waiting for messages (Ctrl-C to stop)\n"
          % args.topic, flush=True)

    count = [0]

    def on_message(topic, payload):
        count[0] += 1
        ts = time.strftime("%H:%M:%S")
        try:
            obj = json.loads(payload.decode("utf-8"))
            body = json.dumps(obj, separators=(", ", ": "))
        except Exception:
            body = payload.decode("utf-8", "replace")
        print("[%s] #%d  %s" % (ts, count[0], topic))
        print("          %s" % body, flush=True)

    try:
        client.loop_forever(on_message)
    except KeyboardInterrupt:
        print("\n[listen] stopped after %d message(s)" % count[0])
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()
