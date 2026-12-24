// Copyright 2026 Brainwires. MIT OR Apache-2.0.
// Zero-dependency Swift bindings for librtci_ffi (dynamically loaded via dlopen).

import Foundation
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif

public enum RtciError: Error, LocalizedError, Equatable {
    case libraryNotFound(String)
    case symbolNotFound(String)
    case ffi(code: Int32, message: String)

    public var errorDescription: String? {
        switch self {
        case .libraryNotFound(let msg): return "librtci_ffi not found: \(msg)"
        case .symbolNotFound(let sym): return "missing symbol in librtci_ffi: \(sym)"
        case .ffi(let code, let msg): return "rtci error (\(code)): \(msg)"
        }
    }
}

public struct RtciEventRecord {
    public let handle: UInt32
    public let json: [String: Any]?
    public let payload: Data
}

/// Encodes a Swift String in dodo-bindgen's `JsStr` format (u64_le length + UTF-8 bytes).
private func encodeJsStr(_ value: String) -> [UInt8] {
    let utf8 = Array(value.utf8)
    var len = UInt64(utf8.count).littleEndian
    var out = [UInt8](repeating: 0, count: 8 + utf8.count)
    withUnsafeBytes(of: &len) { src in
        for i in 0..<8 { out[i] = src[i] }
    }
    if !utf8.isEmpty {
        out.replaceSubrange(8..<(8 + utf8.count), with: utf8)
    }
    return out
}

/// Decodes the little-endian event batch returned by `__dodo_rtci_ffi_Engine_drain`.
private func decodeBatch(_ data: Data) -> [RtciEventRecord] {
    guard data.count >= 4 else { return [] }
    func readU32(_ offset: Int) -> UInt32 {
        var v: UInt32 = 0
        _ = withUnsafeMutableBytes(of: &v) { dst in
            data.copyBytes(to: dst, from: offset..<(offset + 4))
        }
        return UInt32(littleEndian: v)
    }
    let count = Int(readU32(0))
    var offset = 4
    var records: [RtciEventRecord] = []
    records.reserveCapacity(count)
    for _ in 0..<count {
        guard offset + 8 <= data.count else { break }
        let handle = readU32(offset)
        let jsonLen = Int(readU32(offset + 4))
        offset += 8
        guard offset + jsonLen + 4 <= data.count else { break }
        let jsonSlice = data.subdata(in: offset..<(offset + jsonLen))
        offset += jsonLen
        let binLen = Int(readU32(offset))
        offset += 4
        guard offset + binLen <= data.count else { break }
        let binSlice = data.subdata(in: offset..<(offset + binLen))
        offset += binLen
        let parsed = (try? JSONSerialization.jsonObject(with: jsonSlice)) as? [String: Any]
        records.append(RtciEventRecord(handle: handle, json: parsed, payload: binSlice))
    }
    return records
}

/// Dynamically loaded handle to `librtci_ffi.{dylib,so}` with full C ABI bindings.
public final class RtciEngine {
    private typealias FnBuildId = @convention(c) (UnsafeMutablePointer<UInt8>, UInt32) -> Int32
    private typealias FnEngineNew = @convention(c) (UnsafePointer<UInt8>) -> UnsafeMutableRawPointer?
    private typealias FnEngineDrop = @convention(c) (UnsafeMutableRawPointer) -> Void
    private typealias FnEngineBool = @convention(c) (UnsafeMutableRawPointer) -> Bool
    private typealias FnEngineI32 = @convention(c) (UnsafeMutableRawPointer) -> Int32
    private typealias FnEngineOut = @convention(c) (UnsafeMutableRawPointer, UnsafeMutablePointer<UInt8>, UInt32) -> Int32
    private typealias FnEngineU32U32 = @convention(c) (UnsafeMutableRawPointer, UInt32) -> UInt32
    private typealias FnGateAnswer = @convention(c) (UnsafeMutableRawPointer, UInt32, Bool, UnsafePointer<UInt8>) -> Int32
    private typealias FnPcCreate = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<UInt8>) -> Int32
    private typealias FnPcClose = @convention(c) (UnsafeMutableRawPointer, UInt32) -> Int32
    private typealias FnPcOffer = @convention(c) (UnsafeMutableRawPointer, UInt32, Bool, UnsafeMutablePointer<UInt8>, UInt32) -> Int32
    private typealias FnPcOut = @convention(c) (UnsafeMutableRawPointer, UInt32, UnsafeMutablePointer<UInt8>, UInt32) -> Int32
    private typealias FnPcSetDesc = @convention(c) (UnsafeMutableRawPointer, UInt32, UnsafePointer<UInt8>, UnsafePointer<UInt8>) -> Int32
    private typealias FnPcAddCand = @convention(c) (UnsafeMutableRawPointer, UInt32, UnsafePointer<UInt8>) -> Int32
    private typealias FnPcCreateDc = @convention(c) (UnsafeMutableRawPointer, UInt32, UnsafePointer<UInt8>, UnsafeMutablePointer<UInt8>, UInt32) -> Int32
    private typealias FnDcSend = @convention(c) (UnsafeMutableRawPointer, UInt32, UInt32, Bool, UnsafePointer<UInt8>?, UInt32) -> Double
    private typealias FnPcStats = @convention(c) (UnsafeMutableRawPointer, UInt32, UInt32, Bool, Bool, UnsafeMutablePointer<UInt8>, UInt32) -> Int32
    private typealias FnCapabilities = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<UInt8>, Bool, UnsafeMutablePointer<UInt8>, UInt32) -> Int32

    private let dlHandle: UnsafeMutableRawPointer
    private let enginePtr: UnsafeMutableRawPointer

    private let symBuildId: FnBuildId
    private let symDrop: FnEngineDrop
    private let symIsPoisoned: FnEngineBool
    private let symLastErrorCode: FnEngineI32
    private let symLastError: FnEngineOut
    private let symTakeResult: FnEngineOut
    private let symDrainSize: FnEngineU32U32
    private let symDrain: FnEngineOut
    private let symWait: FnEngineU32U32
    private let symGateAttach: FnEngineI32
    private let symGateAnswer: FnGateAnswer
    private let symPcCreate: FnPcCreate
    private let symPcClose: FnPcClose
    private let symPcOffer: FnPcOffer
    private let symPcAnswer: FnPcOut
    private let symPcSetLocal: FnPcSetDesc
    private let symPcSetRemote: FnPcSetDesc
    private let symPcAddCand: FnPcAddCand
    private let symPcCreateDc: FnPcCreateDc
    private let symDcSend: FnDcSend
    private let symPcStats: FnPcStats
    private let symCapabilities: FnCapabilities

    public static func locateLibrary(explicitPath: String? = nil) throws -> String {
        var candidates: [String] = []
        if let explicitPath { candidates.append(explicitPath) }
        if let env = ProcessInfo.processInfo.environment["RTCI_FFI_LIB"], !env.isEmpty {
            candidates.append(env)
        }
        let cwd = FileManager.default.currentDirectoryPath
        #if os(macOS)
        let names = ["librtci_ffi.dylib", "rtci_ffi.aarch64-apple-darwin.dylib", "rtci_ffi.x86_64-apple-darwin.dylib"]
        #else
        let names = ["librtci_ffi.so", "rtci_ffi.x86_64-unknown-linux-gnu.so", "rtci_ffi.aarch64-unknown-linux-gnu.so"]
        #endif
        let dirs = [
            "\(cwd)/target/release",
            "\(cwd)/target/debug",
            "\(cwd)/../target/release",
            "\(cwd)/../target/debug",
            "\(cwd)/bindings",
            cwd,
        ]
        for d in dirs {
            for n in names { candidates.append("\(d)/\(n)") }
        }
        for path in candidates where FileManager.default.fileExists(atPath: path) {
            return path
        }
        throw RtciError.libraryNotFound("Set RTCI_FFI_LIB or build with `cargo build --release`")
    }

    private static func loadSymbol<T>(_ handle: UnsafeMutableRawPointer, _ name: String) throws -> T {
        guard let sym = dlsym(handle, name) else {
            throw RtciError.symbolNotFound(name)
        }
        return unsafeBitCast(sym, to: T.self)
    }

    public init(libraryPath: String? = nil, optionsJson: String = "{}") throws {
        let path = try Self.locateLibrary(explicitPath: libraryPath)
        guard let handle = dlopen(path, RTLD_NOW | RTLD_LOCAL) else {
            let err = dlerror().map { String(cString: $0) } ?? "dlopen failed"
            throw RtciError.libraryNotFound("\(path): \(err)")
        }
        self.dlHandle = handle
        self.symBuildId = try Self.loadSymbol(handle, "__dodo_rtci_ffi_build_id")
        let symNew: FnEngineNew = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_new")
        self.symDrop = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_drop")
        self.symIsPoisoned = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_is_poisoned")
        self.symLastErrorCode = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_last_error_code")
        self.symLastError = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_last_error")
        self.symTakeResult = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_take_result")
        self.symDrainSize = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_drain_size")
        self.symDrain = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_drain")
        self.symWait = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_wait")
        self.symGateAttach = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_gate_attach")
        self.symGateAnswer = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_gate_answer")
        self.symPcCreate = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_create")
        self.symPcClose = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_close")
        self.symPcOffer = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_create_offer")
        self.symPcAnswer = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_create_answer")
        self.symPcSetLocal = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_set_local_description")
        self.symPcSetRemote = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_set_remote_description")
        self.symPcAddCand = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_add_ice_candidate")
        self.symPcCreateDc = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_create_data_channel")
        self.symDcSend = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_dc_send")
        self.symPcStats = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_pc_get_stats")
        self.symCapabilities = try Self.loadSymbol(handle, "__dodo_rtci_ffi_Engine_capabilities")

        let opts = encodeJsStr(optionsJson)
        guard let ptr = opts.withUnsafeBufferPointer({ symNew($0.baseAddress!) }) else {
            dlclose(handle)
            throw RtciError.ffi(code: -10, message: "Engine_new returned null")
        }
        self.enginePtr = ptr
        if symIsPoisoned(ptr) {
            let err = lastError(fallbackCode: -10)
            symDrop(ptr)
            dlclose(handle)
            throw err
        }
        let rc = symGateAttach(ptr)
        if rc < 0 {
            let err = lastError(fallbackCode: rc)
            symDrop(ptr)
            dlclose(handle)
            throw err
        }
    }

    deinit {
        symDrop(enginePtr)
        dlclose(dlHandle)
    }

    private func lastError(fallbackCode: Int32) -> RtciError {
        let code = symLastErrorCode(enginePtr)
        var buf = [UInt8](repeating: 0, count: 1024)
        let n = buf.withUnsafeMutableBufferPointer { symLastError(enginePtr, $0.baseAddress!, 1024) }
        let msg = n > 0 ? String(decoding: buf.prefix(Int(min(n, 1024))), as: UTF8.self) : ""
        return .ffi(code: code != 0 ? code : fallbackCode, message: msg)
    }

    private func readOut(initialCap: Int = 8192, _ call: (UnsafeMutablePointer<UInt8>, UInt32) -> Int32) throws -> Data {
        var buf = [UInt8](repeating: 0, count: initialCap)
        let n = buf.withUnsafeMutableBufferPointer { call($0.baseAddress!, UInt32(initialCap)) }
        if n < 0 { throw lastError(fallbackCode: n) }
        if Int(n) <= initialCap { return Data(buf.prefix(Int(n))) }
        var big = [UInt8](repeating: 0, count: Int(n))
        let n2 = big.withUnsafeMutableBufferPointer { symTakeResult(enginePtr, $0.baseAddress!, UInt32(n)) }
        if n2 < 0 { throw lastError(fallbackCode: n2) }
        return Data(big.prefix(Int(n2)))
    }

    public func buildId() throws -> String {
        var buf = [UInt8](repeating: 0, count: 128)
        let n = buf.withUnsafeMutableBufferPointer { symBuildId($0.baseAddress!, 128) }
        guard n >= 0 else { throw RtciError.ffi(code: n, message: "build_id failed") }
        return String(decoding: buf.prefix(Int(n)), as: UTF8.self)
    }

    public func capabilities(kind: String, sender: Bool = true) throws -> String {
        let enc = encodeJsStr(kind)
        let data = try readOut { out, cap in
            enc.withUnsafeBufferPointer { symCapabilities(enginePtr, $0.baseAddress!, sender, out, cap) }
        }
        return String(decoding: data, as: UTF8.self)
    }

    public func createPeerConnection(configJson: String = "{\"iceServers\":[],\"iceTransportPolicy\":\"all\"}") throws -> UInt32 {
        let enc = encodeJsStr(configJson)
        let h = enc.withUnsafeBufferPointer { symPcCreate(enginePtr, $0.baseAddress!) }
        if h < 0 { throw lastError(fallbackCode: h) }
        return UInt32(h)
    }

    public func closePeerConnection(_ pc: UInt32) throws {
        let rc = symPcClose(enginePtr, pc)
        if rc < 0 { throw lastError(fallbackCode: rc) }
    }

    public func createOffer(pc: UInt32, iceRestart: Bool = false) throws -> String {
        let data = try readOut(initialCap: 16384) { out, cap in
            symPcOffer(enginePtr, pc, iceRestart, out, cap)
        }
        return String(decoding: data, as: UTF8.self)
    }

    public func createAnswer(pc: UInt32) throws -> String {
        let data = try readOut(initialCap: 16384) { out, cap in
            symPcAnswer(enginePtr, pc, out, cap)
        }
        return String(decoding: data, as: UTF8.self)
    }

    public func setLocalDescription(pc: UInt32, type: String, sdp: String) throws {
        let t = encodeJsStr(type)
        let s = encodeJsStr(sdp)
        let rc = t.withUnsafeBufferPointer { tp in
            s.withUnsafeBufferPointer { sp in
                symPcSetLocal(enginePtr, pc, tp.baseAddress!, sp.baseAddress!)
            }
        }
        if rc < 0 { throw lastError(fallbackCode: rc) }
    }

    @discardableResult
    public func setRemoteDescription(pc: UInt32, type: String, sdp: String) throws -> UInt32 {
        let t = encodeJsStr(type)
        let s = encodeJsStr(sdp)
        let op = t.withUnsafeBufferPointer { tp in
            s.withUnsafeBufferPointer { sp in
                symPcSetRemote(enginePtr, pc, tp.baseAddress!, sp.baseAddress!)
            }
        }
        if op < 0 { throw lastError(fallbackCode: op) }
        return UInt32(op)
    }

    @discardableResult
    public func addIceCandidate(pc: UInt32, candidateJson: String) throws -> UInt32 {
        let c = encodeJsStr(candidateJson)
        let op = c.withUnsafeBufferPointer { symPcAddCand(enginePtr, pc, $0.baseAddress!) }
        if op < 0 { throw lastError(fallbackCode: op) }
        return UInt32(op)
    }

    public func createDataChannel(pc: UInt32, label: String, ordered: Bool = true) throws -> UInt32 {
        let initJson = "{\"label\":\"\(label)\",\"ordered\":\(ordered ? "true" : "false"),\"protocol\":\"\",\"negotiated\":false}"
        let enc = encodeJsStr(initJson)
        let data = try readOut { out, cap in
            enc.withUnsafeBufferPointer { symPcCreateDc(enginePtr, pc, $0.baseAddress!, out, cap) }
        }
        guard let obj = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let ch = obj["channel"] as? Int else {
            throw RtciError.ffi(code: -11, message: "unexpected createDataChannel response")
        }
        return UInt32(ch)
    }

    @discardableResult
    public func sendDataChannel(pc: UInt32, channel: UInt32, text: String) throws -> Double {
        let bytes = Array(text.utf8)
        let res = bytes.withUnsafeBufferPointer {
            symDcSend(enginePtr, pc, channel, true, $0.baseAddress, UInt32(bytes.count))
        }
        if res < 0 { throw lastError(fallbackCode: Int32(res)) }
        return res
    }

    public func getStatsJson(pc: UInt32) throws -> String {
        let data = try readOut(initialCap: 32768) { out, cap in
            symPcStats(enginePtr, pc, 0, false, false, out, cap)
        }
        return String(decoding: data, as: UTF8.self)
    }

    public func answerGate(ticket: UInt32, allow: Bool, message: String = "") {
        let enc = encodeJsStr(message)
        _ = enc.withUnsafeBufferPointer { symGateAnswer(enginePtr, ticket, allow, $0.baseAddress!) }
    }

    public func waitEvents(timeoutMs: UInt32 = 50) -> [RtciEventRecord] {
        _ = symWait(enginePtr, timeoutMs)
        let size = symDrainSize(enginePtr, 0)
        guard size > 0 else { return [] }
        var buf = [UInt8](repeating: 0, count: Int(size))
        let n = buf.withUnsafeMutableBufferPointer { symDrain(enginePtr, $0.baseAddress!, size) }
        guard n > 0 else { return [] }
        return decodeBatch(Data(buf.prefix(Int(n))))
    }
}
