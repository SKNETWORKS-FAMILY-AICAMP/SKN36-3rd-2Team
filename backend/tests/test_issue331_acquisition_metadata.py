"""Issue #331 - 증거 획득 메타데이터 회귀 테스트."""

from importlib import import_module
from types import SimpleNamespace

import pytest

from fastapi.testclient import TestClient
from pydantic import ValidationError

from crimescene.api.app import create_app
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GameState,
)
from crimescene.trigger.atomic_dialogue import (
    SQLiteCase001Repository,
)


app_module = import_module("crimescene.api.app")


def test_legacy_evidence_state():
    state = EvidenceState.model_validate({
        "stage": "found",
    })

    assert state.stage == "found"
    assert state.acquired_by is None


@pytest.mark.parametrize(
    "method",
    ["question", "present", "initial"],
)
def test_acquisition_metadata_roundtrip(method):
    state = EvidenceState(
        stage="found",
        acquired_by=method,
    )

    restored = EvidenceState.model_validate_json(
        state.model_dump_json()
    )

    assert restored == state
    assert restored.acquired_by == method


@pytest.mark.parametrize(
    "method",
    ["unknown", "C01", "", 1, True, []],
)
def test_invalid_acquisition_metadata(method):
    with pytest.raises(ValidationError):
        EvidenceState(
            stage="found",
            acquired_by=method,
        )


@pytest.mark.parametrize(
    "method",
    ["question", "present", "initial", None],
)
def test_acquisition_metadata_http(
    tmp_path,
    monkeypatch,
    method,
):
    repository = SQLiteCase001Repository(
        tmp_path / "issue331.sqlite3"
    )

    app = create_app(
        repository,
        session_secret="issue331-test-" + "x" * 40,
    )

    monkeypatch.setattr(
        app_module,
        "select_authorized_player_documents",
        lambda documents, state, evaluator: (),
    )

    with TestClient(app) as client:
        app.state.dialogue_resources = SimpleNamespace(
            evidence_rules={
                "E01": EvidenceRule(
                    name="테스트 증거",
                    score=1,
                    holder="C01",
                    prerequisites=[],
                    presentation=[],
                    q=[],
                ),
            },
            documents=(),
            evaluator=object(),
            trusted_edges=(),
        )

        response = client.post("/api/games")
        assert response.status_code == 201, response.text

        sid = response.json()["sessionId"]

        response = client.post(
            f"/api/games/{sid}/prologue/complete"
        )
        assert response.status_code == 200, response.text

        url = f"/api/games/{sid}/evidence/E01"

        # 미획득 상태에는 메타데이터도 공개하지 않는다.
        assert client.get(url).status_code == 404

        old = repository.load_state(sid)

        updated = GameState.model_validate({
            **old.model_dump(mode="python"),
            "evidence": {
                **old.evidence,
                "E01": EvidenceState(
                    stage="found",
                    acquired_by=method,
                ),
            },
            "score": old.score + 1,
            "revision": old.revision + 1,
        })

        repository.commit_state(
            expected_state=old,
            updated_state=updated,
        )

        persisted = repository.load_state(sid)

        assert persisted.evidence["E01"].acquired_by == method

        response = client.get(url)

        assert response.status_code == 200, response.text

        detail = response.json()

        assert detail["acquiredBy"] == method
        assert detail["holderId"] == "C01"
        assert response.headers["Cache-Control"] == (
            "private, no-store"
        )

        # 조회로 인해 게임 상태가 변경되지 않아야 한다.
        assert repository.load_state(sid) == persisted


@pytest.mark.parametrize(
    "method",
    ["question", "present", "initial", None],
)
def test_collection_records_acquisition_method(method):
    from crimescene.scenario.evidence_collection import (
        collect_evidence,
    )
    from crimescene.scenario.schemas.game_state import GamePhase

    state = GameState(
        case_id="CASE-001",
        session_id="issue331-collection",
        phase=GamePhase.INVESTIGATION,
        unlocked_characters=["C01"],
        evidence={},
        flags=[],
        presented={},
        attempts_left=3,
        score=0,
        outcome="ONGOING",
        deep_eligible=False,
        revision=0,
        disclosed_cards=[],
        document_grants=[],
    )

    rules = {
        "E01": EvidenceRule(
            name="테스트 증거",
            score=1,
            holder="C01",
            prerequisites=[],
            presentation=[],
            q=[],
        ),
    }

    # 접근 권한 승인 단계만 대체하고 실제 수집 함수를 검증한다.
    evaluator = SimpleNamespace(
        is_allowed=lambda *args, **kwargs: True,
    )

    parameters = {
        "evidence_id": "E01",
        "evidence_rules": rules,
        "acquisition_policy_ids": {
            "E01": "test-policy",
        },
        "evaluator": evaluator,
        "active_character_id": "C01",
    }

    result = collect_evidence(
        state=state,
        acquired_by=method,
        **parameters,
    )

    assert result.created
    assert result.state.evidence["E01"].acquired_by == method
    assert result.state.score == 1
    assert result.state.revision == 1

    # 중복 획득은 최초 메타데이터 및 점수를 변경하지 않는다.
    duplicate = collect_evidence(
        state=result.state,
        acquired_by="present",
        **parameters,
    )

    assert not duplicate.created
    assert duplicate.state == result.state
    assert duplicate.state.evidence["E01"].acquired_by == method


def test_objective_guidance_has_actionable_description():
    from crimescene.api.inference_http import (
        OBJECTIVE_DISPLAY_TEXT,
    )

    title, description = OBJECTIVE_DISPLAY_TEXT[
        "OBJ_CHECK_DRAFT_EMAIL"
    ]

    assert title != description
    assert "조사 장소" in description
    assert "날짜와 시간" in description
    assert "대조" in description



def build_metadata_state(evidence, presented=None):
    from crimescene.scenario.schemas.game_state import GamePhase

    return GameState(
        case_id="CASE-001",
        session_id="issue331-dialogue",
        phase=GamePhase.INVESTIGATION,
        unlocked_characters=["C01"],
        evidence=evidence,
        flags=[],
        presented=presented or {},
        attempts_left=3,
        score=2,
        outcome="ONGOING",
        deep_eligible=False,
        revision=5,
        disclosed_cards=[],
        document_grants=[],
    )


@pytest.mark.parametrize(
    "submitted, presented, expected",
    [
        ((), {}, "question"),
        (None, {}, "question"),
        (("E01",), {"C01": ["E01"]}, "present"),
        (("E01",), {}, None),
        (("E01",), {"C02": ["E01"]}, None),
        (
            ("E01", "E03"),
            {"C01": ["E01", "E03"]},
            None,
        ),
    ],
)
def test_dialogue_acquisition_metadata(
    submitted,
    presented,
    expected,
):
    from crimescene.scenario.evidence_collection import (
        annotate_dialogue_acquisition,
    )

    state = build_metadata_state(
        {
            "E01": EvidenceState(
                stage="found",
                acquired_by="initial",
            ),
            "E02": EvidenceState(stage="found"),
        },
        presented=presented,
    )

    updated = annotate_dialogue_acquisition(
        state,
        previously_collected=frozenset({"E01"}),
        character_id="C01",
        presented_evidence_ids=submitted,
    )

    assert updated.evidence["E02"].acquired_by == expected

    # 기존 증거 및 원본 상태를 변경하지 않는다.
    assert updated.evidence["E01"].acquired_by == "initial"
    assert state.evidence["E02"].acquired_by is None

    assert updated.score == state.score
    assert updated.revision == state.revision
    assert updated.flags == state.flags
    assert updated.presented == state.presented


def test_dialogue_does_not_backfill_legacy_metadata():
    from crimescene.scenario.evidence_collection import (
        annotate_dialogue_acquisition,
    )

    state = build_metadata_state({
        "E01": EvidenceState(stage="found"),
    })

    updated = annotate_dialogue_acquisition(
        state,
        previously_collected=frozenset({"E01"}),
        character_id="C01",
    )

    assert updated == state
    assert updated.evidence["E01"].acquired_by is None


@pytest.mark.parametrize(
    "evidence_id",
    ["E26", "E27", "E29", "E30"],
)
def test_dialogue_metadata_preserves_protected_evidence(
    evidence_id,
):
    from crimescene.scenario.evidence_collection import (
        annotate_dialogue_acquisition,
    )

    state = build_metadata_state({
        evidence_id: EvidenceState(stage="found"),
    })

    updated = annotate_dialogue_acquisition(
        state,
        previously_collected=frozenset(),
        character_id="C01",
    )

    assert updated == state


def test_dialogue_metadata_does_not_override_existing_route():
    from crimescene.scenario.evidence_collection import (
        annotate_dialogue_acquisition,
    )

    state = build_metadata_state({
        "E02": EvidenceState(
            stage="found",
            acquired_by="initial",
        ),
    })

    updated = annotate_dialogue_acquisition(
        state,
        previously_collected=frozenset(),
        character_id="C01",
    )

    assert updated == state


def test_dialogue_metadata_requires_unlocked_npc():
    from crimescene.scenario.evidence_collection import (
        annotate_dialogue_acquisition,
    )

    state = build_metadata_state({
        "E02": EvidenceState(stage="found"),
    })

    assert annotate_dialogue_acquisition(
        state,
        previously_collected=frozenset(),
        character_id="C02",
    ) == state


@pytest.mark.parametrize(
    "target, expect_office",
    [
        ("E20", True),
        ("E19", False),
    ],
)
def test_objective_office_guidance(target, expect_office):
    from crimescene.api.inference_http import (
        objective_display_text,
    )
    from crimescene.scenario.investigation_progress import (
        ObjectiveRule,
    )

    rule = ObjectiveRule(
        objective_id="OBJ_CHECK_DRAFT_EMAIL",
        chapter="CH02",
        required_evidence=frozenset(),
        target_evidence=frozenset({target}),
    )

    title, description = objective_display_text(rule)

    assert title == "신기범의 일정 확인"
    assert ("2층 신기범 사무실" in description) is expect_office
    assert "E20" not in description
    assert "E19" not in description
    assert title != description
