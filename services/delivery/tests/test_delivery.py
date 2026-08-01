import hashlib
import hmac
import io
from datetime import datetime, timedelta, timezone

import pytest
from botocore.exceptions import ClientError
from oryn_delivery.api.webhooks_b2 import verify_b2_signature
from oryn_delivery.consumers import PublicationProcessor
from oryn_delivery.storage.b2_notifications import (
    B2NativeNotificationClient,
    B2NotificationConfigurationError,
    ensure_marker_notification_rule,
)
from oryn_delivery.storage.draft import B2DraftStorage, parse_b2_uri
from oryn_delivery.storage.published import B2PublishedStorage, InMemoryPublishedStorage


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
            "retain_until": (
                datetime.now(timezone.utc) + timedelta(days=1)
            ).isoformat(),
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


class FakeB2Client:
    def __init__(self):
        self.objects = {}

    def get_object_lock_configuration(self, **_kwargs):
        return {"ObjectLockConfiguration": {"ObjectLockEnabled": "Enabled"}}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return self.objects[(Bucket, Key)]

    def put_object(
        self,
        Bucket,
        Key,
        Body,
        ContentType,
        Metadata,
        ObjectLockMode,
        ObjectLockRetainUntilDate,
        **_kwargs,
    ):
        data = bytes(Body)
        self.objects[(Bucket, Key)] = {
            "BodyBytes": data,
            "ContentLength": len(data),
            "ContentType": ContentType,
            "Metadata": Metadata,
            "ObjectLockMode": ObjectLockMode,
            "ObjectLockRetainUntilDate": ObjectLockRetainUntilDate,
        }

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)]["BodyBytes"])}


def test_b2_draft_uri_parsing_and_read():
    client = FakeB2Client()
    client.objects[("drafts", "runs/r/file name.json")] = {"BodyBytes": b"{}"}
    storage = B2DraftStorage(key_id="", app_key="", region="", client=client)

    assert parse_b2_uri("b2://drafts/runs/r/file%20name.json") == (
        "drafts",
        "runs/r/file name.json",
    )
    assert storage.get("b2://drafts/runs/r/file%20name.json") == b"{}"
    with pytest.raises(ValueError):
        parse_b2_uri("https://example.com/file")


def test_b2_published_storage_applies_and_verifies_object_lock():
    client = FakeB2Client()
    store = B2PublishedStorage(
        bucket="published", key_id="", app_key="", region="", client=client
    )
    retain_until = (datetime.now(timezone.utc) + timedelta(days=1)).replace(
        microsecond=0
    )

    store.verify_bucket_object_lock()
    first = store.put_immutable(
        "projects/p/manifest.json",
        b"manifest",
        "application/json",
        "compliance",
        retain_until,
    )
    second = store.put_immutable(
        "projects/p/manifest.json",
        b"manifest",
        "application/json",
        "compliance",
        retain_until,
    )

    assert first == second
    assert first.sha256 == hashlib.sha256(b"manifest").hexdigest()
    assert first.retention_mode == "compliance"


class FakeB2NotificationAPI:
    def __init__(self, rules):
        self.rules = rules
        self.set_body = None

    def __call__(self, method, url, body, headers):
        if url.endswith("b2_authorize_account"):
            assert method == "GET"
            assert headers["Authorization"].startswith("Basic ")
            return {
                "authorizationToken": "token",
                "apiInfo": {
                    "storageApi": {
                        "apiUrl": "https://api.example.test",
                        "allowed": {
                            "capabilities": [
                                "readBucketNotifications",
                                "writeBucketNotifications",
                            ]
                        },
                    }
                },
            }
        assert headers["Authorization"] == "token"
        if "b2_get_bucket_notification_rules?bucketId=" in url:
            assert method == "GET"
            assert body is None
            return [{"bucketId": "bucket-id", "eventNotificationRules": self.rules}]
        assert method == "POST"
        assert url.endswith("b2_set_bucket_notification_rules")
        self.set_body = body[0]
        self.rules = self.set_body["eventNotificationRules"]
        return [
            {
                "bucketId": self.set_body["bucketId"],
                "eventNotificationRules": self.rules,
            }
        ]


def test_b2_notification_configurator_preserves_unrelated_rules_and_hides_secret():
    unrelated = {
        "name": "other-rule",
        "eventTypes": ["b2:ObjectDeleted:Delete"],
        "isEnabled": True,
        "objectNamePrefix": "archive/",
        "targetConfiguration": {"targetType": "webhook", "url": "https://other.test"},
    }
    api = FakeB2NotificationAPI([unrelated])
    client = B2NativeNotificationClient(
        key_id="key", app_key="secret", request_json=api
    )

    with pytest.raises(B2NotificationConfigurationError):
        ensure_marker_notification_rule(
            client,
            bucket_id="bucket-id",
            webhook_url="https://oryn.test/webhooks/b2",
            signing_secret="a" * 32,
        )

    result = ensure_marker_notification_rule(
        client,
        bucket_id="bucket-id",
        webhook_url="https://oryn.test/webhooks/b2",
        signing_secret="a" * 32,
        apply=True,
    )

    assert result["changed"] is True
    assert result["signed"] is True
    assert "a" * 32 not in str(result)
    assert api.set_body["eventNotificationRules"][0] == unrelated
    assert api.set_body["eventNotificationRules"][1]["objectNamePrefix"] == "_events/"


def test_b2_notification_verifier_is_idempotent():
    desired = {
        "name": "oryn-marker-events",
        "eventTypes": ["b2:ObjectCreated:Upload"],
        "isEnabled": True,
        "objectNamePrefix": "_events/",
        "targetConfiguration": {
            "targetType": "webhook",
            "url": "https://oryn.test/webhooks/b2",
            "hmacSha256SigningSecret": "z" * 32,
        },
    }
    api = FakeB2NotificationAPI([desired])
    client = B2NativeNotificationClient(
        key_id="key", app_key="secret", request_json=api
    )

    result = ensure_marker_notification_rule(
        client,
        bucket_id="bucket-id",
        webhook_url="https://oryn.test/webhooks/b2",
        signing_secret="z" * 32,
    )

    assert result["changed"] is False
    assert api.set_body is None
