// Copyright 2026 Brainwires. MIT OR Apache-2.0.
import assert from "node:assert/strict";
import test from "node:test";
import { encodeJsStr, decodeBatch, findLibrary, RtciNativeEngine } from "./index.mjs";

test("encodeJsStr prefixes little-endian u64 UTF-8 length", () => {
  const buf = encodeJsStr("rtci");
  assert.equal(buf.byteLength, 12);
  assert.equal(new DataView(buf.buffer).getBigUint64(0, true), 4n);
  assert.equal(new TextDecoder().decode(buf.subarray(8)), "rtci");
});

test("decodeBatch parses event record with binary payload", () => {
  const json = new TextEncoder().encode('{"type":"dcmessage","text":true}');
  const payload = new TextEncoder().encode("hi");
  const raw = new Uint8Array(4 + 8 + json.length + 4 + payload.length);
  const dv = new DataView(raw.buffer);
  dv.setUint32(0, 1, true);
  dv.setUint32(4, 7, true);
  dv.setUint32(8, json.length, true);
  raw.set(json, 12);
  dv.setUint32(12 + json.length, payload.length, true);
  raw.set(payload, 16 + json.length);
  const recs = decodeBatch(raw);
  assert.equal(recs.length, 1);
  assert.equal(recs[0].handle, 7);
  assert.equal(recs[0].event.type, "dcmessage");
  assert.equal(new TextDecoder().decode(recs[0].payload), "hi");
});

test("findLibrary locates compiled librtci_ffi", () => {
  const p = findLibrary();
  assert.ok(p.includes("rtci_ffi"));
});

test("loopback DataChannel E2E (when running on Bun or Node with koffi)", async (t) => {
  let engine;
  try {
    engine = await RtciNativeEngine.create();
  } catch (err) {
    if (String(err.message).includes("koffi")) {
      t.skip("koffi not installed in Node.js; run with `bun test` or install koffi");
      return;
    }
    throw err;
  }
  try {
    assert.ok(engine.buildId().startsWith("rtci-ffi/"));
    const a = engine.createPeerConnection();
    const b = engine.createPeerConnection();
    const { channel } = engine.createDataChannel(a, { label: "js-e2e", ordered: true, protocol: "", negotiated: false });
    const offer = engine.createOffer(a);
    engine.setLocalDescription(a, "offer", offer);
    engine.setRemoteDescription(b, "offer", offer);
    const answer = engine.createAnswer(b);
    engine.setLocalDescription(b, "answer", answer);
    engine.setRemoteDescription(a, "answer", answer);

    let sent = false;
    let got = null;
    const deadline = Date.now() + 10_000;
    while (Date.now() < deadline && got === null) {
      for (const rec of engine.waitEvents(50)) {
        const ev = rec.event;
        if (!ev) continue;
        if (ev.type === "gaterequest" && rec.handle === 0) {
          const allow = ev.host === "127.0.0.1" || ev.host === "::1";
          engine.answerGate(ev.ticket, allow, allow ? "" : "denied");
        } else if (ev.type === "icecandidate") {
          const other = rec.handle === a ? b : a;
          engine.addIceCandidate(other, {
            candidate: ev.candidate,
            sdpMid: ev.sdpMid,
            sdpMLineIndex: ev.sdpMLineIndex,
            usernameFragment: ev.usernameFragment,
          });
        } else if (ev.type === "dcopen" && rec.handle === a && !sent) {
          sent = true;
          engine.sendDataChannel(a, channel, "hello from js rtci");
        } else if (ev.type === "dcmessage" && rec.handle === b) {
          got = new TextDecoder().decode(rec.payload);
        }
      }
    }
    assert.equal(got, "hello from js rtci");
    assert.ok(engine.getStats(a).length > 0);
    engine.closePeerConnection(a);
    engine.closePeerConnection(b);
  } finally {
    engine.close();
  }
});
