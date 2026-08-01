"""Verify or explicitly configure Oryn's B2 marker notification rule."""

from __future__ import annotations

import argparse
import json
import os

from oryn_delivery.storage.b2_notifications import (
    B2NativeNotificationClient,
    ensure_marker_notification_rule,
)


def required(name: str, *fallbacks: str) -> str:
    for key in (name, *fallbacks):
        value = os.environ.get(key)
        if value:
            return value
    raise SystemExit(f"Missing required environment variable: {name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="create or replace only the named Oryn rule; preserve unrelated rules",
    )
    args = parser.parse_args()
    client = B2NativeNotificationClient(
        key_id=required("B2_SETUP_KEY_ID", "B2_KEY_ID"),
        app_key=required("B2_SETUP_APP_KEY", "B2_APP_KEY"),
    )
    result = ensure_marker_notification_rule(
        client,
        bucket_id=required("B2_PUBLISHED_BUCKET_ID"),
        webhook_url=required("ORYN_B2_WEBHOOK_URL"),
        signing_secret=required("B2_EVENT_SIGNING_SECRET"),
        rule_name=os.environ.get(
            "ORYN_B2_NOTIFICATION_RULE_NAME", "oryn-marker-events"
        ),
        apply=args.apply,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
