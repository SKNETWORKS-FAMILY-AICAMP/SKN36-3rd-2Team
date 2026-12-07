"""Issue #182: SC-0202 puzzle security and progression."""

import hashlib
import json

import pytest

from fastapi.testclient import TestClient

from crimescene.api.expanded_puzzle_runtime import (
    configure_expanded_puzzle,
)

from crimescene.scenario.fund_gap_puzzle import (
    FundGapPuzzle,
    PUZZLE_FLAG,
    INFERENCE_FLAG,
)

from test_day9_investigation_progression import (
    runtime,
    get_state,
    prepare_branches,
    advance,
    collect_action,
)


@pytest.fixture
def puzzle_data():

    # Synthetic fixture only. Not canonical story content.
    return {
        "schema_version": 1,
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scene_id": "SC-0202",
        "release_version": "v9.9.9",
        "rows": [
            {
                "rowId": "ROW-001",
                "transactionCode": "TEST-001",
                "ledgerAmount": 100,
                "noticeAmount": 100,
            },
            {
                "rowId": "ROW-002",
                "transactionCode": "TEST-002",
                "ledgerAmount": 200,
                "noticeAmount": 150,
            },
            {
                "rowId": "ROW-003",
                "transactionCode": "TEST-003",
                "ledgerAmount": 300,
                "noticeAmount": 250,
            },
        ],
    }


@pytest.fixture
def approved_puzzle(runtime, tmp_path, puzzle_data, request, monkeypatch):

    app, _, _, _, _ = runtime
    release = getattr(request, "param", "v9.9.9")
    component = "v0.20.0" if release == "v0.21.0" else release
    puzzle_data["release_version"] = component

    path = tmp_path / "fund_gap_puzzle.json"

    raw = json.dumps(puzzle_data).encode("utf-8")

    path.write_bytes(raw)

    manifest = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_evidence": {
            eid: {}
            for eid in ("E12", "E13", "E17")
        },
        "approved_fund_gap_puzzle": {
            "status": "APPROVED",
            "content_version": "case001_1120",
            "release_version": component,
            "scene_id": "SC-0202",
            "sha256": (
                "sha256:"
                + hashlib.sha256(raw).hexdigest()
            ),
        },
    }

    if release == "v0.21.0":
        from crimescene.api import expanded_chapter_runtime as chapters
        from test_final_release_chapters import checksum

        manifest["approved_truth"] = {"release_version": component}
        # Synthetic trust anchor only: exercise the real digest verifier.
        monkeypatch.setattr(chapters, "RELEASE_MANIFEST_CHECKSUMS", {
            **chapters.RELEASE_MANIFEST_CHECKSUMS,
            release: checksum(manifest),
        })

    app.state.investigation_release_version = release

    assert configure_expanded_puzzle(
        app=app,
        manifest=manifest,
        release_version=release,
        puzzle_path=path,
    )

    return manifest, path


def prepare(runtime):

    prepare_branches(runtime)

    assert advance(
        runtime, "CH02"
    ).status_code == 200

    collect_action(
        runtime,
        "inspect-e12-a",
        "E12",
    )

    collect_action(
        runtime,
        "inspect-e13-a",
        "E13",
    )


def submit(runtime, selected, **extra):

    _, client, _, sid, _ = runtime

    return client.post(
        f"/api/games/{sid}/puzzles/fund-gap/submit",
        json={
            "expectedRevision": get_state(runtime).revision,
            "selectedRowIds": selected,
            **extra,
        },
    )


def test_public_puzzle_requires_evidence(
    runtime,
    approved_puzzle,
):

    _, client, _, sid, _ = runtime

    before = get_state(runtime)

    response = client.get(
        f"/api/games/{sid}/puzzles/fund-gap"
    )

    assert response.status_code == 403
    assert get_state(runtime) == before


@pytest.mark.parametrize("approved_puzzle", ["v9.9.9", "v0.20.0", "v0.21.0"], indirect=True)
def test_public_puzzle_does_not_expose_answer(
    runtime,
    approved_puzzle,
):

    prepare(runtime)

    _, client, _, sid, _ = runtime

    before = get_state(runtime)

    response = client.get(
        f"/api/games/{sid}/puzzles/fund-gap"
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body["rows"]) == 3
    assert body["completed"] is False

    assert set(body) == {
        "puzzleId",
        "revision",
        "completed",
        "rows",
        "requiredEvidenceIds",
    }

    assert body["requiredEvidenceIds"] == ["E12", "E13"]

    assert "correct_rows" not in response.text
    assert "sha256" not in response.text

    assert response.headers["cache-control"] == (
        "private, no-store"
    )

    assert get_state(runtime) == before


@pytest.mark.parametrize(
    "selection",
    [
        ["ROW-001"],
        ["ROW-002"],
        ["ROW-003"],
        ["ROW-001", "ROW-002", "ROW-003"],
    ],
)
def test_wrong_answers_do_not_modify_state(
    runtime,
    approved_puzzle,
    selection,
):

    prepare(runtime)

    before = get_state(runtime)

    response = submit(runtime, selection)

    assert response.status_code == 200
    assert response.json()["accepted"] is False
    assert response.json()["created"] is False

    assert get_state(runtime) == before


@pytest.mark.parametrize("approved_puzzle", ["v9.9.9", "v0.20.0", "v0.21.0"], indirect=True)
def test_correct_answer_atomic_and_idempotent(
    runtime,
    approved_puzzle,
):

    prepare(runtime)

    before = get_state(runtime)

    response = submit(
        runtime,
        ["ROW-003", "ROW-002"],
    )

    assert response.status_code == 200

    assert response.json() == {
        "accepted": True,
        "created": True,
        "completed": True,
        "revision": before.revision + 1,
    }

    after = get_state(runtime)

    assert PUZZLE_FLAG in after.flags
    assert INFERENCE_FLAG in after.flags

    assert after.score == before.score
    assert after.evidence == before.evidence

    assert "E17" not in after.evidence

    repeated = submit(
        runtime,
        ["ROW-002", "ROW-003"],
    )

    assert repeated.status_code == 200
    assert repeated.json()["created"] is False
    assert get_state(runtime) == after


@pytest.mark.parametrize(
    "selection",
    [
        [],
        ["ROW-002", "ROW-002"],
        ["UNKNOWN"],
        ["ROW-002", "UNKNOWN"],
    ],
)
def test_invalid_rows_rejected(
    runtime,
    approved_puzzle,
    selection,
):

    prepare(runtime)

    before = get_state(runtime)

    assert submit(
        runtime,
        selection,
    ).status_code == 422

    assert get_state(runtime) == before


def test_client_cannot_grant_flags(
    runtime,
    approved_puzzle,
):

    prepare(runtime)

    before = get_state(runtime)

    response = submit(
        runtime,
        ["ROW-001"],
        flags=[PUZZLE_FLAG, INFERENCE_FLAG],
        completed=True,
    )

    assert response.status_code == 422

    assert get_state(runtime) == before


def test_stale_revision_rejected(
    runtime,
    approved_puzzle,
):

    prepare(runtime)

    before = get_state(runtime)

    response = submit(
        runtime,
        ["ROW-002", "ROW-003"],
        expectedRevision=before.revision - 1,
    )

    assert response.status_code == 409
    assert get_state(runtime) == before


def test_other_player_denied(
    runtime,
    approved_puzzle,
):

    prepare(runtime)

    app, _, _, sid, _ = runtime

    before = get_state(runtime)

    with TestClient(app) as outsider:

        assert outsider.post(
            "/api/games"
        ).status_code == 201

        url = f"/api/games/{sid}/puzzles/fund-gap"

        assert outsider.get(url).status_code == 404

        assert outsider.post(
            url + "/submit",
            json={
                "expectedRevision": before.revision,
                "selectedRowIds": [
                    "ROW-002",
                    "ROW-003",
                ],
            },
        ).status_code == 404

    assert get_state(runtime) == before


def test_missing_approval_fails_closed(runtime):

    prepare(runtime)

    before = get_state(runtime)

    response = submit(
        runtime,
        ["ROW-002", "ROW-003"],
    )

    assert response.status_code == 503
    assert get_state(runtime) == before


@pytest.mark.parametrize(
    "mode",
    [
        "wrong_release",
        "wrong_status",
        "wrong_digest",
        "missing_evidence",
        "modified_file",
    ],
)
def test_invalid_approval_clears_runtime(
    runtime,
    approved_puzzle,
    mode,
):

    app, _, _, _, _ = runtime

    manifest, path = approved_puzzle

    approval = manifest["approved_fund_gap_puzzle"]

    if mode == "wrong_release":

        approval["release_version"] = "v1.0.0"

    elif mode == "wrong_status":

        approval["status"] = "DRAFT"

    elif mode == "wrong_digest":

        approval["sha256"] = "sha256:" + "a" * 64

    elif mode == "missing_evidence":

        manifest["approved_evidence"].pop("E17")

    elif mode == "modified_file":

        path.write_bytes(
            path.read_bytes() + b" "
        )

    with pytest.raises(PermissionError):

        configure_expanded_puzzle(
            app=app,
            manifest=manifest,
            release_version="v9.9.9",
            puzzle_path=path,
        )

    assert not hasattr(
        app.state,
        "fund_gap_puzzle",
    )
    assert not hasattr(app.state, "fund_gap_puzzle_binding")


def test_approval_removal_disables_puzzle(
    runtime,
    approved_puzzle,
):

    app, _, _, _, _ = runtime

    manifest, path = approved_puzzle

    manifest.pop("approved_fund_gap_puzzle")

    assert not configure_expanded_puzzle(
        app=app,
        manifest=manifest,
        release_version="v9.9.9",
        puzzle_path=path,
    )

    assert not hasattr(
        app.state,
        "fund_gap_puzzle",
    )
    assert not hasattr(app.state, "fund_gap_puzzle_binding")


@pytest.mark.parametrize("approved_puzzle", ["v0.20.0", "v0.21.0"], indirect=True)
@pytest.mark.parametrize("mode", ["release", "missing_binding", "replacement"])
def test_stale_or_unbound_puzzle_denied(runtime, approved_puzzle, mode):
    prepare(runtime)
    app, client, _, sid, _ = runtime
    if mode == "release":
        app.state.investigation_release_version = "v0.22.0"
    elif mode == "missing_binding":
        del app.state.fund_gap_puzzle_binding
    else:
        # Even a same-version replacement has not passed the loader approval.
        app.state.fund_gap_puzzle = app.state.fund_gap_puzzle.model_copy()
    before = get_state(runtime)
    assert client.get(f"/api/games/{sid}/puzzles/fund-gap").status_code == 503
    assert submit(runtime, ["ROW-002", "ROW-003"]).status_code == 503
    assert get_state(runtime) == before


@pytest.mark.parametrize("approved_puzzle", ["v0.21.0"], indirect=True)
@pytest.mark.parametrize("mode", ["manifest", "file", "removed", "component"])
def test_inherited_reload_failure_clears_binding(runtime, approved_puzzle, mode):
    prepare(runtime)
    app, client, _, sid, _ = runtime
    manifest, path = approved_puzzle
    if mode == "manifest":
        manifest["unapproved"] = True
    elif mode == "file":
        path.write_bytes(path.read_bytes() + b" ")
    elif mode == "removed":
        manifest.pop("approved_fund_gap_puzzle")
    else:
        manifest["approved_fund_gap_puzzle"]["release_version"] = "v0.21.0"
    with pytest.raises(PermissionError):
        configure_expanded_puzzle(
            app=app, manifest=manifest, release_version="v0.21.0", puzzle_path=path,
        )
    assert not hasattr(app.state, "fund_gap_puzzle")
    assert not hasattr(app.state, "fund_gap_puzzle_binding")
    before = get_state(runtime)
    assert client.get(f"/api/games/{sid}/puzzles/fund-gap").status_code == 503
    assert submit(runtime, ["ROW-002", "ROW-003"]).status_code == 503
    assert get_state(runtime) == before


@pytest.mark.parametrize(
    "mode",
    [
        "duplicate_row",
        "no_discrepancy",
        "negative_amount",
        "boolean_amount",
    ],
)
def test_invalid_puzzle_data(
    puzzle_data,
    mode,
):

    if mode == "duplicate_row":

        puzzle_data["rows"].append(
            puzzle_data["rows"][0]
        )

    elif mode == "no_discrepancy":

        for row in puzzle_data["rows"]:

            row["noticeAmount"] = row["ledgerAmount"]

    elif mode == "negative_amount":

        puzzle_data["rows"][0]["ledgerAmount"] = -1

    elif mode == "boolean_amount":

        puzzle_data["rows"][0]["ledgerAmount"] = True

    with pytest.raises(ValueError):

        FundGapPuzzle.model_validate_json(
            json.dumps(puzzle_data)
        )

@pytest.fixture
def full_puzzle_runtime(
    runtime,
    approved_puzzle,
    monkeypatch,
):
    """Extend the isolated fixture with approved test actions."""

    from crimescene.api.django_content_client import (
        EvidenceRequirements,
        PlayerScene,
    )

    from crimescene.api.investigation_http import (
        ACTION_CANDIDATES,
    )

    from crimescene.scenario.content_compiler import (
        proposed_routes,
    )

    from crimescene.scenario.investigation_progress import (
        InferenceRule,
    )

    app, _, _, _, _ = runtime

    extra_ids = (
        "inspect-e17-a",
        "inspect-e24-a",
        "inspect-e26-a",
        "inspect-e27-a",
        "inspect-e28-a",
        "inspect-e29-a",
    )

    actions = {
        action_id: ACTION_CANDIDATES[action_id]
        for action_id in extra_ids
    }

    app.state.approved_investigation_actions |= (
        frozenset(extra_ids)
    )

    for action in actions.values():

        app.state.approved_acquisition_routes[
            action.evidence_id
        ] = proposed_routes(
            action.evidence_id,
            action.chapter,
        )

    app.state.e26_section_a_approved = True

    app.state.approved_inference_rules = (
        InferenceRule(
            rule_id="LINK-023",
            inference_id="INF_POST_EVENT_DELETE",
            chapter="CH03",
            evidence_ids=frozenset({
                "E20",
                "E26",
            }),
            required_flags=frozenset({
                "ACT_AUDIT_LOG_ACCESS_VERIFIED",
            }),
        ),
    )

    scenes = {
        action.scene_id: action.chapter
        for action in actions.values()
    }

    requirements = {
        action.evidence_id: sorted(
            action.required_evidence
        )
        for action in actions.values()
    }

    # Match the approved evidence dependency.
    requirements["E17"] = ["E13"]

    django = app.state.django_content_client

    original_scene = django.get_player_scene
    original_requirements = django.get_evidence_requirements

    def get_scene(
        case_id,
        scene_id,
        *,
        investigation_release=None,
    ):

        if scene_id not in scenes:

            return original_scene(
                case_id,
                scene_id,
                investigation_release=investigation_release,
            )

        assert case_id == "CASE-001"
        assert investigation_release == app.state.investigation_release_version

        return PlayerScene(
            scene_id=scene_id,
            chapter=scenes[scene_id],
            title="Synthetic test scene",
            scene_text="Synthetic approved test content.",
        )

    def get_requirements(case_id, evidence_id):

        if evidence_id not in requirements:

            return original_requirements(
                case_id,
                evidence_id,
            )

        assert case_id == "CASE-001"

        return EvidenceRequirements(
            evidence_id=evidence_id,
            prerequisites=requirements[evidence_id],
            player_unlock_verification_required=True,
        )

    monkeypatch.setattr(
        django,
        "get_player_scene",
        get_scene,
    )

    monkeypatch.setattr(
        django,
        "get_evidence_requirements",
        get_requirements,
    )

    return runtime


def collect_direct(runtime, action_id, eid):

    from test_day9_investigation_progression import (
        investigate,
    )

    app, _, _, _, _ = runtime

    before = get_state(runtime)

    response = investigate(runtime, action_id)

    assert response.status_code == 200, response.text

    data = response.json()
    after = get_state(runtime)

    assert data["evidenceId"] == eid
    assert data["created"] is True

    assert set(after.evidence) == (
        set(before.evidence) | {eid}
    )

    assert after.revision == before.revision + 1

    assert after.score == (
        before.score
        + app.state.dialogue_resources.evidence_rules[eid].score
    )

    # Repeat must not grant points or revision.
    repeated = investigate(runtime, action_id)

    assert repeated.status_code == 200
    assert repeated.json()["created"] is False
    assert get_state(runtime) == after


def play_ch02_puzzle(runtime):

    from test_day9_investigation_progression import (
        investigate,
    )

    collect_action(
        runtime,
        "inspect-e12-a",
        "E12",
    )

    collect_action(
        runtime,
        "inspect-e13-a",
        "E13",
    )

    before = get_state(runtime)

    # E17 must remain locked before puzzle completion.
    assert investigate(
        runtime,
        "inspect-e17-a",
    ).status_code == 403

    wrong = submit(runtime, ["ROW-001"])

    assert wrong.status_code == 200
    assert wrong.json()["accepted"] is False

    assert investigate(
        runtime,
        "inspect-e17-a",
    ).status_code == 403

    assert get_state(runtime) == before

    correct = submit(
        runtime,
        ["ROW-002", "ROW-003"],
    )

    assert correct.status_code == 200, correct.text
    assert correct.json()["completed"] is True

    assert PUZZLE_FLAG in get_state(runtime).flags
    assert INFERENCE_FLAG in get_state(runtime).flags

    collect_direct(
        runtime,
        "inspect-e17-a",
        "E17",
    )


def play_ch03_puzzle(runtime):

    from test_day9_investigation_progression import (
        investigate,
    )

    _, client, _, sid, _ = runtime

    collect_action(
        runtime,
        "inspect-e21-a",
        "E21",
    )

    collect_action(
        runtime,
        "inspect-sensor-record",
        "E23",
    )

    collect_direct(
        runtime,
        "inspect-e24-a",
        "E24",
    )

    collect_action(
        runtime,
        "inspect-emergency-door-record",
        "E25",
    )

    collect_direct(
        runtime,
        "inspect-e26-a",
        "E26",
    )

    before = get_state(runtime)

    # E26 alone must not unlock E27.
    assert investigate(
        runtime,
        "inspect-e27-a",
    ).status_code == 403

    assert get_state(runtime) == before

    inference = client.post(
        f"/api/games/{sid}/inferences",
        json={
            "expectedRevision": before.revision,
            "evidenceIds": ["E20", "E26"],
        },
    )

    assert inference.status_code == 200, inference.text
    assert inference.json()["accepted"] is True

    assert (
        "INF_POST_EVENT_DELETE"
        in get_state(runtime).flags
    )

    assert client.post(
        f"/api/games/{sid}/characters/C06/select"
    ).status_code == 200

    collect_direct(
        runtime,
        "inspect-e28-a",
        "E28",
    )


@pytest.mark.parametrize(
    "first,second",
    [
        ("CH02", "CH03"),
        ("CH03", "CH02"),
    ],
)
@pytest.mark.parametrize("approved_puzzle", ["v9.9.9", "v0.20.0", "v0.21.0"], indirect=True)
def test_puzzle_to_ch04(
    full_puzzle_runtime,
    first,
    second,
):

    from test_day9_investigation_progression import (
        investigate,
        assert_game_consistency,
    )

    runtime = full_puzzle_runtime

    app, client, repository, sid, _ = runtime

    prepare_branches(runtime)

    for chapter in (first, second):

        response = advance(runtime, chapter)

        assert response.status_code == 200, response.text

        if chapter == "CH02":

            play_ch02_puzzle(runtime)

        else:

            play_ch03_puzzle(runtime)

            if "E17" not in get_state(runtime).evidence:

                before = get_state(runtime)

                assert investigate(
                    runtime,
                    "inspect-e27-a",
                ).status_code == 403

                assert get_state(runtime) == before

    if get_state(runtime).current_chapter != "CH03":

        assert advance(
            runtime,
            "CH03",
        ).status_code == 200

    before = get_state(runtime)

    # E27 is still required for CH04.
    assert advance(
        runtime,
        "CH04",
    ).status_code == 409

    assert get_state(runtime) == before

    collect_direct(
        runtime,
        "inspect-e27-a",
        "E27",
    )

    response = advance(runtime, "CH04")

    assert response.status_code == 200, response.text

    collect_direct(
        runtime,
        "inspect-e29-a",
        "E29",
    )

    final = get_state(runtime)

    assert final.current_chapter == "CH04"

    assert set(final.unlocked_chapters) == {
        "CH00", "CH01", "CH02", "CH03", "CH04",
    }

    assert set(final.evidence) == {
        "E11", "E12", "E13", "E17",
        "E19", "E20", "E21", "E23",
        "E24", "E25", "E26", "E27",
        "E28", "E29",
    }

    assert {
        PUZZLE_FLAG,
        INFERENCE_FLAG,
        "ACT_AUDIT_LOG_ACCESS_VERIFIED",
        "INF_POST_EVENT_DELETE",
        "ACT_ACCOUNTING_VERSIONS_COMPARED",
    }.issubset(final.flags)

    rules = app.state.dialogue_resources.evidence_rules

    assert final.score == sum(
        rules[eid].score
        for eid in final.evidence
    )

    assert_game_consistency(runtime)

    # Reconnect with the same owner cookie.
    with TestClient(app) as resumed:

        resumed.cookies.update(client.cookies)

        response = resumed.get(
            f"/api/games/{sid}"
        )

        assert response.status_code == 200

        data = response.json()

        assert data["currentChapter"] == "CH04"
        assert data["revision"] == final.revision
        assert data["collection"]["score"] == final.score

        response = resumed.get(
            f"/api/games/{sid}/evidence"
        )

        assert response.status_code == 200

        assert {
            item["evidenceId"]
            for item in response.json()["items"]
        } == set(final.evidence)

    assert repository.load_state(sid) == final
