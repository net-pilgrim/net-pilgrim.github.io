---
title: Building lightweight live training slides with Deck
date: 2026-12-26
summary: How net-pilgrim/deck delivers synchronized Reveal.js slides, hand-drawn Rough.js annotations, private speaker notes, and audience questions in a 275-line zero-dependency Node.js server.
tags: trainings, nodejs, sse, revealjs, open-source
---

[net-pilgrim/deck](https://github.com/net-pilgrim/deck) grew out of frustration with existing slide delivery platforms. We genuinely loved tools like [Slidev](https://sli.dev/) and [Marp](https://marp.app/) for authoring Markdown slides, but neither was quite the right fit for our live training use cases.

During interactive workshops, we wanted attendees to follow the presenter's exact slide and fragment in real time, see whiteboard-style annotations drawn live on top of diagrams, keep presenter speaker notes strictly private on the server, and let participants pin questions directly onto slides — without pulling in a heavy build pipeline or locking course material into a third-party platform.

So we built a small, self-hostable presentation server on top of [Reveal.js](https://revealjs.com/), Server-Sent Events (SSE), and a [Rough.js](https://roughjs.com/) SVG drawing overlay. The core relay (`server.mjs`) is roughly 275 lines of plain JavaScript using only Node.js built-ins.

## Architecture at a glance

One authenticated presenter drives slides, fragments, and live drawings while audience browsers follow in real time over SSE — with no WebSocket framework or database required:

```mermaid
sequenceDiagram
    participant P as Presenter
    participant S as server.mjs (Node.js)
    participant V as Audience Viewers

    P->>S: GET /?token=...
    S-->>P: Set HttpOnly deck_token cookie
    V->>S: GET /slides.md
    S-->>V: Markdown (speaker notes stripped)
    P->>S: POST /pos (slide & fragment)
    S-->>V: SSE event: pos
    P->>S: POST /item (Rough.js stroke)
    S-->>V: SSE event: item
    V->>S: POST /question (pinned question)
    S-->>P: SSE event: question
```

## Key engineering choices

- **Zero-dependency core:** `server.mjs` imports only Node.js standard modules (`node:http`, `node:crypto`, `node:fs/promises`, `node:path`). Heavy export libraries (`puppeteer-core` and `pptxgenjs`) are loaded lazily on demand only when invoking `/export.pdf` or `/export.pptx`.
- **Token-cookie auth & private speaker notes:** Visiting `/?token=<TOKEN>` verifies the presenter secret with `crypto.timingSafeEqual`, sets an `HttpOnly` cookie, and redirects to `/` so the token never lingers in the address bar. Unauthenticated viewers requesting `/slides.md` receive Markdown with `Note:` blocks and `<aside class="notes">` stripped server-side (while preserving fenced code blocks intact).
- **Shared SVG annotation coordinates:** Pen, line, rectangle, and ellipse annotations are drawn with Rough.js in a normalized SVG coordinate space, keeping highlights aligned across laptops, tablets, and projectors.
- **Bounded audience interaction:** Viewers can pin private notes in `localStorage` or submit pinned questions directly to the presenter's panel (`POST /question`, capped at 300 characters, 30 per slide, and 200 total).
- **Proxy-friendly SSE:** A 25-second keep-alive heartbeat prevents reverse proxies from dropping idle viewer streams, and the entire server can also run on Cloudflare Workers (Static Assets + SQLite Durable Object) or inside a single Docker container.

## Core HTTP & SSE endpoints

| Endpoint | Auth | Purpose |
| :--- | :--- | :--- |
| `GET /events` | Optional | SSE stream (`state`, `pos`, `item`, `edit`, `question`, `cmd`) |
| `GET /slides.md` | Optional | Serves slides with speaker notes stripped for viewers |
| `POST /pos` | Presenter | Broadcasts active `{ h, v, f }` slide and fragment position |
| `POST /item` | Presenter | Broadcasts a Rough.js drawing stroke for the current slide |
| `POST /question` | Public | Pins an audience question for the presenter |
| `POST /cmd` | Presenter | Remote-controls slide advance (`next` / `prev`) |
| `GET /export.pdf` | Presenter | Exports slides with drawings (or `?vector=1` selectable text) |
| `GET /export.pptx` | Presenter | Exports PowerPoint slides with embedded speaker notes |

## Quick start

Run with Docker (bind-mounting `public/` read-only so editing `public/slides.md` refreshes immediately without rebuilding) or directly with Node.js 22+:

```bash
git clone https://github.com/net-pilgrim/deck.git
cd deck

# Option 1: Docker (includes Chromium for PDF/PPTX export)
./run.sh

# Option 2: Zero-install core server with Node.js 22+
node server.mjs
```

Slides can also be driven remotely from any script or clicker bridge:

```bash
curl -X POST \
  -H 'x-token: <TOKEN>' \
  -H 'content-type: application/json' \
  -d '{"cmd":"next"}' \
  http://localhost:3000/cmd
```

> Everything stays in plain Markdown and standard web protocols — easy to version-control alongside training labs, easy to inspect, and completely free of vendor lock-in.
