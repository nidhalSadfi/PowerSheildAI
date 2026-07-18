"""
Minimal, dependency-free MQTT 3.1.1 client (QoS 0).

Just enough of the protocol to CONNECT / SUBSCRIBE / PUBLISH / PING against a
plain-TCP broker such as broker.hivemq.com:1883. Used by the PowerShield test
tools so they run on a bare Python 3 install (no `pip install paho-mqtt`
needed). For the real FastAPI backend, prefer paho-mqtt (see requirements.txt).
"""

import socket
import struct
import time


def _encode_len(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n % 128
        n //= 128
        if n > 0:
            b |= 0x80
        out.append(b)
        if n == 0:
            break
    return bytes(out)


def _str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("!H", len(b)) + b


class MiniMQTT:
    def __init__(self, host, port=1883, client_id="mini", keepalive=30):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.keepalive = keepalive
        self.sock = None
        self._pid = 0

    # -- low level ----------------------------------------------------------
    def _recvn(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("socket closed by broker")
            buf += chunk
        return buf

    def _decode_len(self) -> int:
        mult = 1
        val = 0
        while True:
            b = self._recvn(1)[0]
            val += (b & 0x7F) * mult
            if not (b & 0x80):
                break
            mult *= 128
            if mult > 128 ** 4:
                raise ValueError("malformed remaining length")
        return val

    def _next_pid(self) -> int:
        self._pid = (self._pid % 65535) + 1
        return self._pid

    # -- public API ---------------------------------------------------------
    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=10)
        vh = _str("MQTT") + bytes([0x04, 0x02]) + struct.pack("!H", self.keepalive)
        payload = _str(self.client_id)
        pkt = bytes([0x10]) + _encode_len(len(vh) + len(payload)) + vh + payload
        self.sock.sendall(pkt)

        ptype = self._recvn(1)
        length = self._decode_len()
        data = self._recvn(length) if length else b""
        if ptype[0] != 0x20 or len(data) < 2 or data[1] != 0x00:
            raise ConnectionError("CONNACK refused: type=%r data=%r" % (ptype, data))
        return self

    def publish(self, topic, payload, retain=False):
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        header = 0x30 | (0x01 if retain else 0x00)   # QoS 0
        vh = _str(topic)
        pkt = bytes([header]) + _encode_len(len(vh) + len(payload)) + vh + payload
        self.sock.sendall(pkt)

    def subscribe(self, topic, qos=0):
        pid = self._next_pid()
        vh = struct.pack("!H", pid)
        pl = _str(topic) + bytes([qos])
        pkt = bytes([0x82]) + _encode_len(len(vh) + len(pl)) + vh + pl
        self.sock.sendall(pkt)
        # read SUBACK
        self._recvn(1)
        length = self._decode_len()
        self._recvn(length) if length else b""

    def ping(self):
        self.sock.sendall(bytes([0xC0, 0x00]))

    def loop_forever(self, on_message, should_stop=None):
        """Read packets and dispatch PUBLISHes to on_message(topic, payload_bytes).

        should_stop() -> bool is polled between reads so callers can time-box the
        loop (used by the automated round-trip test).
        """
        self.sock.settimeout(1.0)
        last_ping = time.time()
        while True:
            if should_stop and should_stop():
                return
            try:
                first = self.sock.recv(1)
                if not first:
                    raise ConnectionError("socket closed by broker")
                ptype = first[0] & 0xF0
                length = self._decode_len()
                data = self._recvn(length) if length else b""
                if ptype == 0x30:  # PUBLISH
                    tl = struct.unpack("!H", data[:2])[0]
                    topic = data[2:2 + tl].decode("utf-8", "replace")
                    rest = data[2 + tl:]
                    qos = (first[0] >> 1) & 0x03
                    if qos > 0:
                        rest = rest[2:]  # strip packet id (we don't ACK QoS>0)
                    on_message(topic, rest)
            except socket.timeout:
                pass
            now = time.time()
            if now - last_ping > self.keepalive / 2:
                self.ping()
                last_ping = now

    def disconnect(self):
        try:
            self.sock.sendall(bytes([0xE0, 0x00]))
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass
