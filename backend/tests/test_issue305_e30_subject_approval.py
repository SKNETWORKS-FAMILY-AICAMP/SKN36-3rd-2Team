"""Independent E30 subject approval regression tests."""

import httpx
import pytest

from crimescene.api.django_content_client import DjangoContentClient


REQUEST = {
    "case_id": "CASE-001",
    "release_version": "v0.15.0",
    "release_checksum": "sha256:" + "a" * 64,
    "consent_review_version": "v0.16.0",
    "review_version": "v0.17.0",
}

VALID_RESPONSE = {
    **REQUEST,
    "scope": "E30_SUBJECT_REVIEW",
    "approved": True,
}


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, VALID_RESPONSE, True),
        (403, {}, False),
        (404, {}, False),
        (503, {}, False),
        (200, {}, False),
        (200, {**VALID_RESPONSE, "approved": False}, False),
        (200, {**VALID_RESPONSE, "approved": 1}, False),
        (
            200,
            {**VALID_RESPONSE, "scope": "E30_CONSENT_REVIEW"},
            False,
        ),
        (
            200,
            {**VALID_RESPONSE, "review_version": "v0.99.0"},
            False,
        ),
        (
            200,
            {**VALID_RESPONSE, "release_checksum": "invalid"},
            False,
        ),
        (
            200,
            {**VALID_RESPONSE, "unexpected": "data"},
            False,
        ),
    ],
)
def test_subject_approval_response(status, body, expected):
    def handler(request):
        assert request.headers["X-Content-Service-Token"] == "x" * 40

        assert request.url.path == (
            "/api/content/internal/cases/CASE-001/releases/"
            "v0.15.0/e30-consent-reviews/v0.16.0/"
            "subject-reviews/v0.17.0/"
        )

        return httpx.Response(status, json=body)

    with DjangoContentClient(
        base_url="http://127.0.0.1:18004",
        token="x" * 40,
        transport=httpx.MockTransport(handler),
    ) as client:
        assert client.get_e30_subject_approval(**REQUEST) is expected


@pytest.mark.parametrize(
    "overrides",
    [
        {"case_id": "CASE-002"},
        {"review_version": "../secret"},
        {"review_version": "v0.15.0"},
        {"review_version": "v0.16.0"},
        {"consent_review_version": "invalid"},
        {"release_checksum": "invalid"},
    ],
)
def test_invalid_subject_review_never_calls_django(overrides):
    def handler(request):
        pytest.fail("Invalid request reached Django")

    with DjangoContentClient(
        base_url="http://127.0.0.1:18004",
        token="x" * 40,
        transport=httpx.MockTransport(handler),
    ) as client:
        assert client.get_e30_subject_approval(
            **{**REQUEST, **overrides}
        ) is False


def test_subject_approval_timeout():
    def handler(request):
        raise httpx.ReadTimeout(
            "Synthetic timeout",
            request=request,
        )

    with DjangoContentClient(
        base_url="http://127.0.0.1:18004",
        token="x" * 40,
        transport=httpx.MockTransport(handler),
    ) as client:
        assert client.get_e30_subject_approval(**REQUEST) is False


def test_subject_approval_invalid_json():
    def handler(request):
        return httpx.Response(200, content=b"INVALID JSON")

    with DjangoContentClient(
        base_url="http://127.0.0.1:18004",
        token="x" * 40,
        transport=httpx.MockTransport(handler),
    ) as client:
        assert client.get_e30_subject_approval(**REQUEST) is False
