import argparse
import hashlib
import json
import os
import shutil
import stat
import tempfile
import urllib.error
import urllib.request

from pathlib import Path

from verify_release import verify_release


ROOT = Path("/var/www/case001")
RELEASES = ROOT / "releases"
CURRENT = ROOT / "current"

LOCK = "/run/lock/case001-deploy.lock"
BASE_URL = "http://127.0.0.1"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def request(path, limit=1024):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        NoRedirect(),
    )

    try:
        with opener.open(
            BASE_URL + path,
            timeout=15,
        ) as response:
            return response.status, response.read(limit + 1)

    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.read(limit + 1)


def check_health():
    status, body = request("/health/ready")

    require(
        status == 200
        and json.loads(body) == {"status": "ready"},
        "Backend readiness failed",
    )


def check_index(expected):
    status, body = request("/", len(expected))

    require(
        status == 200 and body == expected,
        "Frontend index verification failed",
    )


def check_release(files):
    served = 0
    blocked = 0

    for name, data in sorted(files.items()):
        route = "/" if name == "index.html" else "/" + name

        if name.startswith(("assets/evidence/", "assets/ending/")):
            status, _ = request(route)
            require(
                status == 404,
                f"Protected asset exposed: {name}, HTTP {status}",
            )
            blocked += 1
            continue

        status, body = request(route, len(data))

        require(
            status == 200 and sha256(body) == sha256(data),
            f"HTTP integrity failure: {name}, HTTP {status}",
        )
        served += 1

    print(f"STATIC HTTP INTEGRITY: {served}/{served} PASS", flush=True)
    print(f"PROTECTED ASSET BLOCKING: {blocked}/{blocked} PASS", flush=True)

    restricted = (
        "/assets/ending/card_full.webp",
        "/assets/evidence/d07.webp",
        "/assets/nonexistent.js",
        "/api/content/",
        "/admin/",
        "/docs",
        "/openapi.json",
        "/.env",
        "/.git/config",
    )

    for route in restricted:
        status, _ = request(route)

        require(
            status == 404,
            f"Restricted route failed: {route}",
        )

    print(f"RESTRICTED ROUTES: {len(restricted)}/{len(restricted)} PASS")

    check_health()
    print("BACKEND READINESS: PASS")


def check_directory(path, gid):
    info = path.lstat()

    require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and info.st_gid == gid
        and stat.S_IMODE(info.st_mode) == 0o750,
        f"Unsafe release directory: {path}",
    )


def atomic_switch(target):
    require(
        target.parent == RELEASES
        and target.is_dir()
        and not target.is_symlink(),
        "Invalid release target",
    )

    with tempfile.TemporaryDirectory(
        prefix=".switch-",
        dir=ROOT,
    ) as temporary:

        link = Path(temporary) / "current"
        link.symlink_to(target, target_is_directory=True)

        # Replace the active link atomically.
        os.replace(link, CURRENT)

    require(
        CURRENT.resolve(strict=True) == target,
        "Release pointer verification failed",
    )


def install_release(target, files, gid):
    require(
        not os.path.lexists(target),
        "Release already exists",
    )

    require(
        shutil.disk_usage(RELEASES).free
        > sum(map(len, files.values())) + 100 * 1024**2,
        "Insufficient disk space",
    )

    stage = Path(tempfile.mkdtemp(
        prefix=".frontend-",
        dir=RELEASES,
    ))

    try:
        for name, data in files.items():
            path = stage / name

            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            path.write_bytes(data)

            os.chown(path, 0, gid)
            os.chmod(path, 0o640)

            require(
                sha256(path.read_bytes()) == sha256(data),
                f"Installed file mismatch: {name}",
            )

        for directory, _, _ in os.walk(stage):
            os.chown(directory, 0, gid)
            os.chmod(directory, 0o750)

        stage.rename(target)

        print(f"INSTALLED FILES: {len(files)} PASS")

    finally:
        if stage.exists():
            shutil.rmtree(stage)


def deploy(manifest, files):
    import fcntl
    import grp

    require(os.geteuid() == 0, "Root execution required")

    gid = grp.getgrnam("www-data").gr_gid

    os.umask(0o077)

    fd = os.open(
        LOCK,
        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
        0o600,
    )

    with os.fdopen(fd, "r+") as lock:
        info = os.fstat(lock.fileno())

        require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == 0
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600,
            "Unsafe deployment lock",
        )

        fcntl.flock(
            lock,
            fcntl.LOCK_EX | fcntl.LOCK_NB,
        )

        check_directory(ROOT, gid)
        check_directory(RELEASES, gid)

        require(
            CURRENT.is_symlink()
            and CURRENT.lstat().st_uid == 0,
            "Existing release link required",
        )

        previous = CURRENT.resolve(strict=True)

        require(
            previous.parent == RELEASES,
            "Invalid previous release",
        )

        check_directory(previous, gid)

        previous_index = (previous / "index.html").read_bytes()

        check_index(previous_index)
        check_health()

        release_id = (
            manifest["source_tree"]
            + "-"
            + manifest["archive_sha256"][:12]
        )

        target = RELEASES / release_id

        print("PREVIOUS RELEASE:", previous)
        print("NEW RELEASE:", target)

        install_release(target, files, gid)

        try:
            atomic_switch(target)

            check_release(files)

        except (Exception, KeyboardInterrupt):
            print("DEPLOYMENT FAILED: Restoring previous release")

            atomic_switch(previous)
            check_index(previous_index)
            check_health()

            print("ROLLBACK: PASS")
            raise

        print("ACTIVE RELEASE:", target)
        print("PREVIOUS RELEASE PRESERVED: YES")
        print("NGINX RESTART: NOT REQUIRED")
        print("DATABASE MODIFIED: NO")
        print("SUCCESS: Frontend deployed")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--commit", required=True)

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Activate the verified release on EC2",
    )

    args = parser.parse_args()

    try:
        manifest, files = verify_release(
            "frontend",
            args.archive,
            args.manifest,
            args.manifest_sha256,
            args.commit,
        )

        if not args.apply:
            print("MODE: VALIDATION ONLY")
            print("SERVER MODIFIED: NO")
            print("SUCCESS: Frontend deployment preflight passed")
            return

        deploy(manifest, files)

    except Exception as exc:
        parser.exit(1, f"FAIL: {exc}\n")


if __name__ == "__main__":
    main()
