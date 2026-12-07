import argparse
import hashlib
import io
import json
import re
import stat
import zipfile

from pathlib import Path, PurePosixPath

import package_backend
import package_frontend


MAX_ARCHIVE_SIZE = 100 * 1024**2
MAX_MANIFEST_SIZE = 2 * 1024**2
MAX_FILE_SIZE = 10 * 1024**2
MAX_FILE_COUNT = 5000

SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
GIT_PATTERN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
PATH_PATTERN = re.compile(r"[A-Za-z0-9_./-]+")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_limited(path: Path, limit: int) -> bytes:
    require(
        path.is_file() and not path.is_symlink(),
        f"Invalid file: {path.name}",
    )

    with path.open("rb") as stream:
        data = stream.read(limit + 1)

    require(
        len(data) <= limit,
        f"File size limit exceeded: {path.name}",
    )

    return data


def validate_path(
    name: str,
    component: str,
    asset_policy: str = package_frontend.LEGACY_ASSET_POLICY,
) -> None:
    require(isinstance(name, str), "Invalid path type")

    path = PurePosixPath(name)

    require(
        PATH_PATTERN.fullmatch(name)
        and not path.is_absolute()
        and path.as_posix() == name
        and ".." not in path.parts,
        f"Unsafe path: {name}",
    )

    if component == "backend":
        package_backend.validate_path(name)

        require(
            package_backend.permitted(name),
            f"Forbidden backend path: {name}",
        )

    else:
        require(
            not any(part.startswith(".") for part in path.parts)
            and package_frontend.permitted(name, asset_policy),
            f"Forbidden frontend path: {name}",
        )


def verify_release(
    component: str,
    archive_path: Path,
    manifest_path: Path,
    expected_manifest_sha256: str,
    expected_commit: str,
):
    require(
        component in {"frontend", "backend"},
        "Invalid component",
    )

    require(
        SHA256_PATTERN.fullmatch(expected_manifest_sha256),
        "Invalid expected manifest SHA256",
    )

    require(
        GIT_PATTERN.fullmatch(expected_commit),
        "Invalid expected commit",
    )

    manifest_bytes = read_limited(
        manifest_path,
        MAX_MANIFEST_SIZE,
    )

    require(
        sha256(manifest_bytes) == expected_manifest_sha256,
        "Manifest SHA256 mismatch",
    )

    manifest = json.loads(manifest_bytes)

    require(
        manifest["project"] == "CASE-001"
        and manifest["environment"] == "staging"
        and manifest["base_commit"] == expected_commit
        and GIT_PATTERN.fullmatch(manifest["source_tree"]),
        "Release identity mismatch",
    )

    expected_archive = f"case001-staging-{component}.zip"

    require(
        manifest["archive"] == expected_archive
        and archive_path.name == expected_archive,
        "Archive identity mismatch",
    )

    if component == "frontend":
        require(
            manifest["api_base_url"] == "/api"
            and manifest["asset_policy"] in {
                package_frontend.LEGACY_ASSET_POLICY,
                package_frontend.PREVIOUS_ASSET_POLICY,
                package_frontend.ASSET_POLICY,
            },
            "Frontend policy mismatch",
        )

        required = {
            "index.html",
            "assets/logo/logo.svg",
            "assets/album/C01.webp",
            "assets/characters/C01_calm.webp",
            "assets/dither-KUMMWT3Y.png",
        }

        if manifest["asset_policy"] in {
            package_frontend.PREVIOUS_ASSET_POLICY,
            package_frontend.ASSET_POLICY,
        }:
            required.update(package_frontend.ADDITIONAL_IMAGE_FILES)

        max_total = 100 * 1024**2

    else:
        require(
            manifest["component"] == "backend"
            and manifest["package_policy"] == "backend-runtime-v1",
            "Backend policy mismatch",
        )

        required = package_backend.REQUIRED_FILES
        max_total = 50 * 1024**2

    archive_bytes = read_limited(
        archive_path,
        MAX_ARCHIVE_SIZE,
    )

    require(
        len(archive_bytes) == manifest["archive_size"]
        and sha256(archive_bytes) == manifest["archive_sha256"],
        "Archive integrity mismatch",
    )

    records = manifest["files"]

    require(
        isinstance(records, list)
        and 0 < len(records) <= MAX_FILE_COUNT
        and len(records) == manifest["file_count"],
        "Manifest file count mismatch",
    )

    indexed = {}
    normalized = set()
    total_size = 0

    for record in records:
        name = record["path"]

        validate_path(name, component, manifest.get("asset_policy", ""))

        require(
            name.casefold() not in normalized,
            f"Duplicate path: {name}",
        )

        require(
            type(record["size"]) is int
            and 0 <= record["size"] <= MAX_FILE_SIZE,
            f"Invalid file size: {name}",
        )

        require(
            SHA256_PATTERN.fullmatch(record["sha256"]),
            f"Invalid file hash: {name}",
        )

        normalized.add(name.casefold())
        indexed[name] = record

        total_size += record["size"]

        require(
            total_size <= max_total,
            "Uncompressed size limit exceeded",
        )

    require(
        required.issubset(indexed),
        "Required runtime files missing",
    )

    if component == "frontend":
        for suffix in (".js", ".css"):
            require(
                any(name.endswith(suffix) for name in indexed),
                f"Required bundle missing: {suffix}",
            )

    else:
        require(
            manifest["uncompressed_size"] == total_size,
            "Backend uncompressed size mismatch",
        )

    for name in indexed:
        parents = PurePosixPath(name).parents

        require(
            not any(
                parent.as_posix().casefold() in normalized
                for parent in parents
            ),
            f"File-directory conflict: {name}",
        )

    verified = {}

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as bundle:
        infos = bundle.infolist()
        names = [info.filename for info in infos]

        require(
            len(names) == len(indexed)
            and set(names) == set(indexed),
            "ZIP inventory mismatch",
        )

        for info in infos:
            name = info.filename

            validate_path(name, component, manifest.get("asset_policy", ""))

            require(
                not info.is_dir()
                and stat.S_IFMT(info.external_attr >> 16)
                in {0, stat.S_IFREG}
                and not info.flag_bits & 1,
                f"Unsafe ZIP entry: {name}",
            )

            record = indexed[name]

            require(
                info.file_size == record["size"],
                f"ZIP size mismatch: {name}",
            )

            data = bundle.read(info)

            require(
                len(data) == record["size"]
                and sha256(data) == record["sha256"],
                f"File SHA256 mismatch: {name}",
            )

            if component == "backend":
                algorithm = (
                    "sha1" if len(expected_commit) == 40
                    else "sha256"
                )

                blob = (
                    f"blob {len(data)}\0".encode("ascii") + data
                )

                require(
                    hashlib.new(algorithm, blob).hexdigest()
                    == record["git_blob"],
                    f"Git Blob mismatch: {name}",
                )

            verified[name] = data

    print("COMPONENT:", component)
    print("SOURCE COMMIT:", manifest["base_commit"])
    print("SOURCE TREE:", manifest["source_tree"])
    print("MANIFEST SHA256: PASS")
    print("ARCHIVE SHA256: PASS")
    print("PATH POLICY: PASS")
    print("ZIP INVENTORY: PASS")
    print(f"FILE INTEGRITY: {len(verified)}/{len(indexed)} PASS")

    return manifest, verified


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--component",
        choices=("frontend", "backend"),
        required=True,
    )

    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--commit", required=True)

    args = parser.parse_args()

    try:
        verify_release(
            args.component,
            args.archive,
            args.manifest,
            args.manifest_sha256,
            args.commit,
        )

    except Exception as exc:
        parser.exit(1, f"FAIL: {exc}\n")

    print("SUCCESS: Release verification completed")


if __name__ == "__main__":
    main()
