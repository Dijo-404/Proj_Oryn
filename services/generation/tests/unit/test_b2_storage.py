from dataclasses import dataclass

import pytest
from oryn_generation.storage import B2Storage, IntegrityError


@dataclass
class Metadata:
    size: int
    metadata: dict[str, str]


class Backend:
    def __init__(self):
        self.objects: dict[str, tuple[bytes, dict[str, str]]] = {}
        self.put_count = 0

    def head(self, key):
        if key not in self.objects:
            return None
        data, metadata = self.objects[key]
        return Metadata(len(data), metadata)

    def put(self, key, data, metadata=None):
        self.put_count += 1
        self.objects[key] = (bytes(data), dict(metadata or {}))

    def get(self, key):
        return self.objects[key][0]

    def delete(self, key):
        self.objects.pop(key, None)


def test_b2_storage_uploads_verifies_and_reuses_identical_content():
    backend = Backend()
    storage = B2Storage("drafts", "", "", "", backend=backend)

    first = storage.put_file("runs/r/image.png", b"image")
    second = storage.put_file("runs/r/image.png", b"image")

    assert first == second
    assert first.uri == "b2://drafts/runs/r/image.png"
    assert storage.get_file(first.key) == b"image"
    assert storage.exists_with_hash(first.key, first.sha256)
    assert backend.put_count == 1


def test_b2_storage_rejects_key_collision_with_different_content():
    storage = B2Storage("drafts", "", "", "", backend=Backend())
    storage.put_file("same-key", b"one")

    with pytest.raises(IntegrityError, match="different hash"):
        storage.put_file("same-key", b"two")
