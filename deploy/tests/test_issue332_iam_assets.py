"""Issue #332 - CloudFront IAM 이미지 권한 검증."""

import fnmatch
import json
import sys
import unittest
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEPLOY / "scripts"))

from package_frontend import ADDITIONAL_IMAGE_FILES


class CloudFrontIAMAssetTests(unittest.TestCase):

    def setUp(self):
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

        self.statement = next(
            item for item in policy["PolicyDocument"]["Statement"]
            if item.get("Action") == "s3:PutObject"
        )

        self.prefix = (
            "arn:aws:s3:::"
            "case001-public-frontend-${AWS::AccountId}/"
        )

        self.resources = {
            item["Fn::Sub"]
            for item in self.statement["Resource"]
        }

    def allowed(self, name):
        return any(
            fnmatch.fnmatchcase(self.prefix + name, pattern)
            for pattern in self.resources
        )

    def test_all_approved_images_have_exact_arns(self):
        self.assertEqual(len(ADDITIONAL_IMAGE_FILES), 34)

        for name in ADDITIONAL_IMAGE_FILES:
            with self.subTest(name=name):
                self.assertIn(self.prefix + name, self.resources)

    def test_new_image_directories_are_not_wildcarded(self):
        directories = (
            "assets/evidence/",
            "assets/group/",
            "assets/scene/",
            "assets/zoom/",
        )

        actual = {
            resource.removeprefix(self.prefix)
            for resource in self.resources
            if resource.startswith(self.prefix)
            and resource.removeprefix(
                self.prefix
            ).startswith(directories)
        }

        self.assertEqual(
            actual,
            set(ADDITIONAL_IMAGE_FILES),
        )

    def test_protected_and_unknown_images_are_denied(self):
        for name in (
            "assets/evidence/d07.webp",
            "assets/evidence/t_d07.webp",
            "assets/evidence/E26.png",
            "assets/evidence/E30.png",
            "assets/evidence/unknown.webp",
            "assets/group/unknown.webp",
            "assets/scene/unknown.webp",
            "assets/zoom/unknown.webp",
            "assets/ending/card_full.webp",
            ".env",
        ):
            with self.subTest(name=name):
                self.assertFalse(self.allowed(name))

    def test_existing_permissions_remain(self):
        for name in (
            "index.html",
            "assets/index-test.js",
            "assets/index-test.css",
            "assets/logo/logo.svg",
            "assets/backgrounds/school.webp",
        ):
            with self.subTest(name=name):
                self.assertTrue(self.allowed(name))

    def test_encryption_requirement_preserved(self):
        self.assertEqual(
            self.statement["Condition"]["StringEquals"][
                "s3:x-amz-server-side-encryption"
            ],
            "AES256",
        )


if __name__ == "__main__":
    unittest.main()
