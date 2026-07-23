# Oryn
### Automated release-to-media pipeline with cryptographic provenance
Backblaze Generative AI Media Hackathon

---

## Chosen idea and why

Three concepts were evaluated: Oryn, TerraVision (auto-generated infra diagrams from Terraform state), and ComplianceSentinel (automated video redaction with audit trail). All three fit the B2 + Genblaze stack equally well on paper. Oryn wins on three practical grounds:

1. Broadest relatable problem. Every software team ships releases and skips video. TerraVision only lands with DevOps-heavy audiences. ComplianceSentinel needs realistic sensitive footage to demo convincingly, which is awkward to fake well live.
2. Lowest diagram-accuracy risk. TerraVision depends on text-to-image models drawing topologically correct infra diagrams with legible labels. That is a known weak spot for image generation models. Getting it wrong on stage is worse than not doing it at all.
3. Cleanest demo arc. Tag a release, watch it fail over, watch it get verified, watch it publish, try to delete it and get refused. Six beats, all visual, nothing narrated off slides.

Oryn's real risk is execution, not concept. That risk is addressed directly in the scope section below, not glossed over.

---

## The problem

Release notes are written for search engines and changelogs, not people. Turning a release into a watchable recap needs a script writer, a designer, and a video editor, so only major versions ever get one. Everything else goes unnoticed.

At the same time, as teams lean on AI for marketing and docs content, legal and DevRel teams are getting nervous about proving what was claimed, when, and from what source. A hallucinated feature claim in an auto-generated video is a real liability, not a hypothetical one.

Oryn solves both: it turns every tagged release into a short narrated video, a hero image, and an audio clip, fully automated, and every asset carries a cryptographic record tying it back to the exact commit it came from.

---

## Pipeline architecture

```
GitHub release tag
      |
      v
Webhook -> Genblaze Pipeline triggered
      |
      v
Step 1: LLM parses release markdown into a structured storyboard script
      |
      v
Fan out (parallel):
  - Image step: FLUX / Seedream (via GMI Cloud) -> hero/diagram stills
  - Audio step: ElevenLabs / LMNT -> narration
  - Score step: Stable Audio / MiniMax -> background bed
      |
      v
Step: Motion assembly (see scope note below on video vs. template motion)
      |
      v
Step: Custom Step shells out to ffmpeg, stitches final MP4
      |
      v
Manifest generated (SHA-256 hash + Ed25519 signature, embedded in file metadata)
      |
      v
Human approval gate (dashboard, approve/reject, nothing auto-publishes)
      |
      v
Upload to B2 bucket, Object Lock enabled
      |
      v
B2 Event Notification fires -> posts to Slack / updates changelog page
```

Every stage that calls an external model gets a `fallback_models=[...]` list, so a rate-limited or down provider is silently swapped for the next one instead of failing the run.

---

## Genblaze usage, in detail

- **Chained, multi-provider steps.** Script generation feeds image, audio, and score steps in parallel, which feed the assembly step. Not a single API call wrapped in a UI.
- **Fallback chains on every generation stage.** Primary model fails, next model in the list picks it up silently. This is tested deliberately, not assumed to work.
- **Retry policy tuning.** Conservative policy (few retries, longer backoff) on expensive video/image stages to avoid duplicate billing. Aggressive policy on cheap text steps.
- **StepCache during development.** Every local test run reuses cached outputs instead of burning GMI Cloud credits repeatedly.
- **Custom Step for ffmpeg assembly.** Genblaze doesn't stitch clips natively. A custom Step class wraps ffmpeg, which still slots into the pipeline and still produces a manifest. This is roughly a day of work, not an architecture problem.
- **Manifest and replay.** Every output gets a manifest recording the exact prompt, model, provider, and parameters used. `genblaze verify output.mp4` re-hashes the file locally to confirm nothing changed. `genblaze replay manifest.json` reproduces the run.

---

## B2 usage, in detail

Three features, each doing a real job, not a bucket used as a dumping ground:

| Feature | What it does here | Why it's meaningful |
|---|---|---|
| **Object Lock** | Applied to the bucket holding published manifests and final MP4s | Once published, nobody, including someone with bucket access, can alter what the video claims. This is the legal-defensibility story. |
| **Event Notifications** | Fires when the final MP4 and manifest land in the bucket | Triggers the Slack post / changelog update automatically. No polling, no fragile cron job. |
| **Lifecycle Rules** | Applied to a `/drafts/` prefix | Rejected takes and intermediate storyboard frames age out automatically instead of running up storage costs. |

---

## Provenance: go one step past hashing

A SHA-256 hash proves a file hasn't changed since it was hashed. It does not prove who produced it. For the compliance story to survive a sharp question from a judge, sign the manifest with Ed25519 and publish the verification key alongside the project.

Demo line: "verify signature," not just "verify hash." Same effort to build, materially stronger claim.

---

## Scope cuts for a 3-week, 2-3 person build

The single biggest risk to this project is treating "text to video" as a solved, cheap, fast step. It is not. Kling, Runway, and Luma calls are slow and expensive, and chaining several of them on every test run will burn time and credits fast.

**Default path for the MVP:** skip true video generation. Take the generated hero image and animate it with a simple pan/zoom motion layer synced to the narration audio, assembled with ffmpeg. This is fast, cheap, deterministic, and still produces a genuinely watchable clip.

**Stretch feature:** wire in a real video-gen call (Kling with Runway/Luma as fallback) and use it once, on the demo's hero release, as the moment that shows the pipeline's full capability. Don't run it on every test iteration.

**Further cuts if time gets tight:**
- Audio changelog track (the podcast/Slack-digest clip) is a nice-to-have. Cut first if week three runs short.
- Approval dashboard stays minimal: a list of pending runs and an approve button. Not a CMS.

**Before week one ends, decide:**
- Which sample repo you're demoing on. Pick one with punchy, personality-heavy changelog entries. A dry bug-fix changelog makes for a dry demo no matter how good the pipeline is.
- Sign up for GMI Cloud credits immediately. They're first-come.

---

## 3-week build plan

**Week 1 — Static pipeline, no infrastructure.**
Ignore the webhook, the dashboard, everything event-driven. Get one hard-coded release string running through the full pipeline manually: script, one image, motion-assembled clip, one audio track, stored and signed. Ugly is fine. `pip install genblaze[gmicloud]`, authenticate B2 via `S3StorageBackend.for_backblaze("bucket")`, implement StepCache immediately so testing doesn't drain credits.

**Week 2 — Wiring and governance.**
Real GitHub webhook (FastAPI or a Lambda, async so it doesn't time out on the webhook connection). Fallback chains on every generation stage, tested by deliberately breaking a primary provider's credentials. All three B2 features configured and actually firing. Minimal approval dashboard: pending list, MP4 preview, manifest display, verify button.

**Week 3 — Polish, demo, submission.**
Lock the demo repo and script. Record the 3-minute demo. Write the B2/Genblaze usage explanation and the providers list for Devpost. Double-check the GitHub repo access requirement below before submitting.

---

## Live demo script (3 minutes)

1. Tag a real release on the sample repo. Proves it's event-driven, not pre-rendered.
2. Cut to the dashboard, show the pipeline running stage by stage.
3. Kill one provider's credentials mid-run. Audience watches the fallback trigger and the run complete anyway.
4. Show the finished video. Click "verify" on the manifest, confirm the signature matches.
5. Show it landing in Slack automatically, triggered by the B2 event, not a poll.
6. Closer: try to delete the published manifest. Let Object Lock refuse.

---

## Devpost submission checklist

- **Working app URL** — deployed dashboard, judges need to actually open it.
- **GitHub repo** — public, or private with contributor access granted to `https://github.com/b2genblaze` for review.
- **Providers and models list:**
  - Text/script: LLM of choice (via GMI Cloud)
  - Image: FLUX or Seedream (via GMI Cloud)
  - Video (stretch only): Kling, fallback Runway Gen-4 Turbo, fallback Luma Ray-2
  - Audio/score: Stable Audio or MiniMax
  - Voice: ElevenLabs or LMNT
- **B2 and Genblaze usage explanation** — use the two tables above almost verbatim, they map directly to what judges are told to look for.
- **Demo video** — the six-beat script above, live, not narrated slides.

---

## Honest assessment

Concept: strong, directly aligned with how the hackathon is scored on utility, production readiness, B2 depth, and Genblaze depth.

Real risk: integration surface across script, image, audio, video, assembly, signing, three B2 features, webhook, and a dashboard is a lot for three weeks. The pan/zoom-over-video-gen default is the single change that makes the timeline realistic without cutting the story judges actually care about.

Net: build the MVP path, treat real video generation as a one-time flourish for the demo, sign the manifest instead of just hashing it, and this is a genuinely competitive submission.
