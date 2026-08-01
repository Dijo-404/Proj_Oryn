from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

JsonRequest = Callable[[str, str, Any | None, dict[str, str]], Any]


class B2NotificationConfigurationError(RuntimeError):
    pass


class B2NativeNotificationClient:
    """Small B2 Native API client limited to Event Notification rules."""

    def __init__(
        self,
        *,
        key_id: str,
        app_key: str,
        request_json: JsonRequest | None = None,
    ) -> None:
        if not key_id or not app_key:
            raise ValueError("B2 notification setup requires a key id and app key")
        self._key_id = key_id
        self._app_key = app_key
        self._request_json = request_json or _request_json
        self._api_url = ""
        self._authorization_token = ""

    def authorize(self, *, require_write: bool = False) -> None:
        credentials = base64.b64encode(
            f"{self._key_id}:{self._app_key}".encode()
        ).decode("ascii")
        response = self._request_json(
            "GET",
            "https://api.backblazeb2.com/b2api/v4/b2_authorize_account",
            None,
            {"Authorization": f"Basic {credentials}"},
        )
        storage_api = (response.get("apiInfo") or {}).get("storageApi") or {}
        allowed = storage_api.get("allowed") or {}
        capabilities = set(allowed.get("capabilities") or [])
        needed = {"readBucketNotifications"}
        if require_write:
            needed.add("writeBucketNotifications")
        missing = sorted(needed - capabilities)
        if missing:
            raise B2NotificationConfigurationError(
                "B2 setup key is missing capabilities: " + ", ".join(missing)
            )
        self._api_url = str(storage_api.get("apiUrl") or "").rstrip("/")
        self._authorization_token = str(response.get("authorizationToken") or "")
        if not self._api_url or not self._authorization_token:
            raise B2NotificationConfigurationError(
                "B2 authorization response did not include the Native API endpoint"
            )

    def get_rules(self, bucket_id: str) -> list[dict[str, Any]]:
        self._require_authorized()
        query = urlencode({"bucketId": bucket_id})
        response = self._request_json(
            "GET",
            f"{self._api_url}/b2api/v4/b2_get_bucket_notification_rules?{query}",
            None,
            {"Authorization": self._authorization_token},
        )
        return list(
            _bucket_response(response, bucket_id).get("eventNotificationRules") or []
        )

    def set_rules(
        self, bucket_id: str, rules: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        response = self._call(
            "b2_set_bucket_notification_rules",
            [{"bucketId": bucket_id, "eventNotificationRules": rules}],
        )
        return list(
            _bucket_response(response, bucket_id).get("eventNotificationRules") or []
        )

    def _call(self, operation: str, body: Any) -> Any:
        self._require_authorized()
        return self._request_json(
            "POST",
            f"{self._api_url}/b2api/v4/{operation}",
            body,
            {"Authorization": self._authorization_token},
        )

    def _require_authorized(self) -> None:
        if not self._api_url or not self._authorization_token:
            raise RuntimeError("authorize() must be called before using the B2 client")


def ensure_marker_notification_rule(
    client: B2NativeNotificationClient,
    *,
    bucket_id: str,
    webhook_url: str,
    signing_secret: str,
    rule_name: str = "oryn-marker-events",
    apply: bool = False,
) -> dict[str, Any]:
    """Verify or idempotently apply Oryn's signed ``_events/`` webhook rule."""

    _validate_rule_inputs(bucket_id, webhook_url, signing_secret, rule_name)
    client.authorize(require_write=apply)
    current = client.get_rules(bucket_id)
    desired = {
        "eventTypes": ["b2:ObjectCreated:Upload"],
        "isEnabled": True,
        "name": rule_name,
        "objectNamePrefix": "_events/",
        "targetConfiguration": {
            "customHeaders": [],
            "hmacSha256SigningSecret": signing_secret,
            "targetType": "webhook",
            "url": webhook_url,
        },
    }
    existing = next((rule for rule in current if rule.get("name") == rule_name), None)
    if existing is not None and _rule_matches(existing, desired):
        return _public_result(existing, changed=False)
    if not apply:
        raise B2NotificationConfigurationError(
            f"B2 marker notification rule {rule_name!r} is missing or does not match"
        )
    if existing is not None and existing.get("isSuspended"):
        raise B2NotificationConfigurationError(
            f"B2 notification rule {rule_name!r} is suspended and must be removed before replacement"
        )

    replacement = [rule for rule in current if rule.get("name") != rule_name]
    replacement.append(desired)
    updated = client.set_rules(bucket_id, replacement)
    confirmed = next((rule for rule in updated if rule.get("name") == rule_name), None)
    if confirmed is None or not _rule_matches(confirmed, desired):
        raise B2NotificationConfigurationError(
            "B2 did not return the expected marker notification rule after update"
        )
    return _public_result(confirmed, changed=True)


def _rule_matches(actual: dict[str, Any], desired: dict[str, Any]) -> bool:
    target = actual.get("targetConfiguration") or {}
    desired_target = desired["targetConfiguration"]
    return (
        sorted(actual.get("eventTypes") or []) == sorted(desired["eventTypes"])
        and actual.get("isEnabled") is True
        and not actual.get("isSuspended", False)
        and actual.get("objectNamePrefix") == desired["objectNamePrefix"]
        and target.get("targetType") == "webhook"
        and target.get("url") == desired_target["url"]
        and target.get("hmacSha256SigningSecret")
        == desired_target["hmacSha256SigningSecret"]
    )


def _public_result(rule: dict[str, Any], *, changed: bool) -> dict[str, Any]:
    target = rule.get("targetConfiguration") or {}
    return {
        "ok": True,
        "changed": changed,
        "name": rule.get("name"),
        "event_types": rule.get("eventTypes") or [],
        "object_name_prefix": rule.get("objectNamePrefix"),
        "target_type": target.get("targetType"),
        "url": target.get("url"),
        "signed": bool(target.get("hmacSha256SigningSecret")),
    }


def _validate_rule_inputs(
    bucket_id: str, webhook_url: str, signing_secret: str, rule_name: str
) -> None:
    if not bucket_id:
        raise ValueError("B2 published bucket id is required")
    if not webhook_url.startswith("https://"):
        raise ValueError("B2 webhook URL must use HTTPS")
    if not re.fullmatch(r"[A-Za-z0-9]{32}", signing_secret):
        raise ValueError("B2 event signing secret must be 32 alphanumeric characters")
    if not re.fullmatch(r"[A-Za-z0-9-]{6,63}", rule_name) or rule_name.startswith(
        "b2-"
    ):
        raise ValueError("B2 notification rule name is invalid")


def _bucket_response(response: Any, bucket_id: str) -> dict[str, Any]:
    if isinstance(response, list):
        response = next(
            (item for item in response if item.get("bucketId") == bucket_id), None
        )
    if not isinstance(response, dict):
        raise B2NotificationConfigurationError("Unexpected B2 notification response")
    return response


def _request_json(
    method: str,
    url: str,
    body: Any | None,
    headers: dict[str, str],
) -> Any:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(
        url,
        data=payload,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            **headers,
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        try:
            error = json.loads(exc.read())
            code = str(error.get("code") or exc.code)
            message = str(error.get("message") or "B2 request failed")
        except (ValueError, AttributeError):
            code, message = str(exc.code), "B2 request failed"
        raise B2NotificationConfigurationError(f"B2 API {code}: {message}") from exc
