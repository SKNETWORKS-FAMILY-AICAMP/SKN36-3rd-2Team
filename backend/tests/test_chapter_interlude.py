import pytest

from crimescene.scenario.chapter_interlude import (
    INTERLUDE_ROUTES,
    select_chapter_interlude,
)
from crimescene.scenario.chapter_progress import (
    ChapterUnlockRule,
    advance_chapter,
    advance_chapter_atomic,
)
from crimescene.scenario.game_progress import create_initial_state
from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)
from crimescene.trigger.atomic_dialogue import (
    SQLiteCase001Repository,
)


ROUTES = [
    ("CH00", "CH01", ["CH00"], "EP01"),
    ("CH01", "CH02", ["CH00", "CH01"], "EP02"),
    ("CH01", "CH03", ["CH00", "CH01"], "EP03"),
    (
        "CH02", "CH03",
        ["CH00", "CH01", "CH02"], "EP04",
    ),
    (
        "CH03", "CH02",
        ["CH00", "CH01", "CH03"], "EP05",
    ),
    (
        "CH02", "CH04",
        ["CH00", "CH01", "CH03", "CH02"], "EP06",
    ),
    (
        "CH03", "CH04",
        ["CH00", "CH01", "CH02", "CH03"], "EP07",
    ),
]


def make_state(
    chapter,
    unlocked,
    version="case001_1120",
):
    state = create_initial_state(
        "interlude-test-session",
        content_version=version,
    )

    return GameState.model_validate({
        **state.model_dump(),
        "phase": GamePhase.INVESTIGATION,
        "current_chapter": chapter,
        "unlocked_chapters": unlocked,
        "unlocked_characters": ["C01"],
        "flags": ["TEST_TRANSITION_ALLOWED"],
    })


def rule(target):
    return ChapterUnlockRule(
        target_chapter=target,
        required_flags=frozenset({
            "TEST_TRANSITION_ALLOWED",
        }),
    )


def make_repository(tmp_path, state):
    repo = SQLiteCase001Repository(
        tmp_path / "interlude.sqlite3"
    )

    repo.save_selection(
        state.session_id,
        "C01",
        state.revision,
    )
    repo.register_state(state)

    return repo


def test_route_coverage():
    assert len(INTERLUDE_ROUTES) == 7
    assert len(set(INTERLUDE_ROUTES.values())) == 7


@pytest.mark.parametrize(
    "source,target,unlocked,episode", ROUTES
)
def test_all_first_entry_routes(
    source, target, unlocked, episode
):
    before = make_state(source, unlocked)

    after = advance_chapter(
        before, rule=rule(target)
    )

    assert select_chapter_interlude(
        before, after
    ) == episode

    assert before.current_chapter == source
    assert after.current_chapter == target


@pytest.mark.parametrize(
    "source,target",
    [
        ("CH02", "CH03"),
        ("CH03", "CH02"),
    ],
)
def test_revisit_does_not_replay(source, target):
    before = make_state(
        source,
        ["CH00", "CH01", "CH02", "CH03"],
    )

    after = advance_chapter(
        before, rule=rule(target)
    )

    assert select_chapter_interlude(
        before, after
    ) is None


def test_legacy_not_affected():
    before = make_state(
        "CH01",
        ["CH00", "CH01"],
        version="case001_v7_1",
    )

    after = advance_chapter(
        before, rule=rule("CH02")
    )

    assert select_chapter_interlude(
        before, after
    ) is None


def test_cross_session_denied():
    before = make_state(
        "CH01", ["CH00", "CH01"]
    )

    after = advance_chapter(
        before, rule=rule("CH02")
    ).model_copy(
        update={"session_id": "another-session"}
    )

    assert select_chapter_interlude(
        before, after
    ) is None


def test_stale_revision_denied():
    before = make_state(
        "CH01", ["CH00", "CH01"]
    )

    after = advance_chapter(
        before, rule=rule("CH02")
    ).model_copy(
        update={"revision": before.revision}
    )

    assert select_chapter_interlude(
        before, after
    ) is None


def test_same_state_does_not_trigger():
    state = make_state(
        "CH01", ["CH00", "CH01"]
    )

    assert select_chapter_interlude(
        state, state
    ) is None


@pytest.mark.parametrize(
    "source,target,unlocked,episode", ROUTES
)
def test_atomic_transition_hook(
    tmp_path, source, target, unlocked, episode
):
    before = make_state(source, unlocked)
    repo = make_repository(tmp_path, before)
    calls = []

    def stage(old, new, selected):
        assert repo.load_state(old.session_id) == old
        calls.append(selected)
        return new

    after = advance_chapter_atomic(
        repo,
        before.session_id,
        rule=rule(target),
        expected_revision=before.revision,
        stage_interlude=stage,
    )

    assert calls == [episode]
    assert after.revision == before.revision + 1
    assert repo.load_state(before.session_id) == after


def test_denied_transition_never_calls_hook(tmp_path):
    before = make_state(
        "CH01", ["CH00", "CH01"]
    )

    repo = make_repository(tmp_path, before)

    def stage(*args):
        pytest.fail("Denied transition called hook")

    with pytest.raises(PermissionError):
        advance_chapter_atomic(
            repo,
            before.session_id,
            rule=rule("CH04"),
            expected_revision=before.revision,
            stage_interlude=stage,
        )

    assert repo.load_state(before.session_id) == before


def test_hook_failure_prevents_commit(tmp_path):
    before = make_state(
        "CH01", ["CH00", "CH01"]
    )

    repo = make_repository(tmp_path, before)

    def stage(*args):
        raise RuntimeError("Synthetic staging failure")

    with pytest.raises(RuntimeError):
        advance_chapter_atomic(
            repo,
            before.session_id,
            rule=rule("CH02"),
            expected_revision=before.revision,
            stage_interlude=stage,
        )

    assert repo.load_state(before.session_id) == before


def test_hook_is_optional(tmp_path):
    before = make_state(
        "CH01", ["CH00", "CH01"]
    )

    repo = make_repository(tmp_path, before)

    after = advance_chapter_atomic(
        repo,
        before.session_id,
        rule=rule("CH02"),
        expected_revision=before.revision,
    )

    assert after.current_chapter == "CH02"
    assert after.queued_story_events == before.queued_story_events
