// Copyright 2026 Brainwires. MIT OR Apache-2.0.

#if canImport(XCTest)
import Foundation
import XCTest
@testable import RtciFFI

final class RtciFFITests: XCTestCase {
    func testLoopbackDataChannelAndStats() throws {
        let engine = try RtciEngine()
        XCTAssertTrue(try engine.buildId().hasPrefix("rtci-ffi/"))
        XCTAssertTrue(try engine.capabilities(kind: "audio").contains("codecs"))

        let a = try engine.createPeerConnection()
        let b = try engine.createPeerConnection()
        let ch = try engine.createDataChannel(pc: a, label: "swift-e2e")

        let offer = try engine.createOffer(pc: a)
        try engine.setLocalDescription(pc: a, type: "offer", sdp: offer)
        try engine.setRemoteDescription(pc: b, type: "offer", sdp: offer)
        let answer = try engine.createAnswer(pc: b)
        try engine.setLocalDescription(pc: b, type: "answer", sdp: answer)
        try engine.setRemoteDescription(pc: a, type: "answer", sdp: answer)

        var sent = false
        var receivedText: String?
        let deadline = Date().addingTimeInterval(15.0)

        while Date() < deadline && receivedText == nil {
            for rec in engine.waitEvents(timeoutMs: 50) {
                guard let ev = rec.json, let kind = ev["type"] as? String else { continue }
                if kind == "gaterequest", rec.handle == 0, let ticket = ev["ticket"] as? Int {
                    let host = (ev["host"] as? String) ?? ""
                    let allow = host == "127.0.0.1" || host == "::1"
                    engine.answerGate(ticket: UInt32(ticket), allow: allow, message: allow ? "" : "denied")
                } else if kind == "icecandidate" {
                    let other = rec.handle == a ? b : a
                    var candDict: [String: Any] = ["candidate": ev["candidate"] ?? ""]
                    if let m = ev["sdpMid"] { candDict["sdpMid"] = m }
                    if let idx = ev["sdpMLineIndex"] { candDict["sdpMLineIndex"] = idx }
                    if let uf = ev["usernameFragment"] { candDict["usernameFragment"] = uf }
                    if let data = try? JSONSerialization.data(withJSONObject: candDict),
                       let str = String(data: data, encoding: .utf8) {
                        _ = try? engine.addIceCandidate(pc: other, candidateJson: str)
                    }
                } else if kind == "dcopen", rec.handle == a, !sent {
                    sent = true
                    try engine.sendDataChannel(pc: a, channel: ch, text: "hello from swift rtci")
                } else if kind == "dcmessage", rec.handle == b {
                    receivedText = String(decoding: rec.payload, as: UTF8.self)
                }
            }
        }

        XCTAssertTrue(sent, "DataChannel did not open")
        XCTAssertEqual(receivedText, "hello from swift rtci")
        XCTAssertTrue(try engine.getStatsJson(pc: a).count > 2)

        try engine.closePeerConnection(a)
        try engine.closePeerConnection(b)
    }
}
#endif
