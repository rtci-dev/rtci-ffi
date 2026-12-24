# Copyright 2026 Brainwires. MIT OR Apache-2.0.
"""End-to-end Python asyncio tests against the real librtci_ffi shared library."""

from __future__ import annotations

import asyncio
import ipaddress
import unittest

from rtci import Engine, RTCIError


def loopback_only(req: dict) -> bool:
    host = req.get("host")
    if not isinstance(host, str):
        return False
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class RtciPythonE2ETests(unittest.IsolatedAsyncioTestCase):
    async def test_capabilities_and_certificates(self) -> None:
        async with Engine(net_gate=loopback_only) as engine:
            self.assertTrue(engine.build_id.startswith("rtci-ffi/"))

            audio_caps = engine.capabilities("audio", sender=True)
            self.assertIsNotNone(audio_caps)
            assert audio_caps is not None
            self.assertTrue(len(audio_caps["codecs"]) > 0)

            video_caps = engine.capabilities("video", sender=True)
            self.assertIsNotNone(video_caps)
            assert video_caps is not None
            self.assertTrue(len(video_caps["codecs"]) > 0)

            cert = engine.generate_certificate()
            cert_id = cert["id"]
            self.assertTrue(cert["fingerprints"][0]["value"])
            pem = engine.certificate_to_pem(cert_id)
            self.assertIn("BEGIN", pem)
            reimported = engine.certificate_from_pem(pem)
            self.assertEqual(reimported["fingerprints"], cert["fingerprints"])
            engine.certificate_drop(cert_id)
            engine.certificate_drop(reimported["id"])

    async def test_loopback_datachannel_text_binary_and_stats(self) -> None:
        async with Engine(net_gate=loopback_only) as engine:
            a = engine.create_peer_connection()
            b = engine.create_peer_connection()

            dc_open = asyncio.Event()
            received_text: asyncio.Future[str] = asyncio.get_running_loop().create_future()
            received_bin: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()

            @a.on("icecandidate")
            async def _a_cand(cand):
                await b.add_ice_candidate(cand)

            @b.on("icecandidate")
            async def _b_cand(cand):
                await a.add_ice_candidate(cand)

            @b.on("datachannel")
            def _on_dc(ch):
                @ch.on("message")
                def _on_msg(msg):
                    if isinstance(msg, str) and not received_text.done():
                        received_text.set_result(msg)
                    elif isinstance(msg, bytes) and not received_bin.done():
                        received_bin.set_result(msg)

            dc = a.create_data_channel("bench")

            @dc.on("open")
            def _on_open():
                dc_open.set()

            offer = await a.create_offer()
            await a.set_local_description(offer)
            await b.set_remote_description(offer)
            answer = await b.create_answer()
            await b.set_local_description(answer)
            await a.set_remote_description(answer)

            await asyncio.wait_for(dc_open.wait(), timeout=10.0)
            dc.send("hello from python rtci")
            dc.send(b"\xde\xad\xbe\xef" * 64)

            txt = await asyncio.wait_for(received_text, timeout=5.0)
            raw = await asyncio.wait_for(received_bin, timeout=5.0)
            self.assertEqual(txt, "hello from python rtci")
            self.assertEqual(raw, b"\xde\xad\xbe\xef" * 64)

            stats = await a.get_stats()
            self.assertTrue(len(stats) > 0)
            pair = a.selected_pair()
            self.assertIsNotNone(pair)

            a.close()
            b.close()

    async def test_standalone_ice_transport(self) -> None:
        async with Engine(net_gate=loopback_only) as engine:
            ice_a = engine.create_ice_transport()
            ice_b = engine.create_ice_transport()
            ufrag_a, pwd_a = ice_a.local_parameters()
            ufrag_b, pwd_b = ice_b.local_parameters()
            self.assertTrue(ufrag_a and pwd_a and ufrag_b and pwd_b)

            connected = asyncio.Event()

            @ice_a.on("icecandidate")
            def _a_ice(ev):
                cand = ev.get("candidate")
                if cand:
                    ice_b.add_remote_candidate(cand)

            @ice_b.on("icecandidate")
            def _b_ice(ev):
                cand = ev.get("candidate")
                if cand:
                    ice_a.add_remote_candidate(cand)

            @ice_a.on("statechange")
            def _a_state(ev):
                if ev.get("state") in ("connected", "completed"):
                    connected.set()

            ice_a.gather()
            ice_b.gather()
            ice_a.start(ufrag_b, pwd_b, controlling=True)
            ice_b.start(ufrag_a, pwd_a, controlling=False)

            await asyncio.wait_for(connected.wait(), timeout=10.0)
            self.assertIsNotNone(ice_a.selected_pair())
            ice_a.stop()
            ice_b.stop()

    async def test_permission_gate_denial(self) -> None:
        async with Engine(net_gate=lambda _req: False) as engine:
            pc = engine.create_peer_connection()
            with self.assertRaises(RTCIError):
                await pc.add_ice_candidate(
                    {
                        "candidate": "candidate:1 1 UDP 2122252543 192.0.2.1 54321 typ host",
                        "sdpMid": "0",
                        "sdpMLineIndex": 0,
                    }
                )
            pc.close()


if __name__ == "__main__":
    unittest.main()
