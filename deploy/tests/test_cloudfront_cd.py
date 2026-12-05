import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "scripts")
)

from publish_cloudfront import public_asset, select_files, publish


class CloudFrontPolicyTests(unittest.TestCase):

    def test_allowed_files(self):
        for name in (
            "index.html",
            "assets/index-123.js",
            "assets/index-123.css",
            "assets/logo/logo.webp",
            "assets/backgrounds/school.webp",
        ):
            self.assertTrue(public_asset(name), name)

    def test_protected_files(self):
        for name in (
            "assets/evidence/d07.webp",
            "assets/ending/card_full.webp",
            "assets/group/group2016_unapproved.webp",
            "assets/scene/victim_stairs_unapproved.webp",
            "assets/zoom/admin_box_unapproved.webp",
            ".env",
            "assets/logo/../evidence/test.webp",
        ):
            self.assertFalse(public_asset(name), name)

    def test_filter(self):
        result = select_files({
            "index.html": b"html",
            "assets/index-123.js": b"js",
            "assets/evidence/d07.webp": b"private",
        })
        self.assertEqual(len(result), 2)

    def test_index_uploaded_last(self):
        with patch("publish_cloudfront.upload") as upload:
            publish("bucket", "account", {
                "index.html": b"html",
                "assets/index-123.js": b"js",
            })
            self.assertEqual(
                upload.call_args_list[-1].args[2],
                "index.html",
            )

    def test_failed_asset_prevents_index_upload(self):
        with patch(
            "publish_cloudfront.upload",
            side_effect=RuntimeError("Upload failed"),
        ) as upload:
            with self.assertRaises(RuntimeError):
                publish("bucket", "account", {
                    "index.html": b"html",
                    "assets/index-123.js": b"js",
                })

            self.assertNotIn(
                "index.html",
                [call.args[2] for call in upload.call_args_list],
            )


if __name__ == "__main__":
    unittest.main()
