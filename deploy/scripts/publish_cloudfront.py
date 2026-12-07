import argparse
import base64
import hashlib
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from package_frontend import (
    ADDITIONAL_IMAGE_FILES,
    ASSET_POLICY,
    permitted,
    require_audio_files,
)
from verify_release import verify_release

DISTRIBUTION = "E3AKN9U5VIIZ47"
REGION = "ap-southeast-2"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript",
    ".css": "text/css",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".wav": "audio/wav",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def aws(*args, timeout=180):
    output = subprocess.check_output(
        [
            "aws", *args,
            "--region", REGION,
            "--output", "json",
            "--no-cli-pager",
        ],
        text=True,
        timeout=timeout,
    )
    return json.loads(output) if output.strip() else {}


def public_asset(name):
    return (
        all(part not in ("", ".", "..") for part in name.split("/"))
        and "\\" not in name
        and permitted(name, ASSET_POLICY)
    )


def select_files(files):
    selected = {
        name: data for name, data in files.items()
        if public_asset(name)
    }
    require("index.html" in selected, "Missing index.html")
    require(
        any(name.endswith(".js") for name in selected),
        "Missing JavaScript bundle",
    )
    return selected


def preflight(bucket, account):
    target = [
        "--bucket", bucket,
        "--expected-bucket-owner", account,
    ]

    block = aws(
        "s3api", "get-public-access-block", *target
    )["PublicAccessBlockConfiguration"]

    require(all(block.get(key) is True for key in (
        "BlockPublicAcls",
        "IgnorePublicAcls",
        "BlockPublicPolicy",
        "RestrictPublicBuckets",
    )), "S3 Public Access Block is incomplete")

    policy = aws(
        "s3api", "get-bucket-policy-status", *target
    )["PolicyStatus"]

    require(policy["IsPublic"] is False, "Public S3 policy detected")

    inventory = aws("s3api", "list-objects-v2", *target)

    unsafe = [
        obj["Key"] for obj in inventory.get("Contents", [])
        if not public_asset(obj["Key"])
    ]

    require(not unsafe, "Unapproved existing S3 objects detected")

    distribution = aws(
        "cloudfront", "get-distribution",
        "--id", DISTRIBUTION,
    )["Distribution"]

    config = distribution["DistributionConfig"]

    require(distribution["Status"] == "Deployed",
            "CloudFront configuration update in progress")

    require(config["DefaultRootObject"] == "index.html",
            "Unexpected default root")

    require(
        config["DefaultCacheBehavior"]["TargetOriginId"] == "case001-s3",
        "Unexpected frontend origin",
    )

    origin = next(
        item for item in config["Origins"]["Items"]
        if item["Id"] == "case001-s3"
    )

    require(
        origin["DomainName"] == f"{bucket}.s3.{REGION}.amazonaws.com"
        and bool(origin.get("OriginAccessControlId")),
        "Unexpected S3 origin or missing OAC",
    )

    api = next(
        item for item in config["CacheBehaviors"]["Items"]
        if item["PathPattern"] == "/api/*"
    )

    require(
        api["TargetOriginId"] == "case001-api"
        and api["CachePolicyId"] ==
            "4135ea2d-6df8-44a3-9df3-4b5a84be39ad",
        "Unexpected API routing or caching policy",
    )

    print("CLOUDFRONT PREFLIGHT: PASS", flush=True)
    return config["Enabled"]


def upload(bucket, account, name, data):
    digest = base64.b64encode(
        hashlib.sha256(data).digest()
    ).decode("ascii")

    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "object"
        path.write_bytes(data)

        response = aws(
            "s3api", "put-object",
            "--bucket", bucket,
            "--expected-bucket-owner", account,
            "--key", name,
            "--body", str(path),
            "--server-side-encryption", "AES256",
            "--checksum-algorithm", "SHA256",
            "--checksum-sha256", digest,
            "--content-type", CONTENT_TYPES[Path(name).suffix.lower()],
            "--cache-control", (
                "public, max-age=3600"
                if (
                    name.startswith((
                        "assets/backgrounds/",
                        "assets/characters/",
                        "assets/album/",
                        "assets/logo/",
                        "assets/zoom/",
                    ))
                    and Path(name).suffix.lower()
                    in {".webp", ".png", ".svg"}
                )
                else "no-store"
            ),
        )

        require(
            response.get("ChecksumSHA256") == digest,
            f"S3 checksum mismatch: {name}",
        )


def publish(bucket, account, files):
    # Static assets first; publish the entry point last.
    assets = [
        (name, data) for name, data in files.items()
        if name != "index.html"
    ]

    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = [
            pool.submit(upload, bucket, account, name, data)
            for name, data in assets
        ]
        for task in tasks:
            task.result()

    upload(bucket, account, "index.html", files["index.html"])
    print(f"S3 UPLOAD: {len(files)}/{len(files)} PASS", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    account = os.environ["AWS_ACCOUNT_ID"]
    require(len(account) == 12 and account.isdigit(),
            "Invalid AWS account")

    bucket = f"case001-public-frontend-{account}"
    commit = os.environ["GITHUB_SHA"]

    root = (
        Path(os.environ["RUNNER_TEMP"])
        / "case001-cd" / "frontend"
    )

    archive = root / "case001-staging-frontend.zip"
    manifest = root / "case001-staging-frontend.manifest.json"

    metadata, files = verify_release(
        "frontend",
        archive,
        manifest,
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
        commit,
    )

    tree = subprocess.check_output(
        ["git", "rev-parse", "HEAD^{tree}"],
        text=True,
    ).strip()

    require(metadata["source_tree"] == tree, "Source tree mismatch")

    require(
        metadata.get("asset_policy") == ASSET_POLICY,
        "Unexpected frontend asset policy",
    )

    public = select_files(files)

    require(
        ADDITIONAL_IMAGE_FILES.issubset(public),
        "Required approved frontend images missing",
    )
    require_audio_files(public)

    print("PUBLIC FILES:", len(public))
    print("EXCLUDED FROM PUBLIC:", len(files) - len(public))

    enabled = preflight(bucket, account)

    if args.check_only:
        return

    publish(bucket, account, public)

    if enabled:
        response = aws(
            "cloudfront", "create-invalidation",
            "--distribution-id", DISTRIBUTION,
            "--paths", "/", "/index.html", "/assets/*",
        )

        aws(
            "cloudfront", "wait", "invalidation-completed",
            "--distribution-id", DISTRIBUTION,
            "--id", response["Invalidation"]["Id"],
            timeout=900,
        )

        print("CLOUDFRONT INVALIDATION: PASS")
    else:
        print("CLOUDFRONT DISABLED: INVALIDATION SKIPPED")

    print("CLOUDFRONT FRONTEND PUBLISHED:", commit)


if __name__ == "__main__":
    main()
