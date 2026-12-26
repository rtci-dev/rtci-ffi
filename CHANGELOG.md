# Changelog

All notable changes to `rtci-ffi` are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the crate follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.7.0] - 2026-12-26

Built on `rtci-host` 0.11 / `rtci` 1.5.1 (`aws-lc-rs` crypto backend). Picks up
`rtci` 1.4.0 through 1.5.1: continuous ICE renomination for zero-drop Wi-Fi↔5G
handover, RFC 8016 TURN Mobility, sans-I/O HTTP `CONNECT` & SOCKS5 proxy
clients, WebSocket-tunnelled TURN framing, ring-buffered `FlightRecorder` &
deterministic incident replay, core protocol internal typestate hardening across
`rtci-srtp` / `rtci-dtls` / `rtci-ice` / `rtci-sctp` / `rtci-turn`, and 193
Lean 4 formal proofs. Also includes multi-language bindings (`python/`,
`swift/`, `js/`, `include/rtci_ffi.h`) added since `v0.6.0`. No call or event
of the ABI changed; `buildId()` is now `rtci-ffi/0.7.0`.

## [0.6.0] - 2026-12-23

Built on `rtci-host` 0.10 / `rtci` 1.3.0 (`aws-lc-rs` crypto backend). Picks up
`rtci` 0.9.0 through 1.3.0: stable 1.0+ typed error and grouped settings APIs,
CNSA 2.0 / FIPS 140-3 and FIPS 204 `ML-DSA-87` support, RFC 9266 DTLS
`tls-exporter` channel bindings, RFC 6763 DNS-SD mDNS service discovery, native
`turns:` TLS 1.3 server with zero-downtime cert hot-reload, cross-modal A/V
`abs-capture-time` correlation, and 141 Lean 4 formal proofs. Repository moved
to `github.com/rtci-dev/rtci-ffi`. No call or event of the ABI changed;
`buildId()` is now `rtci-ffi/0.6.0`.

## [0.5.0] - 2026-12-10

Built on `rtci-host` 0.6 / `rtci` 0.8.0 (`aws-lc-rs` crypto backend). Picks up
`rtci` 0.8.0's additive capabilities (SDP-less `DirectApi`, GCC Trendline
estimator, L4S Prague ECN controller, Chrome RTP header extensions, hardened
TURN/WHIP support) with zero breaking changes and zero performance regressions
vs `rtci` 0.7.0 (20/20 A/B benchmark PASS, `capacity-compare` `RULE HOLDS`).
No call or event of the ABI changed; `buildId()` is now `rtci-ffi/0.5.0`.

## [0.4.0] - 2026-12-10

Built on `rtci-host` 0.5 / `rtci` 0.7.0 (`aws-lc-rs` crypto backend). Picks up
`rtci` 0.6.10 through 0.7.0: `with_require_post_quantum_key_exchange` on TURN
over TLS and `stuns:`, 5 MiB default SCTP receive window, in-place DTLS 1.3 /
SRTP / SRTCP / Cryptex hot paths, inline RTP extensions and SCTP chunks,
concrete 18-stage default media chain, direct single-transport routing,
~76% lower idle memory per peer connection (~71.5 KiB vs ~299 KiB), ~73% faster
connection setup (1.13 ms p50 with DTLS 1.3 + X25519MLKEM768), and 2.7x–3.6x
higher data-channel throughput (20/20 A/B metrics improved vs v0.6.13, 0
regressions). No call or event of the ABI changed; `buildId()` is now
`rtci-ffi/0.4.0`.

## [0.3.2] - 2026-12-07

Built on `rtci` 0.6.9 (`rtci-host` stays 0.4). Security: DTLS handshake
reassembly is bounded per association and per server endpoint; the DTLS 1.3
handshake can no longer be ended or stalled by unprotected records from the
peer's address after the hellos, and a peer's KeyUpdates no longer grow the read
keys without bound; a DTLS 1.2 client refuses a ServerKeyExchange over a curve
it did not offer; the aws-lc-rs provider's X25519MLKEM768 no longer leaves its
ML-KEM shared secret in freed memory; and the TLS dependencies reach the 2026
advisory fixes. Also: a faster connection start (one round trip less, data on
the first valid ICE pair), SecP384r1MLKEM1024 offered second after
X25519MLKEM768, DTLS 1.2 ECDSA verified with the peer certificate's curve, a
steady `roundTripTime` on `remote-outbound-rtp`, the TURN allocation kept
through an SRTP re-key, and NACK no longer stalled by reordering. No call or
event of the ABI changed; `buildId()` is now `rtci-ffi/0.3.2`.

## [0.3.1] - 2026-12-02

Built on `rtci` 0.6.1 (`rtci-host` stays 0.4), which fixes: host candidates
added with `add_local_candidate` get unique priorities, IPv6 first; an ICE
restart no longer offers candidates of an address the host has lost; the
answerer keeps its old socket through an SRTP re-key; a timer no longer
rebuilds the local SDP, which halves the CPU each timer costs; and the ICE
candidate pool pre-gathers when `iceCandidatePoolSize` is above 0. No call or
event of the ABI changed; `buildId()` is now `rtci-ffi/0.3.1`.

## [0.3.0] - 2026-12-01

Security: built on `rtci-host` 0.4 / `rtci` 0.6, which carries security fixes
0.5 does not: SCTP paths whose cost a peer could make grow with the
association's state now cost what the input costs; junk or repeated DTLS
handshake fragments no longer lock the genuine handshake message out; a
replayed ICE success response no longer keeps a path alive. rtci 0.6's changed
defaults reach the library unchanged (a data channel opens once its
DATA_CHANNEL_OPEN is sent, as in libwebrtc; VP8 frames are packed without
regard to partitions); the rtci 0.6.0 release notes list each. No call or event
of the ABI changed; `buildId()` is now `rtci-ffi/0.3.0`, and the prebuilt
release libraries of 0.2.x should be replaced with these.

## [0.2.0] - 2026-11-30

Security: built on `rtci-host` 0.3 / `rtci` 0.5, which carries security fixes
0.4.1 does not (SCTP FORWARD TSN hardening; an ICE restart into the "relay"
policy no longer keeps using a host or server-reflexive pair; an alternate TURN
server's certificate is checked; a DTLS 1.3 0-RTT to DTLS 1.2 downgrade is
refused). rtci 0.5's changed defaults reach the library unchanged; the rtci
0.5.0 release notes list each. No call or event of the ABI changed; `buildId()`
is now `rtci-ffi/0.2.0`, and the prebuilt release libraries of 0.1.x should be
replaced with these.

## [0.1.1] - 2026-11-29

Security: built against `rtci` 0.4.1, which fixes a forged DTLS 1.2
ChangeCipherSpec ending an established association without keys (0.4.0 and
earlier; DTLS 1.3 unaffected). The prebuilt release libraries of 0.1.0 carry
0.4.0; use these instead. No API change.

## [0.1.0] - 2026-11-29

First release as its own crate and repository (it grew inside
`Brainwires/rtci-host`; its history comes with it). Tested with `rtci-host` 0.2
and `rtci` 0.4.

- `Engine` (an engine thread of its own, or `Engine.shared` across realms), wake
  + drain event delivery, integer error codes, panics caught at the C boundary.
- Every value crosses in caller-provided buffers, so a host needs only
  `Deno.dlopen` and symbol calls under a path-scoped `--allow-ffi`; the push
  waker (`Deno.UnsafeCallback.threadSafe`) is optional.
- The permission gate: every bind, connect, DNS lookup and first send to a new
  address is asked of the host, refused when unanswered.
- Data channels, media (transceivers, senders, receivers, encoded frames, fake
  devices), a standalone ICE transport, stats and certificates.
