
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from package_frontend import (
    ADDITIONAL_IMAGE_FILES,
    ASSET_POLICY,
    LEGACY_ASSET_POLICY,
    permitted,
)
from publish_cloudfront import public_asset, select_files


class CloudFrontAssetPolicyTests(unittest.TestCase):

    def test_all_approved_v2_images_are_publishable(self):
        self.assertTrue(ADDITIONAL_IMAGE_FILES)

        for name in ADDITIONAL_IMAGE_FILES:
            with self.subTest(name=name):
                self.assertTrue(permitted(name, ASSET_POLICY))
                self.assertTrue(public_asset(name))

    def test_legacy_policy_excludes_additional_images(self):
        for name in ADDITIONAL_IMAGE_FILES:
            with self.subTest(name=name):
                self.assertFalse(
                    permitted(name, LEGACY_ASSET_POLICY)
                )

    def test_existing_public_assets_remain_available(self):
        for name in (
            "index.html",
            "assets/index-ABC123.js",
            "assets/index-ABC123.css",
            "assets/logo/logo.svg",
            "assets/album/C01.webp",
            "assets/characters/C01_calm.webp",
            "assets/backgrounds/example.webp",
        ):
            with self.subTest(name=name):
                self.assertTrue(public_asset(name))

    def test_unapproved_evidence_images_remain_private(self):
        for name in (
            "assets/evidence/E11.webp",
            "assets/evidence/E19.webp",
            "assets/evidence/E26.webp",
            "assets/evidence/E30.webp",
            "assets/evidence/unapproved.webp",
            "assets/ending/secret.webp",
            "assets/endings/secret.webp",
            "assets/private/secret.webp",
            "assets/zoom/unapproved.webp",
        ):
            with self.subTest(name=name):
                self.assertFalse(public_asset(name))

    def test_sensitive_file_types_are_denied(self):
        for name in (
            ".env",
            "service-token.txt",
            "catalog.draft.json",
            "manifest.json",
            "assets/evidence/private.json",
            "assets/index-ABC123.js.map",
        ):
            with self.subTest(name=name):
                self.assertFalse(public_asset(name))

    def test_unsafe_paths_are_denied(self):
        for name in (
            "../index.html",
            "/index.html",
            "assets/album/../private.webp",
            "assets/album/./private.webp",
            "assets//album/example.webp",
            r"assets\album\example.webp",
        ):
            with self.subTest(name=name):
                self.assertFalse(public_asset(name))

    def test_publisher_retains_all_approved_images(self):
        files = {
            "index.html": b"html",
            "assets/index-ABC123.js": b"javascript",
            "assets/index-ABC123.css": b"stylesheet",
            **{
                name: b"image"
                for name in ADDITIONAL_IMAGE_FILES
            },
        }

        self.assertEqual(select_files(files), files)

    def test_publisher_filters_unapproved_files(self):
        files = {
            "index.html": b"html",
            "assets/index-ABC123.js": b"javascript",
            "assets/evidence/E26.webp": b"private",
            "assets/evidence/E30.webp": b"private",
            "assets/endings/secret.webp": b"private",
            ".env": b"private",
        }

        selected = select_files(files)

        self.assertEqual(
            set(selected),
            {"index.html", "assets/index-ABC123.js"},
        )

    def test_missing_index_is_rejected(self):
        with self.assertRaises(RuntimeError):
            select_files({
                "assets/index-ABC123.js": b"javascript",
            })

    def test_missing_javascript_is_rejected(self):
        with self.assertRaises(RuntimeError):
            select_files({
                "index.html": b"html",
            })


if __name__ == "__main__":
    unittest.main()
