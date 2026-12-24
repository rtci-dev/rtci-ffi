# Copyright 2026 Brainwires. MIT OR Apache-2.0.
"""Low-level ctypes bindings for librtci_ffi (zero external dependencies)."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

# Error codes matching src/error.rs
ERR_TYPE = -1
ERR_SYNTAX = -2
ERR_INVALID_ACCESS = -3
ERR_INVALID_STATE = -4
ERR_OPERATION = -5
ERR_INVALID_MODIFICATION = -6
ERR_NOT_SUPPORTED = -7
ERR_NOT_CAPABLE = -8
ERR_BAD_RESOURCE = -9
ERR_POISONED = -10
ERR_INTERNAL = -11

ERROR_NAMES = {
    ERR_TYPE: "TypeError",
    ERR_SYNTAX: "SyntaxError",
    ERR_INVALID_ACCESS: "InvalidAccessError",
    ERR_INVALID_STATE: "InvalidStateError",
    ERR_OPERATION: "OperationError",
    ERR_INVALID_MODIFICATION: "InvalidModificationError",
    ERR_NOT_SUPPORTED: "NotSupportedError",
    ERR_NOT_CAPABLE: "NotCapable",
    ERR_BAD_RESOURCE: "BadResource",
    ERR_POISONED: "EnginePoisoned",
    ERR_INTERNAL: "InternalError",
}


class RTCIError(RuntimeError):
    """Error raised across the rtci-ffi C boundary."""

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.kind = ERROR_NAMES.get(code, f"Error({code})")
        super().__init__(f"{self.kind}: {message}")


@dataclass(frozen=True)
class EventRecord:
    """One decoded event from `Engine.drain()`."""

    handle: int
    event: dict[str, Any] | None
    payload: bytes


def _lib_filenames() -> list[str]:
    sys_name = platform.system()
    machine = platform.machine().lower()
    arch_map = {
        "arm64": "aarch64",
        "aarch64": "aarch64",
        "x86_64": "x86_64",
        "amd64": "x86_64",
    }
    arch = arch_map.get(machine, machine)
    if sys_name == "Darwin":
        return [
            f"rtci_ffi.{arch}-apple-darwin.dylib",
            "librtci_ffi.dylib",
        ]
    if sys_name == "Windows":
        return [
            f"rtci_ffi.{arch}-pc-windows-msvc.dll",
            "rtci_ffi.dll",
        ]
    return [
        f"rtci_ffi.{arch}-unknown-linux-gnu.so",
        "librtci_ffi.so",
    ]


def find_library(explicit_path: str | os.PathLike[str] | None = None) -> Path:
    """Locate the prebuilt or locally compiled librtci_ffi shared library."""
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path))
    env_path = os.environ.get("RTCI_FFI_LIB")
    if env_path:
        candidates.append(Path(env_path))

    here = Path(__file__).resolve().parent
    repo_root = here.parent.parent
    names = _lib_filenames()
    search_dirs = [
        here,
        here / "lib",
        repo_root / "bindings",
        repo_root / "target" / "release",
        repo_root / "target" / "debug",
        Path.cwd(),
    ]
    for d in search_dirs:
        for name in names:
            candidates.append(d / name)

    for path in candidates:
        if path.is_file():
            return path
    searched = ", ".join(str(p) for p in candidates[:8])
    raise FileNotFoundError(
        f"Could not locate librtci_ffi shared library. Set RTCI_FFI_LIB or build with `cargo build --release`. Searched: {searched}"
    )


def encode_str(value: str) -> bytes:
    """Encode a string in dodo-bindgen JsStr format: u64_le byte len + UTF-8."""
    raw = value.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def decode_batch(data: bytes) -> list[EventRecord]:
    """Decode the little-endian event batch returned by Engine.drain()."""
    if len(data) < 4:
        return []
    (count,) = struct.unpack_from("<I", data, 0)
    offset = 4
    out: list[EventRecord] = []
    for _ in range(count):
        handle, json_len = struct.unpack_from("<II", data, offset)
        offset += 8
        json_bytes = data[offset : offset + json_len]
        offset += json_len
        (bin_len,) = struct.unpack_from("<I", data, offset)
        offset += 4
        payload = data[offset : offset + bin_len]
        offset += bin_len
        parsed = json.loads(json_bytes.decode("utf-8"))
        out.append(EventRecord(handle=handle, event=parsed, payload=payload))
    return out


WAKER_CB = ctypes.CFUNCTYPE(None, ctypes.c_uint32)


class RawLib:
    """Typed ctypes bindings around all exported __dodo_rtci_ffi_* symbols."""

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self.path = find_library(path)
        self.cdll = ctypes.CDLL(str(self.path))
        self._bind()

    def _fn(self, name: str, argtypes: list[Any], restype: Any) -> Any:
        fn = getattr(self.cdll, name)
        fn.argtypes = argtypes
        fn.restype = restype
        return fn

    def _bind(self) -> None:
        vp = ctypes.c_void_p
        cp = ctypes.c_char_p
        u32 = ctypes.c_uint32
        i32 = ctypes.c_int32
        f64 = ctypes.c_double
        b = ctypes.c_bool

        self.build_id = self._fn("__dodo_rtci_ffi_build_id", [vp, u32], i32)
        self.engine_new = self._fn("__dodo_rtci_ffi_Engine_new", [cp], vp)
        self.engine_shared = self._fn("__dodo_rtci_ffi_Engine_shared", [cp], vp)
        self.engine_drop = self._fn("__dodo_rtci_ffi_Engine_drop", [vp], None)
        self.engine_id = self._fn("__dodo_rtci_ffi_Engine_id", [vp], u32)
        self.engine_is_poisoned = self._fn(
            "__dodo_rtci_ffi_Engine_is_poisoned", [vp], b
        )
        self.engine_last_error_code = self._fn(
            "__dodo_rtci_ffi_Engine_last_error_code", [vp], i32
        )
        self.engine_last_error = self._fn(
            "__dodo_rtci_ffi_Engine_last_error", [vp, vp, u32], i32
        )
        self.engine_take_result = self._fn(
            "__dodo_rtci_ffi_Engine_take_result", [vp, vp, u32], i32
        )
        self.engine_set_log_level = self._fn(
            "__dodo_rtci_ffi_Engine_set_log_level", [vp, cp], i32
        )

        # Events
        self.engine_set_waker = self._fn(
            "__dodo_rtci_ffi_Engine_set_waker", [vp, WAKER_CB], None
        )
        self.engine_clear_waker = self._fn(
            "__dodo_rtci_ffi_Engine_clear_waker", [vp], None
        )
        self.engine_drain_size = self._fn(
            "__dodo_rtci_ffi_Engine_drain_size", [vp, u32], u32
        )
        self.engine_drain = self._fn(
            "__dodo_rtci_ffi_Engine_drain", [vp, vp, u32], i32
        )
        self.engine_pending = self._fn(
            "__dodo_rtci_ffi_Engine_pending", [vp], u32
        )
        self.engine_wait = self._fn(
            "__dodo_rtci_ffi_Engine_wait", [vp, u32], u32
        )

        # Gate
        self.engine_gate_attach = self._fn(
            "__dodo_rtci_ffi_Engine_gate_attach", [vp], i32
        )
        self.engine_gate_answer = self._fn(
            "__dodo_rtci_ffi_Engine_gate_answer", [vp, u32, b, cp], i32
        )

        # PeerConnection
        self.pc_create = self._fn("__dodo_rtci_ffi_Engine_pc_create", [vp, cp], i32)
        self.pc_create_offer = self._fn(
            "__dodo_rtci_ffi_Engine_pc_create_offer", [vp, u32, b, vp, u32], i32
        )
        self.pc_create_answer = self._fn(
            "__dodo_rtci_ffi_Engine_pc_create_answer", [vp, u32, vp, u32], i32
        )
        self.pc_set_local_description = self._fn(
            "__dodo_rtci_ffi_Engine_pc_set_local_description",
            [vp, u32, cp, cp],
            i32,
        )
        self.pc_set_remote_description = self._fn(
            "__dodo_rtci_ffi_Engine_pc_set_remote_description",
            [vp, u32, cp, cp],
            i32,
        )
        self.pc_add_ice_candidate = self._fn(
            "__dodo_rtci_ffi_Engine_pc_add_ice_candidate", [vp, u32, cp], i32
        )
        self.pc_descriptions = self._fn(
            "__dodo_rtci_ffi_Engine_pc_descriptions", [vp, u32, vp, u32], i32
        )
        self.pc_create_data_channel = self._fn(
            "__dodo_rtci_ffi_Engine_pc_create_data_channel",
            [vp, u32, cp, vp, u32],
            i32,
        )
        self.pc_get_stats = self._fn(
            "__dodo_rtci_ffi_Engine_pc_get_stats",
            [vp, u32, u32, b, b, vp, u32],
            i32,
        )
        self.pc_close = self._fn("__dodo_rtci_ffi_Engine_pc_close", [vp, u32], i32)
        self.pc_selected_pair = self._fn(
            "__dodo_rtci_ffi_Engine_pc_selected_pair", [vp, u32, vp, u32], i32
        )
        self.pc_ice_selected_pair = self._fn(
            "__dodo_rtci_ffi_Engine_pc_ice_selected_pair", [vp, u32, vp, u32], i32
        )
        self.pc_set_ice_servers = self._fn(
            "__dodo_rtci_ffi_Engine_pc_set_ice_servers", [vp, u32, cp], i32
        )
        self.pc_add_transceiver = self._fn(
            "__dodo_rtci_ffi_Engine_pc_add_transceiver", [vp, u32, cp], i32
        )
        self.pc_transceivers = self._fn(
            "__dodo_rtci_ffi_Engine_pc_transceivers", [vp, u32, vp, u32], i32
        )

        # DataChannel
        self.dc_send = self._fn(
            "__dodo_rtci_ffi_Engine_dc_send", [vp, u32, u32, b, vp, u32], f64
        )
        self.dc_id = self._fn("__dodo_rtci_ffi_Engine_dc_id", [vp, u32, u32], i32)
        self.dc_set_low_threshold = self._fn(
            "__dodo_rtci_ffi_Engine_dc_set_low_threshold",
            [vp, u32, u32, u32],
            i32,
        )
        self.dc_close = self._fn(
            "__dodo_rtci_ffi_Engine_dc_close", [vp, u32, u32], i32
        )

        # Media senders / receivers
        self.sender_write_rtp = self._fn(
            "__dodo_rtci_ffi_Engine_sender_write_rtp",
            [vp, u32, u32, vp, u32],
            i32,
        )
        self.sender_write_frame = self._fn(
            "__dodo_rtci_ffi_Engine_sender_write_frame",
            [vp, u32, u32, vp, u32, f64],
            i32,
        )
        self.receiver_read_rtp = self._fn(
            "__dodo_rtci_ffi_Engine_receiver_read_rtp", [vp, u32, u32, b], i32
        )
        self.receiver_read_frames = self._fn(
            "__dodo_rtci_ffi_Engine_receiver_read_frames", [vp, u32, u32, b], i32
        )
        self.receiver_request_key_frame = self._fn(
            "__dodo_rtci_ffi_Engine_receiver_request_key_frame",
            [vp, u32, u32],
            i32,
        )

        # Standalone ICE
        self.ice_create = self._fn("__dodo_rtci_ffi_Engine_ice_create", [vp], i32)
        self.ice_local_parameters = self._fn(
            "__dodo_rtci_ffi_Engine_ice_local_parameters", [vp, u32, vp, u32], i32
        )
        self.ice_gather = self._fn(
            "__dodo_rtci_ffi_Engine_ice_gather", [vp, u32, cp, b], i32
        )
        self.ice_start = self._fn(
            "__dodo_rtci_ffi_Engine_ice_start", [vp, u32, cp, cp, b], i32
        )
        self.ice_add_remote_candidate = self._fn(
            "__dodo_rtci_ffi_Engine_ice_add_remote_candidate", [vp, u32, cp], i32
        )
        self.ice_selected_pair = self._fn(
            "__dodo_rtci_ffi_Engine_ice_selected_pair", [vp, u32, vp, u32], i32
        )
        self.ice_stop = self._fn("__dodo_rtci_ffi_Engine_ice_stop", [vp, u32], i32)

        # Certificates, capabilities, networks
        self.generate_certificate = self._fn(
            "__dodo_rtci_ffi_Engine_generate_certificate",
            [vp, cp, f64, vp, u32],
            i32,
        )
        self.certificate_to_pem = self._fn(
            "__dodo_rtci_ffi_Engine_certificate_to_pem", [vp, u32, vp, u32], i32
        )
        self.certificate_from_pem = self._fn(
            "__dodo_rtci_ffi_Engine_certificate_from_pem", [vp, cp, vp, u32], i32
        )
        self.certificate_drop = self._fn(
            "__dodo_rtci_ffi_Engine_certificate_drop", [vp, u32], None
        )
        self.capabilities = self._fn(
            "__dodo_rtci_ffi_Engine_capabilities", [vp, cp, b, vp, u32], i32
        )
        self.network_create = self._fn(
            "__dodo_rtci_ffi_Engine_network_create", [vp, cp, vp, u32], i32
        )
        self.network_addresses = self._fn(
            "__dodo_rtci_ffi_Engine_network_addresses", [vp, u32, vp, u32], i32
        )
        self.network_close = self._fn(
            "__dodo_rtci_ffi_Engine_network_close", [vp, u32], i32
        )

    def read_out(
        self,
        engine_ptr: Any,
        call: Callable[[Any, int], int],
        initial_cap: int = 4096,
    ) -> bytes:
        """Invoke an OutBuf function, automatically calling take_result if oversized."""
        buf = ctypes.create_string_buffer(initial_cap)
        n = call(buf, initial_cap)
        if n < 0:
            raise self.last_error(engine_ptr, n)
        if n <= initial_cap:
            return buf.raw[:n]
        big = ctypes.create_string_buffer(n)
        n2 = self.engine_take_result(engine_ptr, big, n)
        if n2 < 0:
            raise self.last_error(engine_ptr, n2)
        return big.raw[:n2]

    def last_error(self, engine_ptr: Any, fallback_code: int) -> RTCIError:
        if not engine_ptr:
            return RTCIError(fallback_code, "engine call failed")
        code = self.engine_last_error_code(engine_ptr) or fallback_code
        buf = ctypes.create_string_buffer(1024)
        n = self.engine_last_error(engine_ptr, buf, 1024)
        if n > 1024:
            big = ctypes.create_string_buffer(n)
            n = self.engine_take_result(engine_ptr, big, n)
            msg = big.raw[: max(n, 0)].decode("utf-8", errors="replace")
        elif n > 0:
            msg = buf.raw[:n].decode("utf-8", errors="replace")
        else:
            msg = ""
        return RTCIError(code, msg)

    def get_build_id(self) -> str:
        buf = ctypes.create_string_buffer(128)
        n = self.build_id(buf, 128)
        if n < 0:
            raise RTCIError(n, "build_id failed")
        return buf.raw[:n].decode("utf-8")
