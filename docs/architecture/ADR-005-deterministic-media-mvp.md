# ADR-005: Deterministic motion video for the MVP

## Status

Accepted

## Context

True text/image-to-video calls are slow, expensive, nondeterministic, and
provider-dependent. The project has three weeks and needs repeated end-to-end
tests plus a reliable live demo.

## Options considered

| Option | Benefits | Costs |
|---|---|---|
| True generated video for every run | Visually ambitious | Highest time, cost, and reliability risk |
| Pan/zoom image with narration | Fast, inexpensive, deterministic | Less visually novel |
| No video, image/audio only | Lowest risk | Weakens the core product/demo |

## Decision

Use a generated hero image animated with deterministic FFmpeg pan/zoom,
narration, optional score, and captions. Keep true generated video behind a
disabled-by-default policy and separate stretch queue.

## Rationale

- The deterministic path can run repeatedly in CI and demo rehearsals.
- It preserves the watchable-video product promise.
- It lets the team invest in provenance, failover, approval, and B2 depth.

## Trade-offs

- The MVP is less cinematic than a multi-shot generated video.
- FFmpeg composition and audio quality still require validation.

## Consequences

- The Assembly Service is a first-class service.
- Live-provider video is attempted only after the complete MVP path is stable.
- A generated-video demo asset must never be a dependency for approval,
  provenance, or publication acceptance.

## Revisit trigger

- The deterministic pipeline passes two consecutive full rehearsals.
- Provider latency/cost measurements fit the run budget with fallback.

