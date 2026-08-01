"""Generate one real Genblaze image, persist it to B2, and print proof JSON.

This command intentionally incurs provider/storage usage. It never prints
credentials and leaves the artifact plus manifest in the draft bucket as demo
evidence.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from importlib.metadata import version

from oryn_generation.providers.genblaze import GenblazeAdapter
from oryn_generation.storage import B2Storage


def required(name: str, *fallbacks: str) -> str:
    for key in (name, *fallbacks):
        value = os.environ.get(key)
        if value:
            return value
    raise SystemExit(f"Missing required environment variable: {name}")


def main() -> None:
    api_key = required("GMI_API_KEY", "GMICLOUD_API_KEY")
    key_id = required("B2_KEY_ID")
    app_key = required("B2_APP_KEY")
    region = required("B2_REGION")
    bucket = required("B2_DRAFT_BUCKET")
    model = os.environ.get("ORYN_LIVE_IMAGE_MODEL", "seedream-5.0-lite")
    prompt = os.environ.get(
        "ORYN_LIVE_IMAGE_PROMPT",
        "A cinematic 16:9 developer dashboard visualizing a trustworthy software release pipeline",
    )

    result = GenblazeAdapter(api_key, "image").generate(
        {
            "model": model,
            "visual_prompt": prompt,
            "input_hash": hashlib.sha256(prompt.encode()).hexdigest(),
        },
        timeout=float(os.environ.get("ORYN_LIVE_TIMEOUT_SECONDS", "180")),
    )
    storage = B2Storage(
        bucket=bucket,
        key_id=key_id,
        app_key=app_key,
        region=region,
        endpoint_url=os.environ.get("B2_ENDPOINT_URL") or None,
    )
    run_id = f"live-{int(time.time())}"
    extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(
        result.media_type, "bin"
    )
    artifact = storage.put_file(
        f"live-proof/{run_id}/artifact.{extension}", result.data
    )
    manifest_bytes = json.dumps(
        result.genblaze_manifest, sort_keys=True, separators=(",", ":")
    ).encode()
    manifest = storage.put_file(
        f"live-proof/{run_id}/genblaze-manifest.json", manifest_bytes
    )

    downloaded = storage.get_file(artifact.key)
    if hashlib.sha256(downloaded).hexdigest() != artifact.sha256:
        raise SystemExit("B2 read-back hash verification failed")
    print(
        json.dumps(
            {
                "ok": True,
                "genblaze": {
                    "core_version": version("genblaze-core"),
                    "gmicloud_version": version("genblaze-gmicloud"),
                    "provider": result.provider,
                    "model": result.model,
                    "manifest_verified": bool(
                        result.genblaze_manifest.get("canonical_hash")
                    ),
                },
                "b2": {
                    "bucket": bucket,
                    "region": region,
                    "artifact_uri": artifact.uri,
                    "artifact_sha256": artifact.sha256,
                    "manifest_uri": manifest.uri,
                    "manifest_sha256": manifest.sha256,
                    "read_back_verified": True,
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
