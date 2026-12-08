import pytest

from fastapi import HTTPException

from crimescene.api.ending_image_service import (
    resolve_ending_webp,
)
from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)


def make_state(code=None):
    outcomes = {
        "NO_EVIDENCE": "FAILURE",
        "UNSOLVED": "FAILURE",
        "ESTIMATED": "ESTIMATED",
        "FULL": "SUCCESS",
        "DEEP": "SUCCESS",
    }

    return GameState(
        case_id="CASE-001",
        session_id="ending-webp-test",
        content_version="case001_1120",
        phase=(
            GamePhase.FINISHED
            if code else GamePhase.INVESTIGATION
        ),
        current_chapter="CH01",
        unlocked_chapters=["CH00", "CH01"],
        unlocked_characters=["C01"],
        evidence={},
        flags=[],
        presented={},
        attempts_left=3,
        score=0,
        outcome=outcomes.get(code),
        ending_code=code,
        deep_eligible=code == "DEEP",
        revision=1,
        disclosed_cards=[],
        document_grants=[],
    )


@pytest.fixture
def image_dir(tmp_path, monkeypatch):
    from crimescene.api import ending_image_service

    monkeypatch.setattr(
        ending_image_service,
        "get_packaged_ending_directory",
        lambda: tmp_path / "packaged",
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENDING_IMAGE_DIR",
        str(tmp_path),
    )

    for name in (
        "card_unproven.webp",
        "card_escaped.webp",
        "card_estimated.webp",
        "card_full.webp",
        "card_deep.webp",
        "unproven.webp",
    ):
        (tmp_path / name).write_bytes(b"test-image")

    return tmp_path


@pytest.mark.parametrize(
    "code, filename",
    [
        ("NO_EVIDENCE", "card_unproven.webp"),
        ("UNSOLVED", "card_escaped.webp"),
        ("ESTIMATED", "card_estimated.webp"),
        ("FULL", "card_full.webp"),
        ("DEEP", "card_deep.webp"),
    ],
)
def test_server_selected_card(image_dir, code, filename):
    assert resolve_ending_webp(
        make_state(code), "card"
    ) == image_dir / filename


@pytest.mark.parametrize("kind", ["card", "scene"])
def test_unfinished_game_denied(image_dir, kind):
    with pytest.raises(HTTPException) as exc:
        resolve_ending_webp(make_state(), kind)

    assert exc.value.status_code == 409
    assert exc.value.headers["Cache-Control"] == "private, no-store"


def test_no_evidence_scene(image_dir):
    assert resolve_ending_webp(
        make_state("NO_EVIDENCE"), "scene"
    ) == image_dir / "unproven.webp"


def test_wrong_scene_denied(image_dir):
    with pytest.raises(HTTPException) as exc:
        resolve_ending_webp(make_state("FULL"), "scene")

    assert exc.value.status_code == 404


@pytest.mark.parametrize(
    "kind",
    ["../card_deep.webp", "unknown", "DEEP"],
)
def test_invalid_kind_denied(image_dir, kind):
    with pytest.raises(HTTPException) as exc:
        resolve_ending_webp(make_state("FULL"), kind)

    assert exc.value.status_code == 404


def test_missing_card_denied(image_dir):
    (image_dir / "card_full.webp").unlink()

    with pytest.raises(HTTPException) as exc:
        resolve_ending_webp(make_state("FULL"), "card")

    assert exc.value.status_code == 404


def test_empty_card_denied(image_dir):
    (image_dir / "card_full.webp").write_bytes(b"")

    with pytest.raises(HTTPException) as exc:
        resolve_ending_webp(make_state("FULL"), "card")

    assert exc.value.status_code == 404



def test_ending_http_session_isolation(image_dir, tmp_path):
    from fastapi.testclient import TestClient

    from crimescene.api.app import create_app
    from crimescene.trigger.atomic_dialogue import (
        SQLiteCase001Repository,
    )

    repository = SQLiteCase001Repository(
        tmp_path / "ending-http.sqlite3"
    )

    app = create_app(
        repository,
        session_secret="ending-http-test-" + "x" * 40,
    )

    app.state.content_version = "case001_1120"

    with TestClient(app) as owner, TestClient(app) as other:
        created = owner.post("/api/games")
        assert created.status_code == 201

        session_id = created.json()["sessionId"]

        base = f"/api/games/{session_id}/ending"

        another = other.post("/api/games")
        assert another.status_code == 201
        assert another.json()["sessionId"] != session_id

        # Unfinished sessions must not expose ending images.
        for kind in ("card", "scene"):
            response = owner.get(f"{base}/{kind}")
            assert response.status_code == 409
            assert response.headers["cache-control"] == "private, no-store"

        # Synthetic finished state in the isolated test DB only.
        before = repository.load_state(session_id)

        finished = GameState.model_validate({
            **before.model_dump(),
            "phase": GamePhase.FINISHED,
            "ending_code": "NO_EVIDENCE",
            "outcome": "FAILURE",
            "deep_eligible": False,
            "revision": before.revision + 1,
        })

        repository.commit_state(
            expected_state=before,
            updated_state=finished,
        )

        for kind, filename in (
            ("card", "card_unproven.webp"),
            ("scene", "unproven.webp"),
        ):
            response = owner.get(f"{base}/{kind}")

            assert response.status_code == 200
            assert response.content == (image_dir / filename).read_bytes()
            assert response.headers["content-type"] == "image/webp"
            assert response.headers["cache-control"] == "private, no-store"
            assert response.headers["x-content-type-options"] == "nosniff"

            denied = other.get(f"{base}/{kind}")

            assert denied.status_code == 404
            assert denied.headers["cache-control"] == "private, no-store"

        owner.cookies.clear()

        assert owner.get(f"{base}/card").status_code == 404
        assert owner.get(f"{base}/scene").status_code == 404

        assert repository.load_state(session_id) == finished


def test_packaged_full_card_fallback(image_dir):
    (image_dir / "card_full.webp").unlink()

    packaged = image_dir / "packaged"
    packaged.mkdir()

    card = packaged / "card_full.webp"
    card.write_bytes(b"test-image")

    assert resolve_ending_webp(
        make_state("FULL"), "card"
    ) == card


def test_packaged_deep_card_fallback(image_dir):
    (image_dir / "card_deep.webp").unlink()

    packaged = image_dir / "packaged"
    packaged.mkdir()

    card = packaged / "card_deep.webp"
    card.write_bytes(b"test-image")

    assert resolve_ending_webp(
        make_state("DEEP"), "card"
    ) == card


def test_invalid_configured_card_never_bypassed(image_dir):
    (image_dir / "card_full.webp").write_bytes(b"")

    packaged = image_dir / "packaged"
    packaged.mkdir()
    (packaged / "card_full.webp").write_bytes(b"valid")

    with pytest.raises(HTTPException) as exc:
        resolve_ending_webp(make_state("FULL"), "card")

    assert exc.value.status_code == 404
