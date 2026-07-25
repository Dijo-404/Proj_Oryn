import json

import pytest

from oryn_edge.github.normalization import (
    canonical_snapshot_bytes,
    normalized_release,
    snapshot_sha256,
)
from oryn_edge.github.signatures import sign_body, verify_signature
from oryn_edge.github.tags import resolve_tag_commit


class FakeGit:
    def __init__(self, annotated: bool) -> None:
        self.annotated = annotated

    async def get_tag_ref(
        self, repository_full_name: str, tag_name: str, installation_id: int
    ) -> tuple[str, str]:
        assert repository_full_name == "owner/repository"
        assert tag_name == "v1"
        assert installation_id == 7
        return ("tag", "a" * 40) if self.annotated else ("commit", "c" * 40)

    async def get_tag_object(
        self, repository_full_name: str, object_sha: str, installation_id: int
    ) -> tuple[str, str]:
        assert object_sha == "a" * 40
        return "commit", "c" * 40


def test_official_github_hmac_vector() -> None:
    body = b"Hello, World!"
    signature = "sha256=757107ea0eb2509fc211221cce984b8a37570b6d7586c22c46f4379c8b043e17"
    assert sign_body("It's a Secret to Everybody", body) == signature
    assert verify_signature("It's a Secret to Everybody", body, signature)
    assert not verify_signature("It's a Secret to Everybody", b"changed", signature)
    assert not verify_signature("secret", b"not-json", None)


@pytest.mark.parametrize("annotated", [False, True])
async def test_lightweight_and_annotated_tags_resolve_to_commit(annotated: bool) -> None:
    assert await resolve_tag_commit(FakeGit(annotated), "owner/repository", "v1", 7) == "c" * 40


def test_release_normalization_and_hash_order_are_stable() -> None:
    payload = {
        "repository": {"full_name": "owner/repository", "id": 1},
        "release": {
            "published_at": "2026-07-23T10:15:30.123Z",
            "html_url": "https://github.com/owner/repository/releases/tag/v1",
            "tag_name": "v1",
            "id": 2,
            "body": "first\r\nsecond",
            "author": {"login": "reviewer"},
            "name": "Release",
        },
    }
    snapshot = normalized_release(payload, delivery_id="delivery", commit_sha="c" * 40)
    reordered = json.loads(json.dumps(snapshot))
    assert canonical_snapshot_bytes(snapshot) == canonical_snapshot_bytes(reordered)
    assert snapshot_sha256(snapshot) == snapshot_sha256(reordered)
    assert snapshot["body"] == "first\nsecond"
