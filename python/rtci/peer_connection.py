# Copyright 2026 Brainwires. MIT OR Apache-2.0.
"""Ergonomic asyncio WebRTC API backed by pure-Rust rtci (via librtci_ffi)."""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable

from ._ffi import (
    WAKER_CB,
    RTCIError,
    RawLib,
    decode_batch,
    encode_str,
)


@dataclass(frozen=True)
class RTCSessionDescription:
    type: str
    sdp: str


@dataclass(frozen=True)
class RTCIceCandidate:
    candidate: str
    sdp_mid: str | None = None
    sdp_m_line_index: int | None = None
    username_fragment: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"candidate": self.candidate}
        if self.sdp_mid is not None:
            d["sdpMid"] = self.sdp_mid
        if self.sdp_m_line_index is not None:
            d["sdpMLineIndex"] = self.sdp_m_line_index
        if self.username_fragment is not None:
            d["usernameFragment"] = self.username_fragment
        return d


class _EventEmitter:
    def __init__(self) -> None:
        self._listeners: dict[str, list[Callable[..., Any]]] = defaultdict(list)

    def on(self, event: str, callback: Callable[..., Any] | None = None) -> Any:
        """Register an event callback (usable as `obj.on('message', fn)` or decorator)."""
        if callback is not None:
            self._listeners[event].append(callback)
            return callback

        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._listeners[event].append(fn)
            return fn

        return decorator

    def off(self, event: str, callback: Callable[..., Any]) -> None:
        if callback in self._listeners.get(event, ()):
            self._listeners[event].remove(callback)

    def _emit(self, event: str, *args: Any) -> None:
        for fn in list(self._listeners.get(event, ())):
            res = fn(*args)
            if asyncio.iscoroutine(res):
                asyncio.get_running_loop().create_task(res)


class RTCDataChannel(_EventEmitter):
    """W3C-compatible WebRTC DataChannel over SCTP/DTLS 1.3."""

    def __init__(
        self,
        pc: RTCPeerConnection,
        handle: int,
        label: str,
        channel_id: int | None = None,
        ordered: bool = True,
        protocol: str = "",
        ready_state: str = "connecting",
    ) -> None:
        super().__init__()
        self._pc = pc
        self._handle = handle
        self.label = label
        self._id = channel_id
        self.ordered = ordered
        self.protocol = protocol
        self.ready_state = ready_state

    @property
    def id(self) -> int | None:
        if self._id is None:
            raw = self._pc._engine._lib.dc_id(
                self._pc._engine._ptr, self._pc._handle, self._handle
            )
            if raw >= 0:
                self._id = raw
        return self._id

    def send(self, data: str | bytes | bytearray | memoryview) -> int:
        """Send a UTF-8 text message or binary payload; returns buffered_amount."""
        if isinstance(data, str):
            raw = data.encode("utf-8")
            is_text = True
        else:
            raw = bytes(data)
            is_text = False
        buf = ctypes.create_string_buffer(raw, len(raw)) if raw else None
        res = self._pc._engine._lib.dc_send(
            self._pc._engine._ptr,
            self._pc._handle,
            self._handle,
            is_text,
            buf,
            len(raw),
        )
        if res < 0:
            raise self._pc._engine._lib.last_error(
                self._pc._engine._ptr, int(res)
            )
        return int(res)

    def set_buffered_amount_low_threshold(self, threshold: int) -> None:
        rc = self._pc._engine._lib.dc_set_low_threshold(
            self._pc._engine._ptr, self._pc._handle, self._handle, threshold
        )
        if rc < 0:
            raise self._pc._engine._lib.last_error(self._pc._engine._ptr, rc)

    def close(self) -> None:
        rc = self._pc._engine._lib.dc_close(
            self._pc._engine._ptr, self._pc._handle, self._handle
        )
        if rc < 0:
            raise self._pc._engine._lib.last_error(self._pc._engine._ptr, rc)
        self.ready_state = "closing"


class RTCPeerConnection(_EventEmitter):
    """W3C-compatible asyncio RTCPeerConnection backed by rtci."""

    def __init__(
        self,
        engine: Engine,
        handle: int,
    ) -> None:
        super().__init__()
        self._engine = engine
        self._handle = handle
        self._closed = False
        self._channels: dict[int, RTCDataChannel] = {}
        self._pending_ops: dict[int, asyncio.Future[None]] = {}
        self.connection_state = "new"
        self.ice_connection_state = "new"
        self.ice_gathering_state = "new"
        self.signaling_state = "stable"

    @property
    def handle(self) -> int:
        return self._handle

    def create_data_channel(
        self,
        label: str,
        *,
        ordered: bool = True,
        protocol: str = "",
        negotiated: bool = False,
        id: int | None = None,
        max_packet_life_time: int | None = None,
        max_retransmits: int | None = None,
    ) -> RTCDataChannel:
        init: dict[str, Any] = {
            "label": label,
            "ordered": ordered,
            "protocol": protocol,
            "negotiated": negotiated,
        }
        if id is not None:
            init["id"] = id
        if max_packet_life_time is not None:
            init["maxPacketLifeTime"] = max_packet_life_time
        if max_retransmits is not None:
            init["maxRetransmits"] = max_retransmits
        init_enc = encode_str(json.dumps(init))
        raw = self._engine._lib.read_out(
            self._engine._ptr,
            lambda buf, cap: self._engine._lib.pc_create_data_channel(
                self._engine._ptr, self._handle, init_enc, buf, cap
            ),
        )
        created = json.loads(raw.decode("utf-8"))
        ch = RTCDataChannel(
            self,
            handle=int(created["channel"]),
            label=label,
            channel_id=created.get("id"),
            ordered=ordered,
            protocol=protocol,
        )
        self._channels[ch._handle] = ch
        return ch

    async def create_offer(self, *, ice_restart: bool = False) -> RTCSessionDescription:
        raw = self._engine._lib.read_out(
            self._engine._ptr,
            lambda buf, cap: self._engine._lib.pc_create_offer(
                self._engine._ptr, self._handle, ice_restart, buf, cap
            ),
            initial_cap=16384,
        )
        return RTCSessionDescription(type="offer", sdp=raw.decode("utf-8"))

    async def create_answer(self) -> RTCSessionDescription:
        raw = self._engine._lib.read_out(
            self._engine._ptr,
            lambda buf, cap: self._engine._lib.pc_create_answer(
                self._engine._ptr, self._handle, buf, cap
            ),
            initial_cap=16384,
        )
        return RTCSessionDescription(type="answer", sdp=raw.decode("utf-8"))

    async def set_local_description(self, desc: RTCSessionDescription) -> None:
        rc = self._engine._lib.pc_set_local_description(
            self._engine._ptr,
            self._handle,
            encode_str(desc.type),
            encode_str(desc.sdp),
        )
        if rc < 0:
            raise self._engine._lib.last_error(self._engine._ptr, rc)

    async def set_remote_description(self, desc: RTCSessionDescription) -> None:
        op = self._engine._lib.pc_set_remote_description(
            self._engine._ptr,
            self._handle,
            encode_str(desc.type),
            encode_str(desc.sdp),
        )
        if op < 0:
            raise self._engine._lib.last_error(self._engine._ptr, op)
        fut = self._engine._loop.create_future()
        self._pending_ops[op] = fut
        await fut

    async def add_ice_candidate(self, candidate: RTCIceCandidate | dict[str, Any]) -> None:
        payload = candidate.to_dict() if isinstance(candidate, RTCIceCandidate) else candidate
        op = self._engine._lib.pc_add_ice_candidate(
            self._engine._ptr,
            self._handle,
            encode_str(json.dumps(payload)),
        )
        if op < 0:
            raise self._engine._lib.last_error(self._engine._ptr, op)
        fut = self._engine._loop.create_future()
        self._pending_ops[op] = fut
        await fut

    async def get_stats(self) -> list[dict[str, Any]]:
        raw = self._engine._lib.read_out(
            self._engine._ptr,
            lambda buf, cap: self._engine._lib.pc_get_stats(
                self._engine._ptr, self._handle, 0, False, False, buf, cap
            ),
            initial_cap=32768,
        )
        return json.loads(raw.decode("utf-8"))

    def selected_pair(self) -> tuple[str, str, str] | None:
        raw = self._engine._lib.read_out(
            self._engine._ptr,
            lambda buf, cap: self._engine._lib.pc_selected_pair(
                self._engine._ptr, self._handle, buf, cap
            ),
        )
        val = json.loads(raw.decode("utf-8"))
        return tuple(val) if val is not None else None

    def add_transceiver(
        self,
        kind: str,
        *,
        direction: str = "sendrecv",
    ) -> int:
        arg = json.dumps({"kind": kind, "direction": direction})
        key = self._engine._lib.pc_add_transceiver(
            self._engine._ptr, self._handle, encode_str(arg)
        )
        if key < 0:
            raise self._engine._lib.last_error(self._engine._ptr, key)
        return key

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.connection_state = "closed"
        rc = self._engine._lib.pc_close(self._engine._ptr, self._handle)
        if rc < 0:
            raise self._engine._lib.last_error(self._engine._ptr, rc)

    def _dispatch(self, event: dict[str, Any] | None, payload: bytes) -> None:
        if event is None:
            for fut in self._pending_ops.values():
                if not fut.done():
                    fut.set_exception(RTCIError(-4, "peer connection closed"))
            self._pending_ops.clear()
            self._emit("closed")
            return

        kind = event.get("type")
        if kind == "opdone":
            op = int(event["op"])
            fut = self._pending_ops.pop(op, None)
            if fut is not None and not fut.done():
                err = event.get("error")
                if err:
                    fut.set_exception(
                        RTCIError(-5, f"{err.get('kind')}: {err.get('message')}")
                    )
                else:
                    fut.set_result(None)
        elif kind == "icecandidate":
            cand = RTCIceCandidate(
                candidate=event.get("candidate", ""),
                sdp_mid=event.get("sdpMid"),
                sdp_m_line_index=event.get("sdpMLineIndex"),
                username_fragment=event.get("usernameFragment"),
            )
            self._emit("icecandidate", cand)
        elif kind == "icegatheringstatechange":
            self.ice_gathering_state = event.get("state", self.ice_gathering_state)
            self._emit("icegatheringstatechange", self.ice_gathering_state)
        elif kind == "iceconnectionstatechange":
            self.ice_connection_state = event.get("state", self.ice_connection_state)
            self._emit("iceconnectionstatechange", self.ice_connection_state)
        elif kind == "connectionstatechange":
            self.connection_state = event.get("state", self.connection_state)
            self._emit("connectionstatechange", self.connection_state)
        elif kind == "signalingstatechange":
            self.signaling_state = event.get("state", self.signaling_state)
            self._emit("signalingstatechange", self.signaling_state)
        elif kind == "dcopen":
            ch_handle = int(event["channel"])
            ch = self._channels.get(ch_handle)
            if ch is None:
                ch = RTCDataChannel(
                    self,
                    handle=ch_handle,
                    label=event.get("label", ""),
                    channel_id=event.get("id"),
                    ordered=bool(event.get("ordered", True)),
                    protocol=event.get("protocol", ""),
                    ready_state="open",
                )
                self._channels[ch_handle] = ch
                self._emit("datachannel", ch)
            else:
                if event.get("id") is not None:
                    ch._id = int(event["id"])
                ch.ready_state = "open"
                ch._emit("open")
        elif kind == "dcclose":
            ch_handle = int(event["channel"])
            ch = self._channels.get(ch_handle)
            if ch is not None:
                ch.ready_state = "closed"
                ch._emit("close")
        elif kind == "dcmessage":
            ch_handle = int(event["channel"])
            ch = self._channels.get(ch_handle)
            if ch is not None:
                msg: str | bytes = (
                    payload.decode("utf-8") if event.get("text") else payload
                )
                ch._emit("message", msg)
        elif kind in ("track", "rtp", "mediaframe", "encodedframe"):
            self._emit(kind, event, payload)
        else:
            self._emit(str(kind), event)


class RTCIceTransport(_EventEmitter):
    """Standalone ICE transport (RFC 8445) backed by rtci."""

    def __init__(self, engine: Engine, handle: int) -> None:
        super().__init__()
        self._engine = engine
        self._handle = handle
        self.state = "new"

    def local_parameters(self) -> tuple[str, str]:
        raw = self._engine._lib.read_out(
            self._engine._ptr,
            lambda buf, cap: self._engine._lib.ice_local_parameters(
                self._engine._ptr, self._handle, buf, cap
            ),
        )
        ufrag, pwd = json.loads(raw.decode("utf-8"))
        return str(ufrag), str(pwd)

    def gather(
        self,
        ice_servers: list[dict[str, Any]] | None = None,
        *,
        relay_only: bool = False,
    ) -> None:
        rc = self._engine._lib.ice_gather(
            self._engine._ptr,
            self._handle,
            encode_str(json.dumps(ice_servers or [])),
            relay_only,
        )
        if rc < 0:
            raise self._engine._lib.last_error(self._engine._ptr, rc)

    def start(self, ufrag: str, pwd: str, *, controlling: bool = True) -> None:
        rc = self._engine._lib.ice_start(
            self._engine._ptr,
            self._handle,
            encode_str(ufrag),
            encode_str(pwd),
            controlling,
        )
        if rc < 0:
            raise self._engine._lib.last_error(self._engine._ptr, rc)

    def add_remote_candidate(self, candidate: str) -> None:
        rc = self._engine._lib.ice_add_remote_candidate(
            self._engine._ptr, self._handle, encode_str(candidate)
        )
        if rc < 0:
            raise self._engine._lib.last_error(self._engine._ptr, rc)

    def selected_pair(self) -> Any:
        raw = self._engine._lib.read_out(
            self._engine._ptr,
            lambda buf, cap: self._engine._lib.ice_selected_pair(
                self._engine._ptr, self._handle, buf, cap
            ),
        )
        return json.loads(raw.decode("utf-8"))

    def stop(self) -> None:
        rc = self._engine._lib.ice_stop(self._engine._ptr, self._handle)
        if rc < 0:
            raise self._engine._lib.last_error(self._engine._ptr, rc)

    def _dispatch(self, event: dict[str, Any] | None, _payload: bytes) -> None:
        if event is None:
            self._emit("closed")
            return
        kind = event.get("type")
        if kind == "statechange":
            self.state = event.get("state", self.state)
        self._emit(str(kind), event)


class Engine:
    """Asyncio-integrated rtci WebRTC engine.

    Runs the pure-Rust tokio reactor on its own background thread and wakes the
    Python asyncio event loop via `loop.call_soon_threadsafe` whenever events
    arrive — zero polling overhead.
    """

    def __init__(
        self,
        *,
        lib_path: str | os.PathLike[str] | None = None,
        log_level: str | None = None,
        shared: bool = False,
        net_gate: Callable[[dict[str, Any]], bool] | None = None,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self._lib = RawLib(lib_path)
        self._loop = loop or asyncio.get_running_loop()
        self._net_gate = net_gate or (lambda _req: True)
        opts = {"logLevel": log_level} if log_level else {}
        encoded = encode_str(json.dumps(opts))
        self._ptr = (
            self._lib.engine_shared(encoded)
            if shared
            else self._lib.engine_new(encoded)
        )
        if not self._ptr or self._lib.engine_is_poisoned(self._ptr):
            raise self._lib.last_error(self._ptr, -10)

        self._peers: dict[int, RTCPeerConnection] = {}
        self._ices: dict[int, RTCIceTransport] = {}
        self._closed = False

        rc = self._lib.engine_gate_attach(self._ptr)
        if rc < 0:
            raise self._lib.last_error(self._ptr, rc)

        # Keep strong reference to C callback for engine lifetime.
        def _on_wake(_engine_id: int) -> None:
            if not self._closed and not self._loop.is_closed():
                self._loop.call_soon_threadsafe(self._drain_all)

        self._waker_cb = WAKER_CB(_on_wake)
        self._lib.engine_set_waker(self._ptr, self._waker_cb)

    @property
    def build_id(self) -> str:
        return self._lib.get_build_id()

    def create_peer_connection(
        self,
        *,
        ice_servers: list[dict[str, Any]] | None = None,
        ice_transport_policy: str = "all",
        bundle_policy: str = "balanced",
        certificates: list[int] | None = None,
    ) -> RTCPeerConnection:
        cfg: dict[str, Any] = {
            "iceServers": ice_servers or [],
            "iceTransportPolicy": ice_transport_policy,
            "bundlePolicy": bundle_policy,
        }
        if certificates:
            cfg["certificates"] = certificates
        handle = self._lib.pc_create(self._ptr, encode_str(json.dumps(cfg)))
        if handle < 0:
            raise self._lib.last_error(self._ptr, handle)
        pc = RTCPeerConnection(self, handle)
        self._peers[handle] = pc
        return pc

    def create_ice_transport(self) -> RTCIceTransport:
        handle = self._lib.ice_create(self._ptr)
        if handle < 0:
            raise self._lib.last_error(self._ptr, handle)
        ice = RTCIceTransport(self, handle)
        self._ices[handle] = ice
        return ice

    def capabilities(self, kind: str, *, sender: bool = True) -> dict[str, Any] | None:
        raw = self._lib.read_out(
            self._ptr,
            lambda buf, cap: self._lib.capabilities(
                self._ptr, encode_str(kind), sender, buf, cap
            ),
            initial_cap=8192,
        )
        return json.loads(raw.decode("utf-8"))

    def generate_certificate(
        self,
        algorithm: dict[str, Any] | None = None,
        *,
        expires_in_seconds: float = 86400.0,
    ) -> dict[str, Any]:
        alg = algorithm or {"name": "ECDSA", "namedCurve": "P-256"}
        expires_ms = (time.time() + expires_in_seconds) * 1000.0
        buf = ctypes.create_string_buffer(4096)
        n = self._lib.generate_certificate(
            self._ptr, encode_str(json.dumps(alg)), expires_ms, buf, 4096
        )
        if n < 0:
            raise self._lib.last_error(self._ptr, n)
        info = json.loads(buf.raw[:n].decode("utf-8"))
        if "error" in info:
            raise RTCIError(int(info["error"]), str(info.get("message", "")))
        return info

    def certificate_to_pem(self, cert_id: int) -> str:
        raw = self._lib.read_out(
            self._ptr,
            lambda buf, cap: self._lib.certificate_to_pem(
                self._ptr, cert_id, buf, cap
            ),
        )
        return raw.decode("utf-8")

    def certificate_from_pem(self, pem: str) -> dict[str, Any]:
        raw = self._lib.read_out(
            self._ptr,
            lambda buf, cap: self._lib.certificate_from_pem(
                self._ptr, encode_str(pem), buf, cap
            ),
        )
        return json.loads(raw.decode("utf-8"))

    def certificate_drop(self, cert_id: int) -> None:
        self._lib.certificate_drop(self._ptr, cert_id)

    def _drain_all(self) -> None:
        if self._closed or not self._ptr:
            return
        while True:
            size = self._lib.engine_drain_size(self._ptr, 0)
            if size == 0:
                return
            buf = ctypes.create_string_buffer(size)
            n = self._lib.engine_drain(self._ptr, buf, size)
            if n <= 0:
                return
            for rec in decode_batch(buf.raw[:n]):
                if rec.handle == 0 and rec.event and rec.event.get("type") == "gaterequest":
                    ticket = int(rec.event["ticket"])
                    allow = bool(self._net_gate(rec.event))
                    self._lib.engine_gate_answer(
                        self._ptr,
                        ticket,
                        allow,
                        encode_str("" if allow else "denied by Python net_gate"),
                    )
                elif rec.handle in self._peers:
                    pc = self._peers[rec.handle]
                    pc._dispatch(rec.event, rec.payload)
                    if rec.event is None:
                        self._peers.pop(rec.handle, None)
                elif rec.handle in self._ices:
                    ice = self._ices[rec.handle]
                    ice._dispatch(rec.event, rec.payload)
                    if rec.event is None:
                        self._ices.pop(rec.handle, None)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._ptr:
            self._lib.engine_clear_waker(self._ptr)
            self._lib.engine_drop(self._ptr)
            self._ptr = None

    def __enter__(self) -> Engine:
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.close()

    async def __aenter__(self) -> Engine:
        return self

    async def __aexit__(self, *_exc: Any) -> None:
        self.close()
