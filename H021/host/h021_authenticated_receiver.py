"""ThermoSeal H021 Authenticated Standalone Wi-Fi TCP Receiver & Dashboard Server.

Zero J-Link, zero PySerial, zero USB dependency. Pure Python standard library.
Verifies HMAC-SHA256 on both TSA2 (656 B) measurement frames and TSF2 (80 B)
fault frames, enforces monotonic sequence & boot-session replay protection
persisted across receiver restarts, and serves the competition dashboard.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import socket
import statistics
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

H021_PROTO_VER = 0x0201
H021_MSG_TSA2 = 1
H021_MSG_TSF2 = 2
H021_MAGIC_TSA2 = b"TSA2"
H021_MAGIC_TSF2 = b"TSF2"
H021_HDR_BYTES = 48
H021_SAMPLE_COUNT = 96
H021_SAMPLES_BYTES = 576
H021_TAG_BYTES = 32
H021_TSA2_BYTES = 656
H021_TSF2_BYTES = 80

FLAG_SECURE_ALARM_LED = 1 << 0
FLAG_ENV_VALID = 1 << 1
FLAG_SENSOR_FAULT = 1 << 2

HDR_STRUCT = struct.Struct("<4sHHQQIIiiIHH")
SAMPLE_STRUCT = struct.Struct("<HHH")

# Exact mirror of firmware_ns/src/h020_local_eval.h
MCU_R_SERIES_OHM = 4720
MCU_DEFAULT_AMBIENT_MC = 25000
MCU_TAIL_WINDOW = 16
MCU_WARN_DELTA_MC = 3000
MCU_ALARM_DELTA_MC = 8000
MCU_MOISTURE_WARN_MRH = 75000
MCU_NTC_LUT = (
    16810, 12962, 10087, 7919, 6268, 5000, 4019, 3253,
    2651, 2174, 1794, 1489, 1243, 1043, 880, 746, 635,
)

DEFAULT_BETA = 3950.0
DEFAULT_R25_OHM = 5000.0
DEFAULT_T25_C = 25.0


def mcu_r_to_temp_mc(r_ohm: int) -> int:
    if r_ohm >= MCU_NTC_LUT[0]:
        return 0
    for i in range(16):
        r_hi = MCU_NTC_LUT[i]
        r_lo = MCU_NTC_LUT[i + 1]
        if r_ohm >= r_lo:
            span = r_hi - r_lo
            t0 = i * 5000
            return t0 + ((r_hi - r_ohm) * 5000) // (span if span else 1)
    return 80000


def mcu_eval_tsa2(samples: list[dict[str, int]], env_valid: bool, ambient_mc: int, rh_mrh: int, sec_alarm_led: bool) -> dict[str, Any]:
    start = max(0, len(samples) - MCU_TAIL_WINDOW)
    a0_sum = 0
    a1_sum = 0
    valid = 0
    for s in samples[start:]:
        a0 = int(s["a0"])
        a1 = int(s["a1"])
        if a0 < 4095 and 0 < a1 < a0:
            a0_sum += a0
            a1_sum += a1
            valid += 1
    eff_ambient = ambient_mc if env_valid else MCU_DEFAULT_AMBIENT_MC
    if valid == 0 or a0_sum <= a1_sum:
        return {
            "r_ntc_ohm": 0,
            "ntc_mc": 0,
            "ambient_mc": eff_ambient,
            "delta_mc": 0,
            "valid_samples": valid,
            "verdict": "SENSOR_FAULT",
        }
    denom = a0_sum - a1_sum
    r_ohm = (MCU_R_SERIES_OHM * a1_sum + (denom // 2)) // denom
    ntc_mc = mcu_r_to_temp_mc(r_ohm)
    delta_mc = ntc_mc - eff_ambient
    abs_d = abs(delta_mc)
    if sec_alarm_led or abs_d >= MCU_ALARM_DELTA_MC:
        verdict = "ALARM"
    elif abs_d >= MCU_WARN_DELTA_MC:
        verdict = "THERMAL_WARNING"
    elif env_valid and rh_mrh >= MCU_MOISTURE_WARN_MRH:
        verdict = "MOISTURE_WARNING"
    else:
        verdict = "NORMAL"
    return {
        "r_ntc_ohm": r_ohm,
        "ntc_mc": ntc_mc,
        "ambient_mc": eff_ambient,
        "delta_mc": delta_mc,
        "valid_samples": valid,
        "verdict": verdict,
    }


def load_key_hex(path: Path) -> bytes:
    txt = path.read_text(encoding="utf-8").strip().lower()
    if len(txt) != 64 or any(c not in "0123456789abcdef" for c in txt):
        raise ValueError("Key file must contain exactly 64 hex characters (32 bytes)")
    return bytes.fromhex(txt)


def parse_h021_frame(body: bytes) -> dict[str, Any]:
    if len(body) not in (H021_TSA2_BYTES, H021_TSF2_BYTES):
        raise ValueError(f"Unexpected frame length: {len(body)}")
    magic, proto_ver, msg_type, device_id, boot_id, seq, challenge, acq_status, env_mc, env_mrh, flags, sample_count = HDR_STRUCT.unpack_from(body, 0)
    if proto_ver != H021_PROTO_VER:
        raise ValueError(f"Unsupported protocol version: 0x{proto_ver:04X}")
    if magic == H021_MAGIC_TSA2 and msg_type == H021_MSG_TSA2 and len(body) == H021_TSA2_BYTES and sample_count == H021_SAMPLE_COUNT:
        samples = []
        off = H021_HDR_BYTES
        for i in range(H021_SAMPLE_COUNT):
            cmd, a0, a1 = SAMPLE_STRUCT.unpack_from(body, off + i * 6)
            samples.append({"idx": i, "cmd": cmd, "a0": a0, "a1": a1})
        signed_payload = body[: H021_HDR_BYTES + H021_SAMPLES_BYTES]
        tag = body[H021_HDR_BYTES + H021_SAMPLES_BYTES :]
        kind = "TSA2"
    elif magic == H021_MAGIC_TSF2 and msg_type == H021_MSG_TSF2 and len(body) == H021_TSF2_BYTES and sample_count == 0:
        samples = []
        signed_payload = body[:H021_HDR_BYTES]
        tag = body[H021_HDR_BYTES:]
        kind = "TSF2"
    else:
        raise ValueError("Invalid magic/msg_type/sample_count combination")

    return {
        "kind": kind,
        "proto_version": proto_ver,
        "msg_type": msg_type,
        "device_id": f"{device_id:016x}",
        "boot_id": f"{boot_id:016x}",
        "seq": seq,
        "challenge": challenge,
        "acq_status": acq_status,
        "env_temp_mc": env_mc,
        "env_rh_mrh": env_mrh,
        "flags": flags,
        "sample_count": sample_count,
        "samples": samples,
        "signed_payload": signed_payload,
        "tag": tag,
    }


class AuthenticatedReceiverState:
    def __init__(
        self,
        hmac_key: bytes,
        state_file: Path | None = None,
        log_file: Path | None = None,
        stale_sec: float = 12.0,
    ) -> None:
        if len(hmac_key) != 32:
            raise ValueError("HMAC key must be 32 bytes")
        self._key = hmac_key
        self._state_file = state_file
        self._log_file = log_file
        self._stale_sec = stale_sec
        self._lock = threading.Lock()

        # Replay tracking persisted across receiver restarts
        self._boot_last_seq: dict[str, int] = {}
        self._active_boot_id: str | None = None
        self._retired_boot_ids: set[str] = set()
        self._known_device_id: str | None = None

        # Counters & telemetry
        self._accepted_count = 0
        self._rejected_count = 0
        self._replay_count = 0
        self._auth_fail_count = 0
        self._hmac_mismatch_count = 0

        self._last_rx_ts: float | None = None
        self._last_valid_ts: float | None = None
        self._last_auth_status = "WAITING"
        self._last_hmac_result = "PENDING"
        self._last_freshness_result = "PENDING"
        self._comm_status = "WAITING"

        self._trusted_latest: dict[str, Any] = {
            "device_id": "--",
            "boot_id": "--",
            "seq": 0,
            "challenge": "0x00000000",
            "kind": "--",
            "ntc_c": None,
            "r_ntc_ohm": None,
            "ambient_c": None,
            "rh_pct": None,
            "env_valid": False,
            "delta_c": None,
            "thermal_verdict": "WAITING",
            "sensor_health": "WAITING",
            "secure_alarm_led": False,
            "acq_status": None,
        }
        self._ema_temp: float | None = None
        self._history: list[dict[str, Any]] = []
        self._rejected_events: list[dict[str, Any]] = []
        self._warming_challenge: dict[str, Any] = {
            "active": False,
            "status": "WARMING_UNCONFIRMED",
            "start_r_ohm": None,
            "samples": 0,
        }
        self._load_state()

    def _load_state(self) -> None:
        if not self._state_file or not self._state_file.exists():
            return
        try:
            if not self._state_file.is_file():
                raise ValueError("Replay state path is not a regular file")
            data = json.loads(self._state_file.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Replay state root must be a JSON object")

            bls = data.get("boot_last_seq")
            if not isinstance(bls, dict):
                raise ValueError("boot_last_seq must be a JSON object")
            parsed_bls: dict[str, int] = {}
            for k, v in bls.items():
                if not isinstance(k, str) or isinstance(v, bool) or not isinstance(v, int) or v < 0:
                    raise ValueError(f"Invalid boot_last_seq entry: {k!r}={v!r}")
                parsed_bls[k] = v

            active = data.get("active_boot_id")
            if active is not None and not isinstance(active, str):
                raise ValueError("active_boot_id must be a string or null")

            retired = data.get("retired_boot_ids")
            if not isinstance(retired, list) or not all(isinstance(x, str) for x in retired):
                raise ValueError("retired_boot_ids must be a list of strings")

            known_dev = data.get("known_device_id")
            if known_dev is not None and not isinstance(known_dev, str):
                raise ValueError("known_device_id must be a string or null")

            self._boot_last_seq = parsed_bls
            self._active_boot_id = active
            self._retired_boot_ids = set(retired)
            self._known_device_id = known_dev
        except Exception as exc:
            raise RuntimeError(
                f"Fail-closed: unreadable or corrupted replay state file {self._state_file}: {exc}"
            ) from exc

    def _save_state(self) -> None:
        if not self._state_file:
            return
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "boot_last_seq": self._boot_last_seq,
            "active_boot_id": self._active_boot_id,
            "retired_boot_ids": sorted(self._retired_boot_ids),
            "known_device_id": self._known_device_id,
        }
        tmp = self._state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self._state_file)

    def _append_log(self, entry: dict[str, Any]) -> None:
        if not self._log_file:
            return
        self._log_file.parent.mkdir(parents=True, exist_ok=True)
        with self._log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def _record_rejection(self, now: float, status: str, reason: str, parsed: dict[str, Any] | None) -> dict[str, Any]:
        self._rejected_count += 1
        if status == "REPLAY_DETECTED":
            self._replay_count += 1
        elif status == "HMAC_MISMATCH":
            self._hmac_mismatch_count += 1
            self._auth_fail_count += 1
        else:
            self._auth_fail_count += 1

        self._last_auth_status = status
        if status == "REPLAY_DETECTED":
            self._last_hmac_result = "PASS"
            self._last_freshness_result = "FAIL"
        else:
            self._last_hmac_result = "FAIL" if parsed else "NOT_EVALUATED"
            self._last_freshness_result = "NOT_EVALUATED"

        ev = {
            "ts": now,
            "time_str": time.strftime("%H:%M:%S", time.localtime(now)),
            "status": status,
            "reason": reason,
            "device_id": parsed["device_id"] if parsed else "--",
            "boot_id": parsed["boot_id"] if parsed else "--",
            "seq": parsed["seq"] if parsed else None,
            "kind": parsed["kind"] if parsed else "MALFORMED",
        }
        self._rejected_events.insert(0, ev)
        del self._rejected_events[50:]
        self._append_log({"event": "REJECTED", **ev})
        return {"accepted": False, "status": status, "reason": reason, "event": ev}

    def start_warming_challenge(self) -> dict[str, Any]:
        with self._lock:
            r0 = self._trusted_latest.get("r_ntc_ohm")
            self._warming_challenge = {
                "active": True,
                "status": "WARMING_IN_PROGRESS",
                "start_r_ohm": r0,
                "samples": 0,
            }
            return dict(self._warming_challenge)

    def reset_warming_challenge(self) -> dict[str, Any]:
        with self._lock:
            self._warming_challenge = {
                "active": False,
                "status": "WARMING_UNCONFIRMED",
                "start_r_ohm": None,
                "samples": 0,
            }
            return dict(self._warming_challenge)

    def process_frame(self, body: bytes, now: float | None = None) -> dict[str, Any]:
        ts = time.time() if now is None else float(now)
        with self._lock:
            self._last_rx_ts = ts
            self._comm_status = "ONLINE"
            try:
                parsed = parse_h021_frame(body)
            except Exception as exc:
                return self._record_rejection(ts, "AUTHENTICATION_FAILED", f"Malformed frame: {exc}", None)

            expected_tag = hmac.new(self._key, parsed["signed_payload"], hashlib.sha256).digest()
            if not hmac.compare_digest(expected_tag, parsed["tag"]):
                if self._known_device_id is not None and parsed["device_id"] == self._known_device_id:
                    return self._record_rejection(
                        ts,
                        "HMAC_MISMATCH",
                        "HMAC-SHA256 tag mismatch for enrolled device (modified payload or corrupted tag)",
                        parsed,
                    )
                return self._record_rejection(
                    ts,
                    "AUTHENTICATION_FAILED",
                    "HMAC-SHA256 verification failed (unknown/incorrect key or untrusted device)",
                    parsed,
                )

            # HMAC verified! Now enforce strict freshness / replay rules.
            boot_id = parsed["boot_id"]
            seq = int(parsed["seq"])
            if seq == 0:
                return self._record_rejection(ts, "REPLAY_DETECTED", "Invalid sequence number 0", parsed)

            if boot_id in self._retired_boot_ids:
                return self._record_rejection(
                    ts,
                    "REPLAY_DETECTED",
                    f"Packet belongs to retired boot session {boot_id}",
                    parsed,
                )

            if self._active_boot_id is None:
                self._active_boot_id = boot_id
            elif boot_id != self._active_boot_id:
                # Genuine HMAC-verified new boot session: retire the previous boot_id permanently.
                self._retired_boot_ids.add(self._active_boot_id)
                self._active_boot_id = boot_id

            last_seq = self._boot_last_seq.get(boot_id, 0)
            if seq <= last_seq:
                return self._record_rejection(
                    ts,
                    "REPLAY_DETECTED",
                    f"Stale/replayed seq {seq} <= last accepted {last_seq} for boot {boot_id}",
                    parsed,
                )

            # Accepted! Update replay window & trusted state.
            self._boot_last_seq[boot_id] = seq
            self._known_device_id = parsed["device_id"]
            self._save_state()

            self._accepted_count += 1
            self._last_valid_ts = ts
            self._last_auth_status = "AUTHENTICATED"
            self._last_hmac_result = "PASS"
            self._last_freshness_result = "PASS"

            flags = int(parsed["flags"])
            env_valid = bool(flags & FLAG_ENV_VALID)
            sec_alarm_led = bool(flags & FLAG_SECURE_ALARM_LED)
            ambient_c = round(parsed["env_temp_mc"] / 1000.0, 3) if env_valid else None
            rh_pct = round(parsed["env_rh_mrh"] / 1000.0, 3) if env_valid else None

            if parsed["kind"] == "TSF2":
                self._trusted_latest = {
                    "device_id": parsed["device_id"],
                    "boot_id": boot_id,
                    "seq": seq,
                    "challenge": f"0x{parsed['challenge']:08X}",
                    "kind": "TSF2",
                    "ntc_c": None,
                    "r_ntc_ohm": None,
                    "ambient_c": ambient_c,
                    "rh_pct": rh_pct,
                    "env_valid": env_valid,
                    "delta_c": None,
                    "thermal_verdict": "SENSOR_FAULT",
                    "sensor_health": "SENSOR_FAULT",
                    "secure_alarm_led": sec_alarm_led,
                    "acq_status": parsed["acq_status"],
                }
                entry = {"ts": ts, "status": "AUTHENTICATED", **self._trusted_latest}
                self._history.append(entry)
                del self._history[:-120]
                self._append_log({"event": "ACCEPTED", **entry})
                return {"accepted": True, "status": "AUTHENTICATED", "report": dict(self._trusted_latest)}

            # TSA2 measurement evaluation
            ev = mcu_eval_tsa2(
                parsed["samples"],
                env_valid=env_valid,
                ambient_mc=int(parsed["env_temp_mc"]),
                rh_mrh=int(parsed["env_rh_mrh"]),
                sec_alarm_led=sec_alarm_led,
            )
            ntc_c = round(ev["ntc_mc"] / 1000.0, 3) if ev["verdict"] != "SENSOR_FAULT" else None
            delta_c = round(ev["delta_mc"] / 1000.0, 3) if ntc_c is not None else None
            r_ohm = ev["r_ntc_ohm"] if ev["verdict"] != "SENSOR_FAULT" else None

            if ntc_c is not None:
                self._ema_temp = ntc_c if self._ema_temp is None else round(0.35 * ntc_c + 0.65 * self._ema_temp, 3)

            sensor_health = "NORMAL" if ev["verdict"] != "SENSOR_FAULT" else "SENSOR_FAULT"
            if self._warming_challenge["active"] and r_ohm is not None:
                if self._warming_challenge["start_r_ohm"] is None:
                    self._warming_challenge["start_r_ohm"] = r_ohm
                self._warming_challenge["samples"] += 1
                r0 = self._warming_challenge["start_r_ohm"]
                pct_drop = ((r0 - r_ohm) / r0 * 100.0) if r0 else 0.0
                if pct_drop >= 3.0:
                    self._warming_challenge["status"] = "SENSOR_RESPONSIVE"
                    self._warming_challenge["active"] = False
                elif self._warming_challenge["samples"] >= 3:
                    self._warming_challenge["status"] = "SUBSTITUTION_SUSPECTED"
                    self._warming_challenge["active"] = False
                sensor_health = self._warming_challenge["status"]
            elif self._warming_challenge["status"] in ("SENSOR_RESPONSIVE", "SUBSTITUTION_SUSPECTED") and ev["verdict"] != "SENSOR_FAULT":
                sensor_health = self._warming_challenge["status"]

            self._trusted_latest = {
                "device_id": parsed["device_id"],
                "boot_id": boot_id,
                "seq": seq,
                "challenge": f"0x{parsed['challenge']:08X}",
                "kind": "TSA2",
                "ntc_c": ntc_c,
                "ema_ntc_c": self._ema_temp,
                "r_ntc_ohm": r_ohm,
                "ambient_c": ambient_c,
                "rh_pct": rh_pct,
                "env_valid": env_valid,
                "delta_c": delta_c,
                "thermal_verdict": ev["verdict"],
                "sensor_health": sensor_health,
                "secure_alarm_led": sec_alarm_led,
                "acq_status": parsed["acq_status"],
            }
            entry = {"ts": ts, "status": "AUTHENTICATED", **self._trusted_latest}
            self._history.append(entry)
            del self._history[:-120]
            self._append_log({"event": "ACCEPTED", **entry})
            return {"accepted": True, "status": "AUTHENTICATED", "report": dict(self._trusted_latest)}

    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        ts = time.time() if now is None else float(now)
        with self._lock:
            stale = self._last_valid_ts is None or (ts - self._last_valid_ts) > self._stale_sec
            comm = "STALE_DATA" if (self._last_valid_ts is not None and stale) else self._comm_status
            return {
                "auth_status": self._last_auth_status,
                "hmac_result": self._last_hmac_result,
                "freshness_result": self._last_freshness_result,
                "communication_status": comm,
                "stale": stale,
                "accepted_count": self._accepted_count,
                "rejected_count": self._rejected_count,
                "replay_count": self._replay_count,
                "auth_failure_count": self._auth_fail_count,
                "hmac_mismatch_count": self._hmac_mismatch_count,
                "last_rx_ts": self._last_rx_ts,
                "last_valid_report_ts": self._last_valid_ts,
                "last_valid_time_str": time.strftime("%H:%M:%S", time.localtime(self._last_valid_ts)) if self._last_valid_ts else "--",
                "trusted": dict(self._trusted_latest),
                "warming_challenge": dict(self._warming_challenge),
                "history": list(self._history[-40:]),
                "rejected_events": list(self._rejected_events[:20]),
            }


def _tcp_client_loop(conn: socket.socket, state: AuthenticatedReceiverState) -> None:
    buf = b""
    with conn:
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                s = line.strip()
                if not s:
                    continue
                try:
                    raw = bytes.fromhex(s.decode("ascii"))
                    if len(raw) >= 2 and struct.unpack_from("<H", raw, 0)[0] == len(raw) - 2:
                        raw = raw[2:]
                    state.process_frame(raw)
                except Exception:
                    state.process_frame(b"")


def start_tcp_server(host: str, port: int, state: AuthenticatedReceiverState) -> socket.socket:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(8)

    def accept_loop() -> None:
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            t = threading.Thread(target=_tcp_client_loop, args=(conn, state), daemon=True)
            t.start()

    threading.Thread(target=accept_loop, daemon=True).start()
    return srv


def make_http_server(host: str, port: int, state: AuthenticatedReceiverState, dashboard_path: Path, preview: bool = False) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, obj: Any) -> None:
            data = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if self.path == "/api/status":
                self._send_json(200, state.snapshot())
            elif self.path == "/assembly":
                # Keep the existing WebGL model and camera controls. Hide all recording panels.
                cinema = Path(__file__).resolve().parents[2] / "rev05/cinema/Cinema.html"
                if not cinema.is_file():
                    self.send_error(404)
                    return
                css = """<style>
                body>header,.instrument,.health,.scope,footer,#summary,#annotation,#name,
                main>:not(.stage),body>:not(main){display:none!important}
                .stage{grid-template-columns:1fr 180px!important;min-height:98vh!important}
                .visual{min-height:380px}
                @media(max-width:960px){.stage{grid-template-columns:1fr!important}}
                </style>"""
                html = (cinema.read_text(encoding="utf-8") + css).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
            elif self.path in ("/", "/index.html"):
                html = dashboard_path.read_bytes()
                if preview:
                    html = html.replace(b"<body>", b'<body><div style="padding:9px;background:#ffce71;color:#192639;text-align:center;font-weight:bold">OFFLINE DEMO &middot; Synthetic samples and intentional duplicates</div>')
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            if self.path == "/api/warming/start":
                self._send_json(200, state.start_warming_challenge())
            elif self.path == "/api/warming/reset":
                self._send_json(200, state.reset_warming_challenge())
            else:
                self.send_error(404)

    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    ap = argparse.ArgumentParser(description="ThermoSeal H021 Authenticated Wi-Fi Receiver")
    ap.add_argument("--key-file", type=Path, required=True)
    ap.add_argument("--tcp-host", default="0.0.0.0")
    ap.add_argument("--tcp-port", type=int, default=5000)
    ap.add_argument("--http-host", default="127.0.0.1")
    ap.add_argument("--http-port", type=int, default=8090)
    ap.add_argument("--state-file", type=Path, default=Path("h021_replay_state.json"))
    ap.add_argument("--log-file", type=Path, default=Path("h021_telemetry_log.jsonl"))
    ap.add_argument("--dashboard", type=Path, default=Path(__file__).with_name("h021_authenticated_dashboard.html"))
    args = ap.parse_args()

    key = load_key_hex(args.key_file)
    state = AuthenticatedReceiverState(key, state_file=args.state_file, log_file=args.log_file)
    tcp_srv = start_tcp_server(args.tcp_host, args.tcp_port, state)
    http_srv = make_http_server(args.http_host, args.http_port, state, args.dashboard)
    print(f"H021 Authenticated Receiver listening TCP={args.tcp_host}:{args.tcp_port} HTTP=http://{args.http_host}:{args.http_port}", flush=True)
    try:
        http_srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        tcp_srv.close()
        http_srv.shutdown()


if __name__ == "__main__":
    main()

