-- Applied by the service migration runner.  The schema is owned exclusively by Provenance.
CREATE SCHEMA IF NOT EXISTS oryn_provenance;
CREATE TABLE IF NOT EXISTS oryn_provenance.manifests (
  id uuid PRIMARY KEY,
  run_id uuid NOT NULL,
  prepare_idempotency_key text UNIQUE,
  finalize_idempotency_key text UNIQUE,
  candidate_uri text,
  candidate_payload_sha256 char(64),
  final_uri text,
  final_payload_sha256 char(64),
  status text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  finalized_at timestamptz
);
CREATE TABLE IF NOT EXISTS oryn_provenance.signing_keys (
  key_id text PRIMARY KEY, fingerprint_sha256 char(64) NOT NULL, public_key_pem text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS oryn_provenance.verification_attempts (
  id uuid PRIMARY KEY, manifest_id uuid, result text NOT NULL, details jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS oryn_provenance.inbox_messages (message_id uuid PRIMARY KEY, processed_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS oryn_provenance.outbox_events (id uuid PRIMARY KEY, event_type text NOT NULL, payload jsonb NOT NULL, published_at timestamptz);
