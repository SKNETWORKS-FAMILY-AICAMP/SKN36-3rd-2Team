"""Issue #305 - protected testimony database and HTTP integration."""

import os
from unittest.mock import patch

from django.test import TestCase, override_settings

from .models import (
    Case,
    ContentRelease,
    Evidence,
    EvidencePrerequisite,
    Scene,
)
from .release_views import e30_review_digest


TOKEN = "synthetic-test-token-" + "x" * 40
PRIVATE_BODY = "SYNTHETIC PRIVATE TESTIMONY"


@override_settings(CONTENT_SERVICE_TOKEN=TOKEN)
class E30DatabaseIntegrationTests(TestCase):

    @classmethod
    def create_release(cls, version, manifest):
        return ContentRelease.objects.create(
            case=cls.case,
            version=version,
            manifest=manifest,
            checksum=f"sha256:{e30_review_digest(manifest)}",
        )

    @classmethod
    def setUpTestData(cls):
        cls.case = Case.objects.create(
            case_id="CASE-001",
            title="Synthetic case",
            status=Case.Status.PUBLISHED,
        )

        evidence_metadata = {
            "runtime_enabled": True,
            "canon_approved": True,
            "publication_approved": True,
            "content_version": "case001_1120",
            "source_sha256": "b" * 64,
        }

        prerequisites = ["E14", "E16", "E18"]
        approved = {}
        required = []

        for eid in prerequisites:
            item = Evidence.objects.create(
                case=cls.case,
                evidence_id=eid,
                name=f"Synthetic {eid}",
                score=2,
                metadata=evidence_metadata.copy(),
            )

            required.append(item)

            approved[eid] = {
                "score": 2,
                "source_sha256": "b" * 64,
                "required_evidence": [],
            }

        evidence = Evidence.objects.create(
            case=cls.case,
            evidence_id="E30",
            name="Synthetic protected testimony",
            score=3,
            metadata=evidence_metadata.copy(),
        )

        for item in required:
            EvidencePrerequisite.objects.create(
                dependent=evidence,
                prerequisite=item,
            )

        # Resolve the actual chapter model from the Scene foreign key.
        chapter_model = (
            Scene._meta.get_field("chapter").remote_field.model
        )

        fields = {
            field.name for field in chapter_model._meta.fields
        }

        chapter_data = {
            "case": cls.case,
            "code": "CH04",
        }

        for name in ("title", "name"):
            if name in fields:
                chapter_data[name] = "Synthetic chapter"

        for name in (
            "order",
            "sequence",
            "sort_order",
            "chapter_order",
            "position",
        ):
            if name in fields:
                chapter_data[name] = 4

        chapter = chapter_model.objects.create(**chapter_data)

        cls.scene = Scene.objects.create(
            case=cls.case,
            chapter=chapter,
            scene_id="SC-0405",
            title="Synthetic testimony",
            scene_text=PRIVATE_BODY,
            visibility="UNLOCKED_ONLY",
            metadata={
                "runtime_enabled": True,
                "backend_contract_approved": True,
                "content_version": "case001_1120",
                "source_sha256": "c" * 64,
            },
        )

        cls.base = cls.create_release(
            "v0.15.0",
            {
                "case_id": "CASE-001",
                "content_version": "case001_1120",
                "scope": "LOCAL_INTEGRATION_TEST",
                "approved_evidence": approved,
            },
        )

        consent_manifest = {
            "scope": "E30_CONSENT_REVIEW",
            "case_id": "CASE-001",
            "content_version": "case001_1120",
            "base_release_version": cls.base.version,
            "base_release_checksum": cls.base.checksum,
            "evidence_id": "E30",
            "scene_id": "SC-0405",
            "chapter": "CH04",
            "required_evidence": prerequisites,
            "evidence_sha256": e30_review_digest({
                "evidence_id": "E30",
                "name": evidence.name,
                "score": 3,
                "prerequisites": prerequisites,
                "source_sha256": "b" * 64,
            }),
            "scene_sha256": e30_review_digest({
                "scene_id": "SC-0405",
                "chapter": "CH04",
                "title": cls.scene.title,
                "scene_text": cls.scene.scene_text,
                "source_sha256": "c" * 64,
            }),
            "consent_ui_approved": True,
        }

        cls.consent = cls.create_release(
            "v0.16.0",
            consent_manifest,
        )

        subject_manifest = {
            "scope": "E30_SUBJECT_REVIEW",
            "case_id": "CASE-001",
            "content_version": "case001_1120",
            "base_release_version": cls.base.version,
            "base_release_checksum": cls.base.checksum,
            "consent_review_version": cls.consent.version,
            "consent_review_checksum": cls.consent.checksum,
            "subject_approved": True,
            "approved_by": "synthetic-reviewer",
            "approval_ref": "synthetic-approval",
        }

        cls.subject = cls.create_release(
            "v0.17.0",
            subject_manifest,
        )

        cls.create_release(
            "v0.18.0",
            {
                **subject_manifest,
                "subject_approved": False,
            },
        )

        cls.base_url = (
            "/api/content/internal/cases/CASE-001/"
            "releases/v0.15.0/e30-consent-reviews/"
            "v0.16.0/"
        )

        cls.subject_url = (
            cls.base_url + "subject-reviews/v0.17.0/"
        )

        cls.content_url = cls.subject_url + "content/"

    def get(self, url, token=TOKEN):
        headers = {}

        if token is not None:
            headers["HTTP_X_CONTENT_SERVICE_TOKEN"] = token

        with patch.dict(os.environ, {"APP_ENV": "development"}):
            return self.client.get(url, **headers)

    def test_consent_metadata_only(self):
        response = self.get(self.base_url)

        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["approved"], True)
        self.assertNotContains(response, PRIVATE_BODY)

    def test_subject_metadata_only(self):
        response = self.get(self.subject_url)

        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["approved"], True)
        self.assertNotContains(response, PRIVATE_BODY)

    def test_protected_content_with_valid_approval(self):
        response = self.get(self.content_url)

        self.assertEqual(response.status_code, 200)

        result = response.json()

        self.assertEqual(
            result["scene"]["scene_text"],
            PRIVATE_BODY,
        )
        self.assertEqual(
            result["scene_sha256"],
            e30_review_digest(result["scene"]),
        )
        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

    def test_service_token_required(self):
        for url in (
            self.base_url,
            self.subject_url,
            self.content_url,
        ):
            for token in (None, "invalid-token"):
                with self.subTest(url=url, token=token):
                    response = self.get(url, token)

                    self.assertEqual(response.status_code, 403)
                    self.assertNotIn(
                        PRIVATE_BODY,
                        response.content.decode(),
                    )

    def test_missing_subject_review_denied(self):
        response = self.get(
            self.base_url + "subject-reviews/v0.99.0/content/"
        )

        self.assertEqual(response.status_code, 404)

    def test_rejected_subject_review_denied(self):
        response = self.get(
            self.base_url + "subject-reviews/v0.18.0/content/"
        )

        self.assertEqual(response.status_code, 404)

    def test_modified_scene_denied(self):
        Scene.objects.filter(pk=self.scene.pk).update(
            scene_text="MODIFIED AFTER APPROVAL"
        )

        response = self.get(self.content_url)

        self.assertEqual(response.status_code, 404)
        self.assertNotIn(
            "MODIFIED AFTER APPROVAL",
            response.content.decode(),
        )
    def prepare_v024_reviews(self, *, missing=None, mismatch=None):
        base = self.create_release("v0.24.0", self.base.manifest)
        for old_review, old_version, old_checksum in (
            ("v0.23.1", "v0.23.0", "sha256:bd551c61d3b9f6099d31d26f65567b840d26e9c5ffc71089bca6485136545c27"),
            ("v0.22.1", "v0.22.0", "sha256:9a78e6720b754c673e70d147362c079b644c4d2053a6a498b6aa62b3a80c66b2"),
        ):
            if old_review == missing:
                continue
            contract = {**self.consent.manifest, "base_release_version": old_version, "base_release_checksum": old_checksum}
            if old_review == mismatch:
                contract["scene_sha256"] = "0" * 64
            self.create_release(old_review, contract)
        self.create_release("v0.24.1", {**self.consent.manifest, "base_release_version": base.version, "base_release_checksum": base.checksum})
        return "/api/content/internal/cases/CASE-001/releases/v0.24.0/e30-consent-reviews/v0.24.1/"


    def test_v024_equivalent_consent_allowed(self):
        response = self.get(self.prepare_v024_reviews())
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["approved"], True)
        self.assertNotContains(response, PRIVATE_BODY)


    def test_v024_missing_prior_consent_denied(self):
        self.assertEqual(self.get(self.prepare_v024_reviews(missing="v0.23.1")).status_code, 404)


    def test_v024_mismatched_prior_consent_denied(self):
        self.assertEqual(self.get(self.prepare_v024_reviews(mismatch="v0.22.1")).status_code, 404)


    def test_candidate_fields_cannot_be_registered(self):
        from django.core.exceptions import ValidationError
        for field, value in (("candidate_only", False), ("candidate_release_version", "v0.24.0"), ("candidate_manifest_sha256", "f" * 64)):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                self.create_release("v0.24.0", {**self.base.manifest, field: value})
