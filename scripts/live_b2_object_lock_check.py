"""Verify B2 Object Lock, optionally writing a one-day governance proof.

``--write-proof`` creates an object that cannot be deleted until its retention
expires. The default mode is read-only and only checks bucket configuration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone

from oryn_delivery.storage.published import B2PublishedStorage


def required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Missing required environment variable: {name}")
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write-proof",
        action="store_true",
        help="write a governance-locked proof object retained for one day",
    )
    args = parser.parse_args()

    bucket = required("B2_PUBLISHED_BUCKET")
    store = B2PublishedStorage(
        bucket=bucket,
        key_id=required("B2_KEY_ID"),
        app_key=required("B2_APP_KEY"),
        region=required("B2_REGION"),
        endpoint_url=os.environ.get("B2_ENDPOINT_URL") or None,
    )
    store.verify_bucket_object_lock()
    proof: dict[str, object] = {
        "ok": True,
        "bucket": bucket,
        "object_lock_enabled": True,
        "write_proof": False,
    }
    if args.write_proof:
        created_at = datetime.now(timezone.utc).replace(microsecond=0)
        content = json.dumps(
            {"kind": "oryn-b2-object-lock-proof", "created_at": created_at.isoformat()},
            separators=(",", ":"),
        ).encode()
        key = f"live-proof/object-lock-{int(time.time())}.json"
        retained = store.put_immutable(
            key,
            content,
            "application/json",
            "governance",
            created_at + timedelta(days=1),
        )
        proof.update(
            {
                "write_proof": True,
                "uri": f"b2://{bucket}/{key}",
                "sha256": retained.sha256,
                "content_sha256_verified": retained.sha256
                == hashlib.sha256(content).hexdigest(),
                "retention_mode": retained.retention_mode,
                "retain_until": retained.retain_until.isoformat(),
            }
        )
    print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()
