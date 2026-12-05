"""Evidence image availability and access regression tests."""

import pytest

from crimescene.api.evidence_image_service import (
    has_private_evidence_image,
    resolve_evidence_image,
)

from test_issue329_evidence_photo_http import (
    PNG,
    runtime as photo_runtime,
    grant_evidence,
    photo_url,
)

from test_expanded_ending_http import runtime

from test_final_evidence_detail import (
    timeline_runtime,
    acquire,
    detail,
)


ALL_IDS = [f"E{i:02d}" for i in range(1, 31)]
BLOCKED_IDS = {"E07", "E26", "E30"}


@pytest.fixture
def image_directory(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_EVIDENCE_IMAGE_DIR",
        str(tmp_path),
    )
    return tmp_path


@pytest.mark.parametrize("eid", ALL_IDS)
def test_complete_image_policy(image_directory, eid):
    original = image_directory / f"{eid}.png"

    assert not has_private_evidence_image(eid)
    assert resolve_evidence_image(eid) is None

    original.write_bytes(PNG)

    expected = eid not in BLOCKED_IDS

    assert has_private_evidence_image(eid) is expected

    if expected:
        assert resolve_evidence_image(eid) == (
            original.resolve(),
            "image/png",
        )
    else:
        assert resolve_evidence_image(eid) is None
        assert resolve_evidence_image(
            eid, thumbnail=True
        ) is None


@pytest.mark.parametrize(
    "eid",
    ["", "E00", "E31", "e20", "../E20", "E20/../E19"],
)
def test_invalid_image_id(image_directory, eid):
    assert resolve_evidence_image(eid) is None
    assert not has_private_evidence_image(eid)


@pytest.mark.parametrize(
    "extension, mime",
    [
        (".png", "image/png"),
        (".jpg", "image/jpeg"),
        (".jpeg", "image/jpeg"),
        (".webp", "image/webp"),
    ],
)
def test_supported_image_formats(
    image_directory, extension, mime
):
    path = image_directory / f"E20{extension}"
    path.write_bytes(PNG)

    assert resolve_evidence_image("E20") == (
        path.resolve(),
        mime,
    )


def test_thumbnail_fallback(image_directory):
    path = image_directory / "E20.png"
    path.write_bytes(PNG)

    assert resolve_evidence_image(
        "E20", thumbnail=True
    ) == (path.resolve(), "image/png")


def test_thumbnail_preference(image_directory):
    original = image_directory / "E20.png"
    thumbnail = image_directory / "E20_thumb.webp"

    original.write_bytes(PNG)
    thumbnail.write_bytes(PNG)

    assert resolve_evidence_image(
        "E20", thumbnail=True
    ) == (thumbnail.resolve(), "image/webp")


def test_thumbnail_only_not_available(image_directory):
    thumbnail = image_directory / "E20_thumb.png"
    thumbnail.write_bytes(PNG)

    assert not has_private_evidence_image("E20")


def test_e20_photo_recovery(photo_runtime):
    repository, owner, other, sid, _, directory = photo_runtime

    grant_evidence(repository, sid, "E20")

    url = photo_url(sid, "E20")

    assert owner.get(url).status_code == 404

    path = directory / "E20.png"
    path.write_bytes(PNG)

    before = repository.load_state(sid)

    response = owner.get(url)

    assert response.status_code == 200
    assert response.content == PNG
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"

    assert owner.get(
        url, params={"thumbnail": "true"}
    ).status_code == 200

    assert other.get(url).status_code in {403, 404}

    assert repository.load_state(sid) == before


@pytest.mark.parametrize("eid", sorted(BLOCKED_IDS))
def test_blocked_photo_http(photo_runtime, eid):
    repository, owner, _, sid, _, directory = photo_runtime

    grant_evidence(repository, sid, eid)

    (directory / f"{eid}.png").write_bytes(PNG)

    assert owner.get(
        photo_url(sid, eid)
    ).status_code == 404


def test_detail_image_availability(
    timeline_runtime, image_directory
):
    _, client, repository, sid, _ = timeline_runtime

    acquire(timeline_runtime, "E12")

    before = repository.load_state(sid)

    response = detail(client, sid, "E12")
    assert response.status_code == 200
    assert response.json()["hasPrivatePhoto"] is False

    path = image_directory / "E12.png"
    path.write_bytes(PNG)

    response = detail(client, sid, "E12")
    assert response.status_code == 200
    assert response.json()["hasPrivatePhoto"] is True

    path.unlink()

    response = detail(client, sid, "E12")
    assert response.status_code == 200
    assert response.json()["hasPrivatePhoto"] is False

    assert repository.load_state(sid) == before


def test_uncollected_image_metadata_hidden(
    timeline_runtime, image_directory
):
    _, client, _, sid, _ = timeline_runtime

    (image_directory / "E12.png").write_bytes(PNG)

    response = detail(client, sid, "E12")

    assert response.status_code == 404
    assert "hasPrivatePhoto" not in response.json()
