---
title: Why we build open, low lock-in systems
date: 2026-12-26
summary: How an EU-based group of engineers approaches telecom infrastructure, legacy app modernization, sovereign open-source delivery, trainings, and deliberate AI use.
tags: principles, open-source, sovereignty, ai-policy
---

`net-pilgrim` started from a straightforward observation: critical infrastructure — especially in telecommunications and long-lived enterprise operations — is still dominated by opaque, expensive stacks that lock teams into single vendors and slow down everyday engineering.

We are a group of EU-based engineers with experience across multiple domains. Our goal is to build software that is **high-performance**, **maintainable**, and **evolvable** without hiding how it works.

## Three areas we focus on

- **Telecommunications providers:** Reactive, RFC-compliant signaling and media stacks (`micronaut-sip`) and modernized multi-protocol load testing (`seagull`) built to run fast with a small memory footprint.
- **Modernization of legacy apps:** Delivering existing Linux/X11, Wine, and Win32/MFC desktop applications straight to standard browsers (`x-svelte`, `win32-svelte`) without heavy VDI licensing or risky ground-up rewrites.
- **Trainings:** Hands-on technical workshops built around real codebases, reproducible container labs, and practical observability and protocol debugging.

## Why open-source and dual licensing

Proprietary black boxes shift operational risk onto the customer: when something breaks at 3 a.m., you are waiting on a ticket queue instead of reading the code.

> Open-source and dual-licensed software gives customers full end-to-end visibility — inspectable code, reproducible builds, and clear commercial licensing when organizations need it.

In practice, our delivery model rests on four commitments:

- **Full source access:** Clients have access to all source code, build scripts, and tests — nothing is hidden behind opaque binaries or proprietary SDKs.
- **Continuity beyond any single vendor:** Our work must remain accessible, buildable, and maintainable in the future even if `net-pilgrim` is no longer around.
- **Sovereign implementation and hosting:** Systems are built on open protocols (SIP, RTP, VoiceXML, X11, SCTP) and standard runtimes (Netty, GraalVM, WebAssembly, WebSockets) so organizations can implement, audit, and host them on their own infrastructure without forced third-party clouds.
- **Open collaboration with stakeholders:** Transparent repositories and clean architectures make it straightforward to collaborate with internal engineering teams, security auditors, integrators, and other stakeholders.

## Deliberate engineering and AI

We do not encourage excessive use of AI. **Cognitive surrender** — letting automated tools replace architectural judgment, debugging intuition, or ownership of system behavior — erodes the exact skills that keep production systems reliable.

Our rule of thumb is simple:

1. **Deliberate decisions:** Engineers reason through protocols, trade-offs, and failure modes themselves.
2. **Human-first collaboration:** Design reviews, code reviews, and trainings prioritize shared human understanding over generated output volume.
3. **Clear cognitive handoffs:** When work is delegated to AI, scope, constraints, and verification criteria are explicit, and the engineer remains accountable for every line shipped.
