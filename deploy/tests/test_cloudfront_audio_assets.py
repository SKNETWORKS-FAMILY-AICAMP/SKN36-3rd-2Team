import fnmatch
import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile

from pathlib import Path
from unittest.mock import patch

DEPLOY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEPLOY / "scripts"))

from package_frontend import (
    ADDITIONAL_IMAGE_FILES,
    ASSET_POLICY,
    LEGACY_ASSET_POLICY,
    PREVIOUS_ASSET_POLICY,
    package,
    permitted,
    require_audio_files,
)

from publish_cloudfront import (
    CONTENT_TYPES,
    public_asset,
    select_files,
)

from verify_release import verify_release


AUDIO_FILES = (
    "assets/archive-ambience-TQ7vTm0Z.wav",
    "assets/evidence-found-CaYcJ_nz.wav",
    "assets/chapter-turn-CTOC2mj6.wav",
)


class CloudFrontAudioAssetTests(unittest.TestCase):

    def test_approved_audio(self):
        for name in AUDIO_FILES:
            with self.subTest(name=name):
                self.assertTrue(permitted(name))
                self.assertTrue(public_asset(name))

    def test_changed_hash(self):
        for stem in (
            "archive-ambience",
            "evidence-found",
            "chapter-turn",
        ):
            self.assertTrue(
                public_asset(f"assets/{stem}-NEW12345.wav")
            )

    def test_legacy_policy_compatibility(self):
        for policy in (
            LEGACY_ASSET_POLICY,
            PREVIOUS_ASSET_POLICY,
        ):
            for name in AUDIO_FILES:
                self.assertFalse(permitted(name, policy))

        for name in ADDITIONAL_IMAGE_FILES:
            self.assertTrue(
                permitted(name, PREVIOUS_ASSET_POLICY)
            )
            self.assertTrue(permitted(name, ASSET_POLICY))
            self.assertFalse(
                permitted(name, LEGACY_ASSET_POLICY)
            )

    def test_unknown_policy(self):
        self.assertFalse(
            permitted(AUDIO_FILES[0], "unknown-policy")
        )

    def test_unapproved_audio(self):
        for name in (
            "assets/unknown-ABC.wav",
            "assets/archive-ambience.wav",
            "assets/private/secret.wav",
            "assets/evidence/E30.wav",
            "assets/endings/secret.wav",
            "assets/chapter-turn-ABC.mp3",
            "assets/chapter-turn-ABC.wav.exe",
            "../assets/archive-ambience-ABC.wav",
            "/assets/archive-ambience-ABC.wav",
            "assets//archive-ambience-ABC.wav",
            "assets/archive-ambience-dir/test.wav",
        ):
            with self.subTest(name=name):
                self.assertFalse(permitted(name))
                self.assertFalse(public_asset(name))

    def test_required_audio(self):
        require_audio_files(AUDIO_FILES)

    def test_missing_audio(self):
        for missing in AUDIO_FILES:
            with self.subTest(missing=missing):
                with self.assertRaises(RuntimeError):
                    require_audio_files(
                        name for name in AUDIO_FILES
                        if name != missing
                    )

    def test_duplicate_audio(self):
        with self.assertRaises(RuntimeError):
            require_audio_files([
                *AUDIO_FILES,
                "assets/archive-ambience-NEW.wav",
            ])

    def test_publisher_selection(self):
        files = {
            "index.html": b"html",
            "assets/index-ABC.js": b"js",
            **{name: b"audio" for name in AUDIO_FILES},
            "assets/private/secret.wav": b"private",
        }

        selected = select_files(files)
        require_audio_files(selected)

        for name in AUDIO_FILES:
            self.assertIn(name, selected)

        self.assertNotIn(
            "assets/private/secret.wav", selected
        )

    def test_content_type(self):
        self.assertEqual(
            CONTENT_TYPES[".wav"],
            "audio/wav",
        )

    def test_private_content_protection(self):
        for name in (
            ".env",
            "manifest.json",
            "assets/evidence/E30.webp",
            "assets/endings/secret.webp",
            "assets/index-ABC.js.map",
        ):
            self.assertFalse(public_asset(name))

    def test_iam_audio_permissions(self):
        template = json.loads(
            (DEPLOY / "aws/staging-cd.json").read_text(
                encoding="utf-8-sig"
            )
        )

        policies = template["Resources"]["DeployRole"][
            "Properties"
        ]["Policies"]

        policy = next(
            item for item in policies
            if item["PolicyName"] == "CloudFrontFrontendDeploy"
        )

        statement = next(
            item for item in policy["PolicyDocument"]["Statement"]
            if item.get("Action") == "s3:PutObject"
        )

        prefix = (
            "arn:aws:s3:::"
            "case001-public-frontend-${AWS::AccountId}/"
        )

        resources = {
            item["Fn::Sub"]
            for item in statement["Resource"]
        }

        def allowed(name):
            return any(
                fnmatch.fnmatchcase(prefix + name, pattern)
                for pattern in resources
            )

        for name in AUDIO_FILES:
            self.assertTrue(allowed(name))

        for name in (
            "assets/unknown-ABC.wav",
            "assets/private/secret.wav",
            "assets/evidence/E30.wav",
            "assets/endings/secret.wav",
        ):
            self.assertFalse(allowed(name))

        for pattern in ("assets/*.wav", "assets/*", "*"):
            self.assertNotIn(prefix + pattern, resources)

        self.assertEqual(
            statement["Condition"]["StringEquals"][
                "s3:x-amz-server-side-encryption"
            ],
            "AES256",
        )

    def test_package_manifest_and_release_verification(self):
        commit = "a" * 40
        tree = "b" * 40

        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            dist = repo / "frontend/dist"
            output = repo / "package"

            names = {
                "index.html",
                "assets/index-ABC.js",
                "assets/index-ABC.css",
                "assets/logo/logo.svg",
                "assets/album/C01.webp",
                "assets/characters/C01_calm.webp",
                "assets/dither-KUMMWT3Y.png",
                *ADDITIONAL_IMAGE_FILES,
                *AUDIO_FILES,
            }

            for name in names:
                path = dist / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"test-resource")

            private = dist / "assets/private/secret.wav"
            private.parent.mkdir(parents=True)
            private.write_bytes(b"private")

            def fake_git(repo, *args):
                if args == ("rev-parse", "HEAD"):
                    return commit
                if args == ("rev-parse", "HEAD^{tree}"):
                    return tree
                return ""

            with (
                patch("package_frontend.git", side_effect=fake_git),
                patch.dict(os.environ, {
                    "VITE_API_BASE_URL": "/api"
                }),
            ):
                package(repo, output)

            archive = output / "case001-staging-frontend.zip"
            manifest = output / (
                "case001-staging-frontend.manifest.json"
            )

            metadata = json.loads(
                manifest.read_text(encoding="utf-8")
            )

            self.assertEqual(
                metadata["asset_policy"], ASSET_POLICY
            )

            with zipfile.ZipFile(archive) as bundle:
                inventory = set(bundle.namelist())
                self.assertTrue(set(AUDIO_FILES) <= inventory)
                self.assertNotIn(
                    "assets/private/secret.wav", inventory
                )

            manifest_names = {
                item["path"] for item in metadata["files"]
            }

            self.assertTrue(
                set(AUDIO_FILES) <= manifest_names
            )

            verified_metadata, verified_files = verify_release(
                "frontend",
                archive,
                manifest,
                hashlib.sha256(manifest.read_bytes()).hexdigest(),
                commit,
            )

            self.assertEqual(
                verified_metadata["asset_policy"],
                ASSET_POLICY,
            )

            self.assertTrue(
                set(AUDIO_FILES) <= set(verified_files)
            )

            # Verify a legacy v2 package without WAV resources.
            legacy_root = repo / "legacy-v2"
            legacy_root.mkdir()

            legacy_archive = legacy_root / archive.name
            legacy_manifest = legacy_root / manifest.name

            legacy_files = {
                name: data
                for name, data in verified_files.items()
                if name not in AUDIO_FILES
            }

            with zipfile.ZipFile(
                legacy_archive,
                "w",
                compression=zipfile.ZIP_DEFLATED,
            ) as bundle:
                for name, data in legacy_files.items():
                    bundle.writestr(name, data)

            legacy_metadata = dict(metadata)

            legacy_metadata.update({
                "asset_policy": PREVIOUS_ASSET_POLICY,
                "archive_size": legacy_archive.stat().st_size,
                "archive_sha256": hashlib.sha256(
                    legacy_archive.read_bytes()
                ).hexdigest(),
                "file_count": len(legacy_files),
                "files": [
                    item for item in metadata["files"]
                    if item["path"] in legacy_files
                ],
            })

            legacy_metadata["excluded_files"] = sorted(
                set(metadata["excluded_files"]) | set(AUDIO_FILES)
            )

            legacy_metadata["excluded_count"] = len(
                legacy_metadata["excluded_files"]
            )

            legacy_manifest.write_text(
                json.dumps(legacy_metadata, indent=2) + "\n",
                encoding="utf-8",
            )

            legacy_verified, legacy_contents = verify_release(
                "frontend",
                legacy_archive,
                legacy_manifest,
                hashlib.sha256(
                    legacy_manifest.read_bytes()
                ).hexdigest(),
                commit,
            )

            self.assertEqual(
                legacy_verified["asset_policy"],
                PREVIOUS_ASSET_POLICY,
            )

            self.assertEqual(
                set(legacy_contents),
                set(legacy_files),
            )

            self.assertTrue(
                ADDITIONAL_IMAGE_FILES <= set(legacy_contents)
            )

            self.assertFalse(
                set(AUDIO_FILES) & set(legacy_contents)
            )



if __name__ == "__main__":
    unittest.main()
