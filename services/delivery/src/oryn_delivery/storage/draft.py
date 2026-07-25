from typing import Protocol


class DraftStorage(Protocol):
    def get(self, uri: str) -> bytes: ...
