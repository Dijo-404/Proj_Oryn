CREATE SCHEMA IF NOT EXISTS oryn_delivery;
CREATE TABLE IF NOT EXISTS oryn_delivery.publications (id uuid PRIMARY KEY, idempotency_key text UNIQUE NOT NULL, run_id uuid NOT NULL, status text NOT NULL, published_prefix text, manifest_sha256 char(64), retention jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS oryn_delivery.b2_events (event_id text PRIMARY KEY, payload jsonb NOT NULL, received_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS oryn_delivery.delivery_attempts (id uuid PRIMARY KEY, publication_id uuid NOT NULL, channel text NOT NULL, destination_hash char(64) NOT NULL, status text NOT NULL, UNIQUE(publication_id, channel, destination_hash));
CREATE TABLE IF NOT EXISTS oryn_delivery.inbox_messages (message_id uuid PRIMARY KEY, processed_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS oryn_delivery.outbox_events (id uuid PRIMARY KEY, event_type text NOT NULL, payload jsonb NOT NULL, published_at timestamptz);
