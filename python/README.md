# `rtci` for Python

Zero-dependency Python `asyncio` bindings for [**rtci**](https://rtci.dev) — pure-Rust WebRTC with DTLS 1.3 + ML-KEM-768 post-quantum key exchange, RFC 8445 ICE, STUN/TURN (`turns:`), SCTP DataChannels, and SRTP/RTP.

## Install

```bash
pip install ./python
```

Point `RTCI_FFI_LIB` to the signed prebuilt `librtci_ffi.{dylib,so,dll}` from [GitHub Releases](https://github.com/rtci-dev/rtci-ffi/releases) (or build locally with `cargo build --release`).

## Quickstart

```python
import asyncio
from rtci import Engine

async def main():
    async with Engine() as engine:
        a = engine.create_peer_connection()
        b = engine.create_peer_connection()

        a.on("icecandidate", lambda c: b.add_ice_candidate(c))
        b.on("icecandidate", lambda c: a.add_ice_candidate(c))

        @b.on("datachannel")
        def on_dc(ch):
            ch.on("message", lambda msg: print("received:", msg))

        dc = a.create_data_channel("chat")
        dc.on("open", lambda: dc.send("hello from python + rust!"))

        offer = await a.create_offer()
        await a.set_local_description(offer)
        await b.set_remote_description(offer)
        answer = await b.create_answer()
        await b.set_local_description(answer)
        await a.set_remote_description(answer)

        await asyncio.sleep(1.0)
        a.close()
        b.close()

asyncio.run(main())
```
