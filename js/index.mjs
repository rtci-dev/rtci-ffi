// Copyright 2026 Brainwires. MIT OR Apache-2.0.
// Native JS/TS wrapper for librtci_ffi supporting Bun (`bun:ffi`, zero deps)
// and Node.js (`koffi` optional peer dependency).

import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const encoder = new TextEncoder();
const decoder = new TextDecoder();

export function encodeJsStr(value) {
  const utf8 = encoder.encode(value);
  const out = new Uint8Array(8 + utf8.length);
  new DataView(out.buffer).setBigUint64(0, BigInt(utf8.length), true);
  out.set(utf8, 8);
  return out;
}

export function decodeBatch(buf) {
  const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  if (bytes.byteLength < 4) return [];
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const count = view.getUint32(0, true);
  let off = 4;
  const out = [];
  for (let i = 0; i < count; i++) {
    const handle = view.getUint32(off, true);
    const jsonLen = view.getUint32(off + 4, true);
    off += 8;
    const jsonStr = decoder.decode(bytes.subarray(off, off + jsonLen));
    off += jsonLen;
    const binLen = view.getUint32(off, true);
    off += 4;
    const payload = bytes.slice(off, off + binLen);
    off += binLen;
    out.push({ handle, event: JSON.parse(jsonStr), payload });
  }
  return out;
}

export function findLibrary(explicitPath) {
  const candidates = [];
  if (explicitPath) candidates.push(resolve(explicitPath));
  if (process.env.RTCI_FFI_LIB) candidates.push(resolve(process.env.RTCI_FFI_LIB));
  const arch = process.arch === "arm64" ? "aarch64" : "x86_64";
  const names =
    process.platform === "darwin"
      ? [`rtci_ffi.${arch}-apple-darwin.dylib`, "librtci_ffi.dylib"]
      : process.platform === "win32"
        ? [`rtci_ffi.${arch}-pc-windows-msvc.dll`, "rtci_ffi.dll"]
        : [`rtci_ffi.${arch}-unknown-linux-gnu.so`, "librtci_ffi.so"];
  const root = resolve(__dirname, "..");
  for (const dir of [
    __dirname,
    join(root, "bindings"),
    join(root, "target", "release"),
    join(root, "target", "debug"),
  ]) {
    for (const n of names) candidates.push(join(dir, n));
  }
  for (const p of candidates) {
    if (existsSync(p)) return p;
  }
  throw new Error(
    `Could not find librtci_ffi. Set RTCI_FFI_LIB or run \`cargo build --release\`. Checked: ${candidates.slice(0, 6).join(", ")}`
  );
}

async function loadRawSymbols(libPath) {
  if (typeof globalThis.Bun !== "undefined") {
    const { dlopen, FFIType } = await import("bun:ffi");
    const lib = dlopen(libPath, {
      __dodo_rtci_ffi_build_id: { args: [FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_new: { args: [FFIType.ptr], returns: FFIType.ptr },
      __dodo_rtci_ffi_Engine_drop: { args: [FFIType.ptr], returns: FFIType.void },
      __dodo_rtci_ffi_Engine_is_poisoned: { args: [FFIType.ptr], returns: FFIType.bool },
      __dodo_rtci_ffi_Engine_last_error_code: { args: [FFIType.ptr], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_last_error: { args: [FFIType.ptr, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_take_result: { args: [FFIType.ptr, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_drain_size: { args: [FFIType.ptr, FFIType.u32], returns: FFIType.u32 },
      __dodo_rtci_ffi_Engine_drain: { args: [FFIType.ptr, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_wait: { args: [FFIType.ptr, FFIType.u32], returns: FFIType.u32 },
      __dodo_rtci_ffi_Engine_gate_attach: { args: [FFIType.ptr], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_gate_answer: { args: [FFIType.ptr, FFIType.u32, FFIType.bool, FFIType.ptr], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_create: { args: [FFIType.ptr, FFIType.ptr], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_close: { args: [FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_create_offer: { args: [FFIType.ptr, FFIType.u32, FFIType.bool, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_create_answer: { args: [FFIType.ptr, FFIType.u32, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_set_local_description: { args: [FFIType.ptr, FFIType.u32, FFIType.ptr, FFIType.ptr], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_set_remote_description: { args: [FFIType.ptr, FFIType.u32, FFIType.ptr, FFIType.ptr], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_add_ice_candidate: { args: [FFIType.ptr, FFIType.u32, FFIType.ptr], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_pc_create_data_channel: { args: [FFIType.ptr, FFIType.u32, FFIType.ptr, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_dc_send: { args: [FFIType.ptr, FFIType.u32, FFIType.u32, FFIType.bool, FFIType.ptr, FFIType.u32], returns: FFIType.f64 },
      __dodo_rtci_ffi_Engine_pc_get_stats: { args: [FFIType.ptr, FFIType.u32, FFIType.u32, FFIType.bool, FFIType.bool, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
      __dodo_rtci_ffi_Engine_capabilities: { args: [FFIType.ptr, FFIType.ptr, FFIType.bool, FFIType.ptr, FFIType.u32], returns: FFIType.i32 },
    });
    return lib.symbols;
  }

  let koffi;
  try {
    koffi = (await import("koffi")).default;
  } catch {
    throw new Error(
      "On Node.js, install the optional peer dependency `npm install koffi` (on Bun, `bun:ffi` is built-in with zero deps)."
    );
  }
  const lib = koffi.load(libPath);
  const voidPtr = "void *";
  return {
    __dodo_rtci_ffi_build_id: lib.func("int32 __dodo_rtci_ffi_build_id(uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_new: lib.func("void * __dodo_rtci_ffi_Engine_new(const uint8 *opts)"),
    __dodo_rtci_ffi_Engine_drop: lib.func("void __dodo_rtci_ffi_Engine_drop(void *eng)"),
    __dodo_rtci_ffi_Engine_is_poisoned: lib.func("bool __dodo_rtci_ffi_Engine_is_poisoned(void *eng)"),
    __dodo_rtci_ffi_Engine_last_error_code: lib.func("int32 __dodo_rtci_ffi_Engine_last_error_code(void *eng)"),
    __dodo_rtci_ffi_Engine_last_error: lib.func("int32 __dodo_rtci_ffi_Engine_last_error(void *eng, uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_take_result: lib.func("int32 __dodo_rtci_ffi_Engine_take_result(void *eng, uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_drain_size: lib.func("uint32 __dodo_rtci_ffi_Engine_drain_size(void *eng, uint32 max)"),
    __dodo_rtci_ffi_Engine_drain: lib.func("int32 __dodo_rtci_ffi_Engine_drain(void *eng, uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_wait: lib.func("uint32 __dodo_rtci_ffi_Engine_wait(void *eng, uint32 ms)"),
    __dodo_rtci_ffi_Engine_gate_attach: lib.func("int32 __dodo_rtci_ffi_Engine_gate_attach(void *eng)"),
    __dodo_rtci_ffi_Engine_gate_answer: lib.func("int32 __dodo_rtci_ffi_Engine_gate_answer(void *eng, uint32 ticket, bool allow, const uint8 *msg)"),
    __dodo_rtci_ffi_Engine_pc_create: lib.func("int32 __dodo_rtci_ffi_Engine_pc_create(void *eng, const uint8 *cfg)"),
    __dodo_rtci_ffi_Engine_pc_close: lib.func("int32 __dodo_rtci_ffi_Engine_pc_close(void *eng, uint32 pc)"),
    __dodo_rtci_ffi_Engine_pc_create_offer: lib.func("int32 __dodo_rtci_ffi_Engine_pc_create_offer(void *eng, uint32 pc, bool restart, uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_pc_create_answer: lib.func("int32 __dodo_rtci_ffi_Engine_pc_create_answer(void *eng, uint32 pc, uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_pc_set_local_description: lib.func("int32 __dodo_rtci_ffi_Engine_pc_set_local_description(void *eng, uint32 pc, const uint8 *kind, const uint8 *sdp)"),
    __dodo_rtci_ffi_Engine_pc_set_remote_description: lib.func("int32 __dodo_rtci_ffi_Engine_pc_set_remote_description(void *eng, uint32 pc, const uint8 *kind, const uint8 *sdp)"),
    __dodo_rtci_ffi_Engine_pc_add_ice_candidate: lib.func("int32 __dodo_rtci_ffi_Engine_pc_add_ice_candidate(void *eng, uint32 pc, const uint8 *cand)"),
    __dodo_rtci_ffi_Engine_pc_create_data_channel: lib.func("int32 __dodo_rtci_ffi_Engine_pc_create_data_channel(void *eng, uint32 pc, const uint8 *init, uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_dc_send: lib.func("double __dodo_rtci_ffi_Engine_dc_send(void *eng, uint32 pc, uint32 ch, bool text, const uint8 *data, uint32 len)"),
    __dodo_rtci_ffi_Engine_pc_get_stats: lib.func("int32 __dodo_rtci_ffi_Engine_pc_get_stats(void *eng, uint32 pc, uint32 key, bool sel, bool sender, uint8 *out, uint32 cap)"),
    __dodo_rtci_ffi_Engine_capabilities: lib.func(`int32 __dodo_rtci_ffi_Engine_capabilities(${voidPtr} eng, const uint8 *kind, bool sender, uint8 *out, uint32 cap)`),
  };
}

export class RtciNativeEngine {
  constructor(sym, ptr) {
    this._sym = sym;
    this._ptr = ptr;
    this._closed = false;
  }

  static async create({ libPath, options = {} } = {}) {
    const path = findLibrary(libPath);
    const sym = await loadRawSymbols(path);
    const ptr = sym.__dodo_rtci_ffi_Engine_new(encodeJsStr(JSON.stringify(options)));
    if (!ptr || sym.__dodo_rtci_ffi_Engine_is_poisoned(ptr)) {
      throw new Error("rtci-ffi engine failed to initialize");
    }
    const rc = sym.__dodo_rtci_ffi_Engine_gate_attach(ptr);
    if (rc < 0) throw new Error(`gate_attach failed: ${rc}`);
    return new RtciNativeEngine(sym, ptr);
  }

  _readOut(fn, initialCap = 8192) {
    const buf = new Uint8Array(initialCap);
    const n = fn(buf, initialCap);
    if (n < 0) throw new Error(this.lastError(n));
    if (n <= initialCap) return buf.subarray(0, n);
    const big = new Uint8Array(n);
    const n2 = this._sym.__dodo_rtci_ffi_Engine_take_result(this._ptr, big, n);
    if (n2 < 0) throw new Error(this.lastError(n2));
    return big.subarray(0, n2);
  }

  lastError(fallback = -11) {
    const code = this._sym.__dodo_rtci_ffi_Engine_last_error_code(this._ptr) || fallback;
    const buf = new Uint8Array(1024);
    const n = this._sym.__dodo_rtci_ffi_Engine_last_error(this._ptr, buf, 1024);
    const msg = n > 0 ? decoder.decode(buf.subarray(0, Math.min(n, 1024))) : "";
    return `RTCIError(${code}): ${msg}`;
  }

  buildId() {
    const buf = new Uint8Array(128);
    const n = this._sym.__dodo_rtci_ffi_build_id(buf, 128);
    return decoder.decode(buf.subarray(0, Math.max(n, 0)));
  }

  capabilities(kind, sender = true) {
    const raw = this._readOut((b, c) =>
      this._sym.__dodo_rtci_ffi_Engine_capabilities(this._ptr, encodeJsStr(kind), sender, b, c)
    );
    return JSON.parse(decoder.decode(raw));
  }

  createPeerConnection(config = { iceServers: [], iceTransportPolicy: "all" }) {
    const h = this._sym.__dodo_rtci_ffi_Engine_pc_create(this._ptr, encodeJsStr(JSON.stringify(config)));
    if (h < 0) throw new Error(this.lastError(h));
    return h;
  }

  createDataChannel(pc, init = { label: "data", ordered: true, protocol: "", negotiated: false }) {
    const raw = this._readOut((b, c) =>
      this._sym.__dodo_rtci_ffi_Engine_pc_create_data_channel(this._ptr, pc, encodeJsStr(JSON.stringify(init)), b, c)
    );
    return JSON.parse(decoder.decode(raw));
  }

  createOffer(pc, iceRestart = false) {
    return decoder.decode(
      this._readOut((b, c) => this._sym.__dodo_rtci_ffi_Engine_pc_create_offer(this._ptr, pc, iceRestart, b, c), 16384)
    );
  }

  createAnswer(pc) {
    return decoder.decode(
      this._readOut((b, c) => this._sym.__dodo_rtci_ffi_Engine_pc_create_answer(this._ptr, pc, b, c), 16384)
    );
  }

  setLocalDescription(pc, type, sdp) {
    const rc = this._sym.__dodo_rtci_ffi_Engine_pc_set_local_description(this._ptr, pc, encodeJsStr(type), encodeJsStr(sdp));
    if (rc < 0) throw new Error(this.lastError(rc));
  }

  setRemoteDescription(pc, type, sdp) {
    const op = this._sym.__dodo_rtci_ffi_Engine_pc_set_remote_description(this._ptr, pc, encodeJsStr(type), encodeJsStr(sdp));
    if (op < 0) throw new Error(this.lastError(op));
    return op;
  }

  addIceCandidate(pc, cand) {
    const op = this._sym.__dodo_rtci_ffi_Engine_pc_add_ice_candidate(this._ptr, pc, encodeJsStr(JSON.stringify(cand)));
    if (op < 0) throw new Error(this.lastError(op));
    return op;
  }

  sendDataChannel(pc, channel, data) {
    const isText = typeof data === "string";
    const bytes = isText ? encoder.encode(data) : new Uint8Array(data);
    const res = this._sym.__dodo_rtci_ffi_Engine_dc_send(this._ptr, pc, channel, isText, bytes, bytes.byteLength);
    if (res < 0) throw new Error(this.lastError(res));
    return res;
  }

  getStats(pc) {
    const raw = this._readOut(
      (b, c) => this._sym.__dodo_rtci_ffi_Engine_pc_get_stats(this._ptr, pc, 0, false, false, b, c),
      32768
    );
    return JSON.parse(decoder.decode(raw));
  }

  answerGate(ticket, allow, message = "") {
    this._sym.__dodo_rtci_ffi_Engine_gate_answer(this._ptr, ticket, allow, encodeJsStr(message));
  }

  waitEvents(timeoutMs = 50) {
    this._sym.__dodo_rtci_ffi_Engine_wait(this._ptr, timeoutMs);
    const size = this._sym.__dodo_rtci_ffi_Engine_drain_size(this._ptr, 0);
    if (!size) return [];
    const buf = new Uint8Array(size);
    const n = this._sym.__dodo_rtci_ffi_Engine_drain(this._ptr, buf, size);
    return n > 0 ? decodeBatch(buf.subarray(0, n)) : [];
  }

  closePeerConnection(pc) {
    this._sym.__dodo_rtci_ffi_Engine_pc_close(this._ptr, pc);
  }

  close() {
    if (this._closed) return;
    this._closed = true;
    this._sym.__dodo_rtci_ffi_Engine_drop(this._ptr);
    this._ptr = null;
  }
}
