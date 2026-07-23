# ADR-004: Canonical Ed25519 signed sidecar manifests

## Status

Accepted

## Context

A file hash proves that bytes match a recorded digest but not who made the
record. Oryn needs authorship and tamper evidence tied to source, provider steps,
approval, and output artifacts. Embedding the final manifest hash into the MP4
would modify the MP4 and create a circular dependency.

## Options considered

| Option | Benefits | Costs |
|---|---|---|
| SHA-256 only | Very simple | No producer authentication |
| HMAC manifest | Simple verification for trusted systems | Verifiers need the shared secret |
| Ed25519 signed manifest | Public verification, compact keys/signatures | Requires key lifecycle and canonical bytes |
| C2PA in MVP | Industry-oriented media provenance | Larger integration and interoperability scope |

## Decision

Create an unsigned candidate manifest for review and bind approval to its hash.
After approval, add the approval record, canonicalize the final Oryn JSON
payload using RFC 8785 semantics, sign those bytes with Ed25519, and store the
manifest and detached signature beside final assets. Finalize and hash the MP4
before constructing the candidate.

## Rationale

- Anyone with the public key can verify the signature.
- Ed25519 is compact and well supported.
- Canonicalization prevents insignificant JSON formatting differences from
  changing verification bytes.
- Sidecars avoid a circular MP4/manifest hash design.
- Binding approval to the candidate hash prevents media/manifest changes between
  review and final signing.

## Trade-offs

- The team must protect, identify, rotate, and publish verification keys.
- Sidecars can be separated from media, so the MP4 embeds a run/manifest locator
  but verification still needs the manifest.
- This is Oryn provenance, not a claim of full C2PA interoperability.

## Consequences

- Private keys exist only in Provenance Service secrets.
- Manifests carry a `key_id`; public keys remain available after rotation.
- The verifier uses pinned canonicalization test vectors.
- The Genblaze manifest is hashed and referenced inside the Oryn manifest.

## Revisit trigger

- Distribution channels require embedded C2PA credentials.
- A managed KMS/HSM with Ed25519 support becomes necessary for production.
