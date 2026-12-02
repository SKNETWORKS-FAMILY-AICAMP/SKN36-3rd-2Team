"""Issue #305 - independent protected testimony approval tests."""

from types import SimpleNamespace
from unittest.mock import patch

from django.http import Http404
from django.test import SimpleTestCase
from django.urls import resolve
from rest_framework.response import Response

from .release_views import (
    InternalE30ConsentReviewView,
    InternalE30SubjectReviewView,
    e30_review_digest,
)


class E30SubjectReviewTests(SimpleTestCase):
    CASE_ID = "CASE-001"
    BASE_VERSION = "v0.15.0"
    CONSENT_VERSION = "v0.16.0"
    SUBJECT_VERSION = "v0.17.0"
    BASE_CHECKSUM = "sha256:" + "a" * 64

    def setUp(self):
        self.consent_manifest = {
            "scope": "E30_CONSENT_REVIEW",
            "consent_ui_approved": True,
        }

        self.consent_review = self.make_release(
            self.consent_manifest
        )

        self.subject_manifest = {
            "scope": "E30_SUBJECT_REVIEW",
            "case_id": self.CASE_ID,
            "content_version": "case001_1120",
            "base_release_version": self.BASE_VERSION,
            "base_release_checksum": self.BASE_CHECKSUM,
            "consent_review_version": self.CONSENT_VERSION,
            "consent_review_checksum": self.consent_review.checksum,
            "subject_approved": True,
            "approved_by": "synthetic-test-reviewer",
            "approval_ref": "synthetic-test-reference",
        }

    @staticmethod
    def make_release(manifest):
        return SimpleNamespace(
            manifest=manifest,
            checksum=f"sha256:{e30_review_digest(manifest)}",
        )

    def invoke(self, subject_review=None, **overrides):
        arguments = {
            "case_id": self.CASE_ID,
            "version": self.BASE_VERSION,
            "consent_review_version": self.CONSENT_VERSION,
            "review_version": self.SUBJECT_VERSION,
        }
        arguments.update(overrides)

        if subject_review is None:
            subject_review = self.make_release(
                self.subject_manifest
            )

        consent_response = Response({
            "case_id": self.CASE_ID,
            "release_version": self.BASE_VERSION,
            "release_checksum": self.BASE_CHECKSUM,
            "review_version": self.CONSENT_VERSION,
            "approved": True,
        })

        with (
            patch.object(
                InternalE30ConsentReviewView,
                "get",
                return_value=consent_response,
            ),
            patch(
                "apps.content.release_views.get_object_or_404",
                side_effect=[
                    self.consent_review,
                    subject_review,
                ],
            ),
        ):
            return InternalE30SubjectReviewView().get(
                None,
                **arguments,
            )

    def test_subject_review_route(self):
        match = resolve(
            "/api/content/internal/cases/CASE-001/releases/"
            "v0.15.0/e30-consent-reviews/v0.16.0/"
            "subject-reviews/v0.17.0/"
        )

        self.assertIs(
            match.func.cls,
            InternalE30SubjectReviewView,
        )

    def test_valid_independent_approval(self):
        response = self.invoke()

        self.assertEqual(response.status_code, 200)
        self.assertIs(response.data["approved"], True)
        self.assertEqual(
            response.data["scope"],
            "E30_SUBJECT_REVIEW",
        )
        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

        self.assertEqual(
            set(response.data),
            {
                "scope",
                "case_id",
                "release_version",
                "release_checksum",
                "consent_review_version",
                "review_version",
                "approved",
            },
        )

    def test_invalid_manifest_denied(self):
        cases = [
            {"subject_approved": False},
            {"subject_approved": 1},
            {"scope": "E30_CONSENT_REVIEW"},
            {"case_id": "CASE-002"},
            {"content_version": "invalid"},
            {"base_release_version": "v0.99.0"},
            {"base_release_checksum": "invalid"},
            {"consent_review_version": "v0.99.0"},
            {"consent_review_checksum": "invalid"},
            {"approved_by": ""},
            {"approval_ref": ""},
            {"unexpected": "data"},
        ]

        for override in cases:
            with self.subTest(override=override):
                release = self.make_release({
                    **self.subject_manifest,
                    **override,
                })

                with self.assertRaises(Http404):
                    self.invoke(subject_review=release)

    def test_checksum_mismatch_denied(self):
        release = self.make_release(
            self.subject_manifest
        )
        release.checksum = "sha256:" + "0" * 64

        with self.assertRaises(Http404):
            self.invoke(subject_review=release)

    def test_review_version_reuse_denied(self):
        for version in (
            self.BASE_VERSION,
            self.CONSENT_VERSION,
        ):
            with self.subTest(version=version):
                with self.assertRaises(Http404):
                    self.invoke(review_version=version)

    def test_wrong_case_denied(self):
        with self.assertRaises(Http404):
            self.invoke(case_id="CASE-002")

    def test_consent_review_failure_denied(self):
        with patch.object(
            InternalE30ConsentReviewView,
            "get",
            side_effect=Http404,
        ):
            with self.assertRaises(Http404):
                InternalE30SubjectReviewView().get(
                    None,
                    case_id=self.CASE_ID,
                    version=self.BASE_VERSION,
                    consent_review_version=self.CONSENT_VERSION,
                    review_version=self.SUBJECT_VERSION,
                )
