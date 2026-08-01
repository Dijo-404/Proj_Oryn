# Live Genblaze and Backblaze B2 verification

Oryn's live demo path is pinned to the following tested SDK surfaces:

| Package | Version | Used for |
|---|---:|---|
| `genblaze-core` | `0.3.8` | Pipeline execution and canonical manifests |
| `genblaze-gmicloud` | `0.3.5` | GMICloud chat, image, audio, and video connectors |
| `genblaze-s3` | `0.3.6` | Private Backblaze B2 draft-object storage |

The demo provider policy uses these exact models:

| Oryn stage | Provider | Model |
|---|---|---|
| Script | GMICloud through Genblaze | `deepseek-ai/DeepSeek-V3` |
| Hero image | GMICloud through Genblaze | `seedream-5.0-lite` |
| Narration | GMICloud through Genblaze | `elevenlabs-tts-v3` |
| Score | GMICloud through Genblaze | `minimax-music-2.5` |
| Optional video | GMICloud through Genblaze | `seedance-2-0-260128` |

Model availability is checked by the provider at runtime because the GMICloud
catalog can change. Deterministic fake providers remain available for local CI,
but must not be presented as proof of live sponsor usage.

## Credentials

Copy the relevant values from `infra/env/plan-2.env.example` and
`infra/env/plan-3.env.example` into an untracked `.env` file or your deployment
secret manager. At minimum, live verification needs:

```text
GMI_API_KEY
B2_KEY_ID
B2_APP_KEY
B2_REGION
B2_DRAFT_BUCKET
B2_PUBLISHED_BUCKET
B2_PUBLISHED_BUCKET_ID
```

The B2 application key used for the published bucket also needs the
`readBucketRetentions`, `readFileRetentions`, `writeFileRetentions`,
`readFiles`, and `writeFiles` capabilities. The published bucket must have
[Object Lock](https://www.backblaze.com/docs/cloud-storage-object-lock) enabled
before objects are uploaded.

Event Notification setup should use a separate setup key with
`readBucketNotifications` and `writeBucketNotifications`. Set it as
`B2_SETUP_KEY_ID` / `B2_SETUP_APP_KEY`; the script falls back to the normal B2
key only when those variables are absent. Also set `ORYN_B2_WEBHOOK_URL` to the
public HTTPS Delivery endpoint ending in `/webhooks/b2`, and use the same
32-character alphanumeric `B2_EVENT_SIGNING_SECRET` in Backblaze and Delivery.

## Generate with Genblaze and persist to B2

This command makes a real, billable GMICloud image request, uploads the output
and Genblaze manifest to B2, reads the artifact back, and prints non-secret JSON
evidence containing SDK versions, the exact model, B2 URIs, and SHA-256 values:

```bash
set -a
source .env
set +a
uv run --project services/generation python scripts/live_genblaze_b2_smoke.py
```

Keep the JSON output and B2 objects as hackathon demo evidence.

## Verify published-bucket Object Lock

The default command is read-only:

```bash
uv run --project services/delivery python scripts/live_b2_object_lock_check.py
```

To upload a governance-locked proof object, explicitly opt in:

```bash
uv run --project services/delivery python scripts/live_b2_object_lock_check.py --write-proof
```

The proof object cannot be deleted until its one-day retention expires. The
command reads the object metadata back and verifies its hash, retention mode,
and retention timestamp.

## Configure marker Event Notifications

Backblaze must first
[enable Event Notifications](https://www.backblaze.com/docs/cloud-storage-create-and-use-event-notifications)
for the account. Once enabled, verify the signed `_events/` marker rule without
changing account state:

```bash
make live-b2-notifications-check
```

To create or update only Oryn's rule while preserving unrelated bucket rules,
explicitly opt in:

```bash
make configure-b2-notifications
```

The setup command reads the rule back from the B2 Native API and prints a
non-secret summary. It never prints the signing secret or application keys.

## Local verification

Credential-free tests cover the SDK imports, normalized provider boundary,
grounded storyboard output, idempotent B2 writes, read-back hashes, URI parsing,
and Object Lock metadata:

```bash
make test
```

Passing local tests proves the integration contract, not live account access.
The two commands above supply the required runtime evidence.
