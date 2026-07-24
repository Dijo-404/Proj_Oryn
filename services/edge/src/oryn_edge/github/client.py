"""Least-privilege GitHub App and OAuth HTTP clients."""

import time
from typing import Any
from urllib.parse import quote

import httpx
import jwt


class GitHubApiError(RuntimeError):
    pass


class GitHubAppClient:
    def __init__(
        self,
        app_id: str,
        private_key: str,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.app_id = app_id
        self.private_key = private_key.replace("\\n", "\n")
        self.client = client or httpx.AsyncClient(
            base_url="https://api.github.com",
            timeout=httpx.Timeout(5.0),
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        self._tokens: dict[int, tuple[str, float]] = {}

    def _app_jwt(self) -> str:
        if not self.app_id or not self.private_key:
            raise GitHubApiError("GitHub App credentials are not configured")
        now = int(time.time())
        return str(
            jwt.encode(
                {"iat": now - 30, "exp": now + 540, "iss": self.app_id},
                self.private_key,
                algorithm="RS256",
            )
        )

    async def _installation_token(self, installation_id: int) -> str:
        cached = self._tokens.get(installation_id)
        if cached is not None and cached[1] > time.time() + 60:
            return cached[0]
        response = await self.client.post(
            f"/app/installations/{installation_id}/access_tokens",
            headers={"Authorization": f"Bearer {self._app_jwt()}"},
        )
        if response.status_code != 201:
            raise GitHubApiError(
                f"GitHub installation token request failed: {response.status_code}"
            )
        value = response.json()
        token = str(value["token"])
        self._tokens[installation_id] = (token, time.time() + 540)
        return token

    async def _get(self, path: str, installation_id: int) -> dict[str, Any]:
        token = await self._installation_token(installation_id)
        response = await self.client.get(path, headers={"Authorization": f"Bearer {token}"})
        if response.status_code != 200:
            raise GitHubApiError(f"GitHub API request failed: {response.status_code}")
        value: dict[str, Any] = response.json()
        return value

    async def get_tag_ref(
        self, repository_full_name: str, tag_name: str, installation_id: int
    ) -> tuple[str, str]:
        value = await self._get(
            f"/repos/{repository_full_name}/git/ref/tags/{quote(tag_name, safe='')}",
            installation_id,
        )
        target = value["object"]
        return str(target["type"]), str(target["sha"])

    async def get_tag_object(
        self, repository_full_name: str, object_sha: str, installation_id: int
    ) -> tuple[str, str]:
        value = await self._get(
            f"/repos/{repository_full_name}/git/tags/{object_sha}",
            installation_id,
        )
        target = value["object"]
        return str(target["type"]), str(target["sha"])


class GitHubOAuthClient:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(5.0))

    async def exchange_code(self, code: str) -> str:
        response = await self.client.post(
            "https://github.com/login/oauth/access_token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "code": code,
                "redirect_uri": self.redirect_uri,
            },
            headers={"Accept": "application/json"},
        )
        if response.status_code != 200 or "access_token" not in response.json():
            raise GitHubApiError("GitHub OAuth code exchange failed")
        return str(response.json()["access_token"])

    async def current_user(self, access_token: str) -> tuple[int, str]:
        response = await self.client.get(
            "https://api.github.com/user",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
            },
        )
        if response.status_code != 200:
            raise GitHubApiError("GitHub OAuth user lookup failed")
        value = response.json()
        return int(value["id"]), str(value["login"])
