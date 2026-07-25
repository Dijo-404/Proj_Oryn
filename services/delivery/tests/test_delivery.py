import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from oryn_delivery.api.webhooks_b2 import verify_b2_signature
from oryn_delivery.consumers import PublicationProcessor
from oryn_delivery.storage.published import InMemoryPublishedStorage


class Draft:
    def __init__(self, values):
        self.values = values

    def get(self, uri):
        return self.values[uri]


def test_publication_writes_marker_after_package_and_is_idempotent():
    data = {
        "runs/r/manifest.json": b"manifest",
        "runs/r/manifest.sig": b"signature",
        "runs/r/release.mp4": b"video",
    }
    store = InMemoryPublishedStorage()
    processor = PublicationProcessor(Draft(data), store, "published")

    def ref(uri, filename):
        return {
            "uri": uri,
            "filename": filename,
            "sha256": hashlib.sha256(data[uri]).hexdigest(),
        }

    command = {
        "run_id": "r",
        "publication_id": "p",
        "project_id": "project",
        "tag_name": "v1",
        "idempotency_key": "once",
        "signed_manifest": ref("runs/r/manifest.json", "manifest.json"),
        "detached_signature": ref("runs/r/manifest.sig", "manifest.sig"),
        "artifacts": [ref("runs/r/release.mp4", "release.mp4")],
        "retention": {
            "mode": "compliance",
            "retain_until": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        },
    }
    result = processor.publish(command)
    assert processor.publish(command) == result
    assert store.head("_events/p.json").sha256 == result["publication_marker"]["sha256"]
    assert len(result["published_objects"]) == 3


def test_b2_signature_is_checked_against_raw_bytes():
    raw, secret = b'{"events":[]}', "x" * 32
    signature = "v1=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    assert verify_b2_signature(raw, signature, secret)
    assert not verify_b2_signature(raw + b" ", signature, secret)
