"""Issue #329 - 증거 사진 API 보안 회귀 테스트."""

import base64

import pytest
from fastapi.testclient import TestClient

from crimescene.api.app import create_app
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GameState,
)
from crimescene.trigger.atomic_dialogue import (
    SQLiteCase001Repository,
)


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
    "AAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
)


def start_game(client):
    response = client.post("/api/games")
    assert response.status_code == 201, response.text

    sid = response.json()["sessionId"]

    response = client.post(
        f"/api/games/{sid}/prologue/complete"
    )
    assert response.status_code == 200, response.text

    return sid


def grant_evidence(repository, sid, evidence_id):
    old = repository.load_state(sid)

    updated = GameState.model_validate({
        **old.model_dump(mode="python"),
        "evidence": {
            **old.evidence,
            evidence_id: EvidenceState(stage="found"),
        },
        "score": old.score + 1,
        "revision": old.revision + 1,
    })

    repository.commit_state(
        expected_state=old,
        updated_state=updated,
    )


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    image_dir = tmp_path / "photos"
    image_dir.mkdir()

    monkeypatch.setenv(
        "CRIMESCENE_EVIDENCE_IMAGE_DIR",
        str(image_dir),
    )

    repository = SQLiteCase001Repository(
        tmp_path / "issue329.sqlite3"
    )

    app = create_app(
        repository,
        session_secret="issue329-test-" + "x" * 40,
    )

    with TestClient(app) as owner, TestClient(app) as other:
        sid = start_game(owner)
        other_sid = start_game(other)

        yield (
            repository,
            owner,
            other,
            sid,
            other_sid,
            image_dir,
        )


def photo_url(sid, evidence_id):
    return f"/api/games/{sid}/evidence/{evidence_id}/photo"


@pytest.mark.parametrize("eid", ["E11", "E16", "E19", "E24"])
def test_collected_approved_photo(runtime, eid):
    repository, owner, _, sid, _, image_dir = runtime

    grant_evidence(repository, sid, eid)
    (image_dir / f"{eid}.png").write_bytes(PNG)

    response = owner.get(photo_url(sid, eid))

    assert response.status_code == 200, response.text
    assert response.content == PNG
    assert response.headers["Content-Type"] == "image/png"
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_thumbnail_falls_back_to_original(runtime):
    repository, owner, _, sid, _, image_dir = runtime

    grant_evidence(repository, sid, "E19")
    (image_dir / "E19.png").write_bytes(PNG)

    response = owner.get(
        photo_url(sid, "E19"),
        params={"thumbnail": "true"},
    )

    assert response.status_code == 200
    assert response.content == PNG


def test_thumbnail_is_preferred_when_available(runtime):
    repository, owner, _, sid, _, image_dir = runtime

    grant_evidence(repository, sid, "E19")

    original = PNG
    thumbnail = PNG + b"thumbnail"

    (image_dir / "E19.png").write_bytes(original)
    (image_dir / "E19_thumb.png").write_bytes(thumbnail)

    response = owner.get(
        photo_url(sid, "E19"),
        params={"thumbnail": "true"},
    )

    assert response.status_code == 200
    assert response.content == thumbnail

    response = owner.get(photo_url(sid, "E19"))

    assert response.status_code == 200
    assert response.content == original


def test_missing_photo_returns_404(runtime):
    repository, owner, _, sid, _, _ = runtime

    grant_evidence(repository, sid, "E11")

    response = owner.get(photo_url(sid, "E11"))

    assert response.status_code == 404
    assert response.json()["detail"] == "증거 이미지 파일이 없습니다."


def test_uncollected_photo_remains_hidden(runtime):
    repository, owner, _, sid, _, image_dir = runtime

    (image_dir / "E19.png").write_bytes(PNG)

    assert "E19" not in repository.load_state(sid).evidence

    response = owner.get(photo_url(sid, "E19"))

    assert response.status_code == 404
    assert response.json()["detail"] == "증거를 찾을 수 없습니다."


@pytest.mark.parametrize("eid", ["E26", "E30"])
def test_protected_photo_remains_blocked(runtime, eid):
    repository, owner, _, sid, _, image_dir = runtime

    grant_evidence(repository, sid, eid)
    (image_dir / f"{eid}.png").write_bytes(PNG)

    response = owner.get(photo_url(sid, eid))

    assert response.status_code == 404


def test_cross_session_photo_access_denied(runtime):
    repository, owner, other, sid, other_sid, image_dir = runtime

    grant_evidence(repository, sid, "E19")
    (image_dir / "E19.png").write_bytes(PNG)

    assert owner.get(photo_url(sid, "E19")).status_code == 200

    response = other.get(photo_url(sid, "E19"))

    assert response.status_code in {403, 404}
    assert response.content != PNG

    response = other.get(photo_url(other_sid, "E19"))

    assert response.status_code == 404


def test_symlink_escape_denied(runtime, tmp_path):
    repository, owner, _, sid, _, image_dir = runtime

    grant_evidence(repository, sid, "E19")

    outside = tmp_path / "outside.png"
    outside.write_bytes(PNG)

    try:
        (image_dir / "E19.png").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("현재 환경에서 심볼릭 링크 생성 불가")

    response = owner.get(photo_url(sid, "E19"))

    assert response.status_code == 404
    assert response.content != PNG
