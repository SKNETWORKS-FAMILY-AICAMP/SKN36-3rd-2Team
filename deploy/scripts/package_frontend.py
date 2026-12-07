import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

from pathlib import Path

LEGACY_ASSET_POLICY = "restricted-staging-v1"
PREVIOUS_ASSET_POLICY = "restricted-staging-v2"
ASSET_POLICY = "restricted-staging-v3"

SUPPORTED_ASSET_POLICIES = frozenset({
    LEGACY_ASSET_POLICY,
    PREVIOUS_ASSET_POLICY,
    ASSET_POLICY,
})

ADDITIONAL_IMAGE_FILES = frozenset({
    "assets/evidence/d01.webp",
    "assets/evidence/d03.webp",
    "assets/evidence/d04.webp",
    "assets/evidence/d05.webp",
    "assets/evidence/d06.webp",
    "assets/evidence/d08.webp",
    "assets/evidence/p1.webp",
    "assets/evidence/p2.webp",
    "assets/evidence/p3.webp",
    "assets/evidence/t_d01.webp",
    "assets/evidence/t_d03.webp",
    "assets/evidence/t_d04.webp",
    "assets/evidence/t_d05.webp",
    "assets/evidence/t_d06.webp",
    "assets/evidence/t_d08.webp",
    "assets/evidence/t_p1.webp",
    "assets/evidence/t_p2.webp",
    "assets/evidence/t_p3.webp",
    "assets/group/group2016.webp",
    "assets/scene/victim_stairs.webp",
    "assets/zoom/admin_box.webp",
    "assets/zoom/album_cabinet.webp",
    "assets/zoom/corridor_glass.webp",
    "assets/zoom/council_box.webp",
    "assets/zoom/counsel_cabinet.webp",
    "assets/zoom/desk_ledger.webp",
    "assets/zoom/exit_sign.webp",
    "assets/zoom/lobby_poster.webp",
    "assets/zoom/office_drawer.webp",
    "assets/zoom/office_pc.webp",
    "assets/zoom/records_shelf.webp",
    "assets/zoom/security_monitor.webp",
    "assets/zoom/stairs_rail.webp",
    "assets/zoom/stairs_sign.webp",
})

IMAGE_DIRS = {
    "logo",
    "album",
    "characters",
    "backgrounds",
}

IMAGE_EXTENSIONS = {
    ".webp", ".png", ".svg",
}

BUNDLE_PATTERN = re.compile(
    r"assets/[A-Za-z0-9_-]+\.(js|css|woff|woff2)"
)

APPROVED_AUDIO_NAMES = frozenset({
    "archive-ambience",
    "evidence-found",
    "chapter-turn",
})

AUDIO_PATTERN = re.compile(
    r"assets/(?P<stem>"
    r"archive-ambience|evidence-found|chapter-turn"
    r")-[A-Za-z0-9_-]+\.wav"
)

PATH_PATTERN = re.compile(r"[A-Za-z0-9_./-]+")

MAX_FILE_SIZE = 10 * 1024**2
MAX_TOTAL_SIZE = 100 * 1024**2


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        text=True,
        encoding="utf-8",
    ).strip()


def permitted(
    name: str,
    policy: str = ASSET_POLICY,
) -> bool:
    if policy not in SUPPORTED_ASSET_POLICIES:
        return False

    if chr(92) in name or any(
        part in ("", ".", "..")
        for part in name.split("/")
    ):
        return False

    if (
        policy in {PREVIOUS_ASSET_POLICY, ASSET_POLICY}
        and name in ADDITIONAL_IMAGE_FILES
    ):
        return True

    if policy == ASSET_POLICY and AUDIO_PATTERN.fullmatch(name):
        return True

    if name == "index.html":
        return True

    if BUNDLE_PATTERN.fullmatch(name):
        return True

    if name == "assets/dither-KUMMWT3Y.png":
        return True

    parts = Path(name).parts

    return (
        len(parts) >= 3
        and parts[0] == "assets"
        and parts[1] in IMAGE_DIRS
        and Path(name).suffix.lower() in IMAGE_EXTENSIONS
    )


def require_audio_files(names) -> None:
    counts = {
        stem: 0
        for stem in APPROVED_AUDIO_NAMES
    }

    for name in names:
        match = AUDIO_PATTERN.fullmatch(name)

        if match:
            counts[match.group("stem")] += 1

    missing = sorted(
        stem for stem, count in counts.items()
        if count == 0
    )

    duplicated = sorted(
        stem for stem, count in counts.items()
        if count > 1
    )

    if missing or duplicated:
        raise RuntimeError(
            "Invalid required audio inventory: "
            f"missing={missing}, duplicated={duplicated}"
        )


def package(repo: Path, output: Path) -> None:
    dist = repo / "frontend/dist"

    if not dist.is_dir():
        raise RuntimeError("Production build directory missing")

    if dist.is_symlink() or os.path.isjunction(dist):
        raise RuntimeError("Invalid build directory")

    if output.exists() or output.is_symlink():
        raise RuntimeError("Output directory already exists")

    if git(repo, "diff", "HEAD", "--name-only", "--", "frontend"):
        raise RuntimeError("Frontend tracked changes detected")

    if git(repo, "ls-files", "--others", "--exclude-standard",
           "--", "frontend"):
        raise RuntimeError("Untracked frontend source detected")

    if os.environ.get("VITE_API_BASE_URL") != "/api":
        raise RuntimeError("Unexpected API base URL")

    commit = git(repo, "rev-parse", "HEAD")
    tree = git(repo, "rev-parse", "HEAD^{tree}")

    included = []
    excluded = []
    seen = set()
    total_size = 0

    for path in sorted(dist.rglob("*")):
        if path.is_symlink() or os.path.isjunction(path):
            raise RuntimeError(f"Unsafe filesystem entry: {path}")

        if path.is_dir():
            continue

        if not path.is_file():
            raise RuntimeError(f"Invalid file: {path}")

        name = path.relative_to(dist).as_posix()

        if (
            not PATH_PATTERN.fullmatch(name)
            or any(part.startswith(".")
                   for part in name.split("/"))
        ):
            raise RuntimeError(f"Unsafe file path: {name}")

        normalized = name.casefold()

        if normalized in seen:
            raise RuntimeError(f"Duplicate file: {name}")

        seen.add(normalized)

        if not permitted(name):
            excluded.append(name)
            continue

        size = path.stat().st_size

        if size <= 0 or size > MAX_FILE_SIZE:
            raise RuntimeError(f"Invalid file size: {name}")

        total_size += size

        if total_size > MAX_TOTAL_SIZE:
            raise RuntimeError("Package size limit exceeded")

        included.append((name, path))

    names = {name for name, _ in included}

    require_audio_files(names)

    required = {
        "index.html",
        "assets/logo/logo.svg",
        "assets/album/C01.webp",
        "assets/characters/C01_calm.webp",
        "assets/dither-KUMMWT3Y.png",
    }

    required.update(ADDITIONAL_IMAGE_FILES)

    if not required.issubset(names):
        raise RuntimeError(
            f"Required resources missing: {required - names}"
        )

    for extension in (".js", ".css"):
        if not any(name.endswith(extension) for name in names):
            raise RuntimeError(f"Missing bundle: {extension}")

    output.parent.mkdir(parents=True, exist_ok=True)

    stage = Path(tempfile.mkdtemp(
        prefix=".frontend-package-",
        dir=output.parent,
    ))

    try:
        archive = stage / "case001-staging-frontend.zip"
        records = []

        with zipfile.ZipFile(
            archive,
            "x",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
        ) as bundle:
            for name, path in included:
                data = path.read_bytes()

                bundle.writestr(name, data)

                records.append({
                    "path": name,
                    "size": len(data),
                    "sha256": sha256(data),
                })

        with zipfile.ZipFile(archive) as bundle:
            if bundle.testzip() is not None:
                raise RuntimeError("Corrupted ZIP")

            if set(bundle.namelist()) != names:
                raise RuntimeError("Unexpected ZIP inventory")

            for record in records:
                data = bundle.read(record["path"])

                if sha256(data) != record["sha256"]:
                    raise RuntimeError("File integrity failure")

        manifest = {
            "project": "CASE-001",
            "environment": "staging",
            "base_commit": commit,
            "source_tree": tree,
            "api_base_url": "/api",
            "asset_policy": ASSET_POLICY,
            "archive": archive.name,
            "archive_size": archive.stat().st_size,
            "archive_sha256": sha256(archive.read_bytes()),
            "file_count": len(records),
            "excluded_count": len(excluded),
            "excluded_files": excluded,
            "files": records,
        }

        manifest_path = (
            stage / "case001-staging-frontend.manifest.json"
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
        print("EXCLUDED FILES:", len(excluded))
        print("ARCHIVE SIZE:", manifest["archive_size"])
        print("ARCHIVE SHA256:", manifest["archive_sha256"])
        print("FILE INTEGRITY: PASS")
        print("OUTPUT:", output)
        print("SUCCESS: Frontend package created")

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
        args.output.resolve(),
    )


if __name__ == "__main__":
    main()
