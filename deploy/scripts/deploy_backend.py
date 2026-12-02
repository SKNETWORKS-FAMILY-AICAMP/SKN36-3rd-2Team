import argparse
import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
import urllib.request
import uuid

from pathlib import Path

from verify_release import verify_release


ROOT = Path("/opt/case001/app")
RELEASES = ROOT / "releases"
CURRENT = ROOT / "backend"

LOCK = "/run/lock/case001-deploy.lock"

UV = "/usr/local/bin/uv"
PYTHON = "/opt/case001/bin/python3.13"

FASTAPI = "case001-fastapi.service"
DJANGO = "case001-django.service"

HEALTH_URL = "http://127.0.0.1:8000/health/ready"
DJANGO_HEALTH_URL = "http://127.0.0.1:18004/api/health/"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args, **kwargs):
    subprocess.run(
        args,
        check=True,
        **kwargs,
    )


def service_active(name):
    return subprocess.run(
        ["systemctl", "is-active", "--quiet", name],
        timeout=10,
    ).returncode == 0


def check_health(timeout=120):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({})
    )

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        try:
            if service_active(DJANGO) and service_active(FASTAPI):
                with opener.open(
                    HEALTH_URL,
                    timeout=5,
                ) as response:

                    if (
                        response.status == 200
                        and json.loads(response.read(1024))
                        == {"status": "ready"}
                    ):
                        with opener.open(DJANGO_HEALTH_URL, timeout=5) as django:
                            require(
                                django.status == 200
                                and json.loads(django.read(1024))
                                == {"status": "ok", "service": "django"},
                                "Django health check failed",
                            )
                        print("DJANGO SERVICE: ACTIVE")
                        print("FASTAPI SERVICE: ACTIVE")
                        print("BACKEND READINESS: PASS")
                        return

        except Exception:
            pass

        time.sleep(2)

    raise RuntimeError("Backend health check timed out")


def stop_services():
    run("systemctl", "stop", FASTAPI, timeout=180)
    run("systemctl", "stop", DJANGO, timeout=180)

    require(
        not service_active(FASTAPI)
        and not service_active(DJANGO),
        "Services did not stop",
    )


def start_services():
    run("systemctl", "start", DJANGO, timeout=180)
    run("systemctl", "start", FASTAPI, timeout=180)

    check_health()


def secure_directory(path, gid):
    if not os.path.lexists(path):
        path.mkdir(mode=0o750)
        os.chown(path, 0, gid)
        os.chmod(path, 0o750)

    info = path.lstat()

    require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and info.st_gid == gid
        and stat.S_IMODE(info.st_mode) == 0o750,
        f"Unsafe directory: {path}",
    )


def migration_inventory(backend):
    root = backend / "django_service/apps"

    return {
        path.relative_to(backend).as_posix():
        path.read_bytes().replace(b"\r\n", b"\n")
        for path in root.rglob("*.py")
        if "migrations" in path.parts
    }


def check_migrations(previous, target):
    before = migration_inventory(previous)
    after = migration_inventory(target)

    require(
        bool(before) and before == after,
        "Migration changes require manual review",
    )

    print(f"MIGRATION FILES UNCHANGED: {len(before)} PASS")


def atomic_link(target):
    require(
        target.is_dir() and not target.is_symlink(),
        "Invalid release target",
    )

    with tempfile.TemporaryDirectory(
        prefix=".backend-switch-",
        dir=ROOT,
    ) as temporary:

        link = Path(temporary) / "backend"
        link.symlink_to(target, target_is_directory=True)

        os.replace(link, CURRENT)

    require(
        CURRENT.resolve(strict=True) == target,
        "Backend pointer verification failed",
    )


def install_dependencies(target):
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": "/root",
        "UV_LINK_MODE": "copy",
        "UV_PYTHON_INSTALL_DIR": "/opt/case001/python",
        "PYTHONUNBUFFERED": "1",
    }

    projects = (
        target,
        target / "django_service",
    )

    for project in projects:
        print("INSTALLING:", project, flush=True)

        child_env = env.copy()

        child_env["UV_PROJECT_ENVIRONMENT"] = str(
            project / ".venv"
        )

        run(
            UV,
            "sync",
            "--locked",
            "--no-dev",
            "--python",
            PYTHON,
            cwd=project,
            env=child_env,
            umask=0o022,
            timeout=900,
        )

        interpreter = project / ".venv/bin/python"

        require(
            interpreter.is_file(),
            "Virtual environment missing",
        )

        module = (
            "crimescene"
            if project == target
            else "django"
        )

        run(
            "/usr/sbin/runuser",
            "-u", "case001",
            "--",
            str(interpreter),
            "-B", "-c",
            (
                "import importlib, sys; "
                "from pathlib import Path; "
                "assert Path(sys.prefix).resolve() "
                "== Path(sys.argv[1]).resolve(); "
                "module = importlib.import_module(sys.argv[2]); "
                "assert Path(module.__file__).resolve()"
                ".is_relative_to(Path(sys.argv[3]).resolve()); "
                "print('IMPORT: PASS', sys.argv[2])"
            ),
            str(project / ".venv"),
            module,
            str(project),
            cwd=project,
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": "/var/cache/case001",
            },
            timeout=60,
        )

    print("LOCKED DEPENDENCIES: PASS")


def install_release(release, files, gid, previous):
    require(
        not os.path.lexists(release),
        "Release already exists",
    )

    require(
        shutil.disk_usage(RELEASES).free > 3 * 1024**3,
        "Insufficient disk space",
    )

    secure_directory(release, gid)

    try:
        for name, data in files.items():
            path = release / name

            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            path.write_bytes(data)

            os.chown(path, 0, gid)
            os.chmod(path, 0o640)

            require(
                path.read_bytes() == data,
                f"Installed file mismatch: {name}",
            )

        for directory, _, _ in os.walk(release):
            os.chown(directory, 0, gid)
            os.chmod(directory, 0o750)

        target = release / "backend"

        check_migrations(previous, target)

        install_dependencies(target)

        print(f"SOURCE FILES INSTALLED: {len(files)} PASS")

        return target

    except (Exception, KeyboardInterrupt):
        shutil.rmtree(release)
        raise


def deploy(manifest, files):
    import fcntl
    import grp

    require(os.geteuid() == 0, "Root execution required")

    os.umask(0o077)

    gid = grp.getgrnam("case001").gr_gid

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

        secure_directory(ROOT, gid)
        secure_directory(RELEASES, gid)

        require(
            CURRENT.is_dir(),
            "Existing backend required",
        )

        first_deployment = not CURRENT.is_symlink()

        previous = CURRENT.resolve(strict=True)

        secure_directory(previous, gid)

        if not first_deployment:
            require(
                CURRENT.lstat().st_uid == 0
                and previous.parent.parent == RELEASES
                and previous.name == "backend",
                "Invalid previous release",
            )

        check_health()

        release_id = (
            manifest["source_tree"]
            + "-"
            + manifest["archive_sha256"][:12]
        )

        release = RELEASES / release_id

        target = install_release(
            release,
            files,
            gid,
            previous,
        )

        backup = ROOT / (
            ".backend-legacy-" + uuid.uuid4().hex[:12]
        )

        print("PREVIOUS BACKEND:", previous)
        print("NEW BACKEND:", target)

        try:
            stop_services()

            if first_deployment:
                require(
                    not os.path.lexists(backup),
                    "Legacy backup already exists",
                )

                CURRENT.rename(backup)

                print("LEGACY BACKUP:", backup)

            atomic_link(target)

            start_services()

        except (Exception, KeyboardInterrupt):
            print("DEPLOYMENT FAILED: Starting rollback")

            stop_services()

            if first_deployment:
                if backup.is_dir():
                    if CURRENT.is_symlink():
                        require(
                            CURRENT.resolve() == target,
                            "Unexpected backend link",
                        )

                        CURRENT.unlink()

                    require(
                        not os.path.lexists(CURRENT),
                        "Cannot restore original backend",
                    )

                    backup.rename(CURRENT)

            else:
                atomic_link(previous)

            start_services()

            print("ROLLBACK: PASS")
            raise

        print("ACTIVE BACKEND:", CURRENT.resolve())

        if first_deployment:
            print("LEGACY BACKUP PRESERVED:", backup)
        else:
            print("PREVIOUS RELEASE PRESERVED:", previous)

        print("MIGRATIONS EXECUTED: NO")
        print("DATABASE REPLACED: NO")
        print("SECRET FILES MODIFIED: NO")
        print("SYSTEMD CONFIG MODIFIED: NO")
        print("SUCCESS: Backend deployed")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--commit", required=True)

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    try:
        manifest, files = verify_release(
            "backend",
            args.archive,
            args.manifest,
            args.manifest_sha256,
            args.commit,
        )

        if not args.apply:
            print("MODE: VALIDATION ONLY")
            print("SERVER MODIFIED: NO")
            print("SUCCESS: Backend deployment preflight passed")
            return

        deploy(manifest, files)

    except Exception as exc:
        parser.exit(1, f"FAIL: {exc}\n")


if __name__ == "__main__":
    main()
