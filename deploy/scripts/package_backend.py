import argparse
import hashlib
import json
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

from pathlib import Path, PurePosixPath


ROOT_FILES = {
    "backend/ending_assets/card_unproven.webp",
    "backend/ending_assets/card_escaped.webp",
    "backend/ending_assets/card_estimated.webp",
    "backend/ending_assets/card_full.webp",
    "backend/ending_assets/card_deep.webp",
    "backend/ending_assets/unproven.webp",
    "backend/.python-version",
    "backend/README.md",
    "backend/pyproject.toml",
    "backend/uv.lock",
    "backend/src/.gitkeep",
    "backend/django_service/manage.py",
    "backend/django_service/pyproject.toml",
    "backend/django_service/uv.lock",
}

RUNTIME_PREFIXES = (
    "backend/src/crimescene/",
    "backend/django_service/apps/",
    "backend/django_service/config/",
)

REQUIRED_FILES = {
    "backend/pyproject.toml",
    "backend/uv.lock",
    "backend/src/crimescene/api/expanded_main.py",
    "backend/django_service/manage.py",
    "backend/django_service/config/settings.py",
    "backend/django_service/config/asgi.py",
    "backend/django_service/pyproject.toml",
    "backend/django_service/uv.lock",
}

MAX_FILE_SIZE = 10 * 1024**2
MAX_TOTAL_SIZE = 50 * 1024**2

PATH_PATTERN = re.compile(r"[A-Za-z0-9_./-]+")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args]
    )


def is_test(name: str) -> bool:
    path = PurePosixPath(name)

    return (
        path.name.startswith("test_")
        or path.name == "tests.py"
        or "tests" in path.parts
    )


def permitted(name: str) -> bool:
    if is_test(name):
        return False

    if name in ROOT_FILES:
        return True

    if not name.startswith(RUNTIME_PREFIXES):
        return False

    path = PurePosixPath(name)

    return (
        path.suffix == ".py"
        or path.name == "README.md"
    )


def validate_path(name: str) -> None:
    path = PurePosixPath(name)

    if (
        not PATH_PATTERN.fullmatch(name)
        or path.is_absolute()
        or path.as_posix() != name
        or any(part in {".", ".."} for part in path.parts)
    ):
        raise RuntimeError(f"Unsafe path: {name}")

    if name not in ROOT_FILES:
        if any(part.startswith(".") for part in path.parts):
            raise RuntimeError(f"Hidden path: {name}")


def inventory(repo: Path, commit: str) -> dict:
    raw = git(
        repo,
        "ls-tree", "-r", "-z",
        commit, "--", "backend",
    )

    selected = {}
    seen = set()

    for item in raw.split(b"\0"):
        if not item:
            continue

        metadata, filename = item.split(b"\t", 1)

        mode, kind, oid = metadata.decode("ascii").split()
        name = filename.decode("utf-8")

        if not permitted(name):
            continue

        validate_path(name)

        if kind != "blob" or mode not in {
            "100644", "100755"
        }:
            raise RuntimeError(f"Unsafe Git entry: {name}")

        normalized = name.casefold()

        if normalized in seen:
            raise RuntimeError(f"Duplicate path: {name}")

        seen.add(normalized)

        selected[name] = {
            "mode": mode,
            "oid": oid,
        }

    missing = REQUIRED_FILES - selected.keys()

    if missing:
        raise RuntimeError(f"Required files missing: {missing}")

    return selected


def package(repo: Path, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise RuntimeError("Output directory already exists")

    if git(repo, "diff", "HEAD", "--name-only", "--", "backend").strip():
        raise RuntimeError("Backend tracked changes detected")

    if git(
        repo, "ls-files", "--others",
        "--exclude-standard", "--", "backend",
    ).strip():
        raise RuntimeError("Untracked backend source detected")

    commit = git(repo, "rev-parse", "HEAD").decode().strip()
    tree = git(repo, "rev-parse", "HEAD^{tree}").decode().strip()

    object_format = git(
        repo, "rev-parse", "--show-object-format"
    ).decode().strip()

    if object_format not in {"sha1", "sha256"}:
        raise RuntimeError("Unsupported Git object format")

    selected = inventory(repo, commit)


    output.parent.mkdir(parents=True, exist_ok=True)

    stage = Path(tempfile.mkdtemp(
        prefix=".backend-package-",
        dir=output.parent,
    ))

    try:
        archive = stage / "case001-staging-backend.zip"

        records = []
        total_size = 0

        with (
            zipfile.ZipFile(
                archive,
                "x",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as bundle,
        ):
            for name, metadata in sorted(selected.items()):
                blob_size = int(
                    git(repo, "cat-file", "-s", metadata["oid"])
                )

                if blob_size > MAX_FILE_SIZE:
                    raise RuntimeError(f"File too large: {name}")

                data = git(
                    repo, "cat-file", "blob", metadata["oid"]
                )

                if len(data) != blob_size:
                    raise RuntimeError(f"Blob size mismatch: {name}")

                # Verify exact committed Git blob.
                blob = (
                    f"blob {len(data)}\0".encode("ascii") + data
                )

                actual_oid = hashlib.new(
                    object_format, blob
                ).hexdigest()

                if actual_oid != metadata["oid"]:
                    raise RuntimeError(f"Git blob mismatch: {name}")

                total_size += len(data)

                if total_size > MAX_TOTAL_SIZE:
                    raise RuntimeError("Package size limit exceeded")

                entry = zipfile.ZipInfo(
                    filename=name,
                    date_time=(1980, 1, 1, 0, 0, 0),
                )

                entry.create_system = 3
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.external_attr = (
                    stat.S_IFREG | 0o640
                ) << 16

                bundle.writestr(
                    entry,
                    data,
                    compresslevel=6,
                )

                records.append({
                    "path": name,
                    "size": len(data),
                    "sha256": sha256(data),
                    "git_blob": actual_oid,
                })

        with zipfile.ZipFile(archive) as bundle:
            names = bundle.namelist()

            if len(names) != len(set(names)):
                raise RuntimeError("Duplicate archive entries")

            if set(names) != set(selected):
                raise RuntimeError("Archive inventory mismatch")

            if bundle.testzip() is not None:
                raise RuntimeError("ZIP integrity failure")

            for record in records:
                data = bundle.read(record["path"])

                if (
                    len(data) != record["size"]
                    or sha256(data) != record["sha256"]
                ):
                    raise RuntimeError("File integrity failure")

        manifest = {
            "project": "CASE-001",
            "environment": "staging",
            "component": "backend",
            "base_commit": commit,
            "source_tree": tree,
            "package_policy": "backend-runtime-v1",
            "archive": archive.name,
            "archive_size": archive.stat().st_size,
            "archive_sha256": sha256(archive.read_bytes()),
            "file_count": len(records),
            "uncompressed_size": total_size,
            "files": records,
        }

        manifest_path = (
            stage / "case001-staging-backend.manifest.json"
        )

        manifest_path.write_text(
            json.dumps(
                manifest,
                indent=2,
                ensure_ascii=False,
            ) + "\n",
            encoding="utf-8",
        )

        stage.rename(output)

        print("SOURCE COMMIT:", commit)
        print("SOURCE TREE:", tree)
        print("INCLUDED FILES:", len(records))
        print("ARCHIVE SIZE:", manifest["archive_size"])
        print("ARCHIVE SHA256:", manifest["archive_sha256"])
        print("GIT BLOB VERIFICATION: PASS")
        print("FILE INTEGRITY: PASS")
        print("TEST FILES INCLUDED: 0")
        print("PRIVATE CONTENT INCLUDED: NO")
        print("OUTPUT:", output)
        print("SUCCESS: Backend package created")

    finally:
        if stage.exists():
            shutil.rmtree(stage)


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)

    args = parser.parse_args()

    package(
        args.repo.resolve(),
        args.output.absolute(),
    )


if __name__ == "__main__":
    main()
