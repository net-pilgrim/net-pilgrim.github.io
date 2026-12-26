---
title: 13 ms SIP startup with Micronaut and GraalVM Native
date: 2026-12-26
summary: Benchmarking our reactive RFC 3261 SIP stack on Zulu JDK 25 versus a GraalVM Native Image under identical SIPp load.
tags: telecom, sip, graalvm, micronaut
---

Telecom signaling services are often expected to sit idle with modest resources, absorb sudden bursts of call traffic, and restart rapidly during rolling upgrades or failovers. Classic JVM telecom containers rarely optimize for all three at once.

In [micronaut-sip](https://github.com/net-pilgrim/micronaut-sip), we combine a zero-reflection Micronaut AOT annotation model (`@SipController`, `@OnInvite`, `@SipFilter`) with Netty, Project Reactor, and Java 25 Virtual Threads — keeping both JVM and **GraalVM Native Image** targets first-class.

## Benchmark results (SIPp v3.7)

Measured under identical conditions (5-minute sustained load with `X-Pickup-Delay: 50`), the native executable cuts cold startup and memory usage dramatically while preserving full call throughput:

| Benchmark | JVM (Zulu JDK 25) | GraalVM Native Image | Native advantage |
| :--- | ---: | ---: | :--- |
| Startup time | 453 ms | 13 ms | ~35× faster |
| Initial idle memory (RSS) | ~190 MB | ~47 MB | ~75% lower |
| Average memory under 5-min load | 269 MB | 92 MB | ~66% lower |
| Average CPU under 5-min load | 13.0% | 10.5% | ~20% lower |
| Sustained call throughput | 49.95 calls/s | 49.92 calls/s | 15,000 calls; 100% success |

Mean call latency measured roughly `52 ms` on both builds, leaving under `2 ms` of SIP stack processing overhead.

## Reactive SIP call flow

Inbound requests enter the non-blocking Netty transport, dispatch onto Java 25 Virtual Threads, and stream provisional and final responses from a declarative `@SipController`:

```mermaid
sequenceDiagram
    participant UAC as SIP Caller
    participant Netty as Netty UDP/TCP/TLS
    participant Ctrl as @SipController

    UAC->>Netty: INVITE (SDP offer)
    Netty->>Ctrl: @OnInvite -> Flux
    Ctrl-->>Netty: 180 Ringing
    Netty-->>UAC: 180 Ringing
    Ctrl-->>Netty: 200 OK (SDP answer)
    Netty-->>UAC: 200 OK
    UAC->>Netty: ACK
    UAC->>Netty: BYE
    Netty->>Ctrl: @OnBye -> Mono
    Ctrl-->>UAC: 200 OK
```

```java
@SipController
public class CallController {

    @OnInvite
    public Flux<SipResponse> onInvite(SipRequest request, @SipCallId String callId) {
        return Flux.concat(
            Mono.just(SipResponse.ringing(request)),
            Mono.delay(Duration.ofMillis(50)).map(t -> SipResponse.ok(request))
        );
    }
}
```

## Building the native binary

Because handler routing is resolved at compile time via `ExecutableMethodProcessor`, no runtime reflection is required to wire SIP endpoints:

```bash
git clone https://github.com/net-pilgrim/micronaut-sip.git
cd micronaut-sip
./gradlew :sip-app:nativeCompile
./demo/sip-app/build/native/nativeCompile/sip-app
```

For telecommunications providers operating dense Kubernetes clusters or edge signaling nodes, cutting memory per instance by roughly two-thirds directly lowers infrastructure spend without sacrificing RFC 3261, SDP, RTP, VoiceXML, or SIGTRAN functionality.
