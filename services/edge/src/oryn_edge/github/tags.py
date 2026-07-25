"""Resolve lightweight or recursively annotated Git tags to an exact commit."""

import re
from typing import Protocol

GIT_SHA = re.compile(r"^[0-9a-f]{40}$")


class GitDataClient(Protocol):
    async def get_tag_ref(
        self, repository_full_name: str, tag_name: str, installation_id: int
    ) -> tuple[str, str]: ...

    async def get_tag_object(
        self, repository_full_name: str, object_sha: str, installation_id: int
    ) -> tuple[str, str]: ...


async def resolve_tag_commit(
    client: GitDataClient,
    repository_full_name: str,
    tag_name: str,
    installation_id: int,
    *,
    maximum_depth: int = 8,
) -> str:
    object_type, object_sha = await client.get_tag_ref(
        repository_full_name, tag_name, installation_id
    )
    visited: set[str] = set()
    for _ in range(maximum_depth + 1):
        if object_type == "commit":
            if GIT_SHA.fullmatch(object_sha) is None:
                raise ValueError("GitHub returned an invalid commit SHA")
            return object_sha
        if object_type != "tag" or object_sha in visited:
            raise ValueError("tag ref did not resolve to a commit")
        visited.add(object_sha)
        object_type, object_sha = await client.get_tag_object(
            repository_full_name, object_sha, installation_id
        )
    raise ValueError("annotated tag chain exceeds maximum depth")
