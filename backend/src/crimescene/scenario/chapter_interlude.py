from types import MappingProxyType

from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)


INTERLUDE_ROUTES = MappingProxyType({
    ("CH00", "CH01"): "EP01",
    ("CH01", "CH02"): "EP02",
    ("CH01", "CH03"): "EP03",
    ("CH02", "CH03"): "EP04",
    ("CH03", "CH02"): "EP05",
    ("CH02", "CH04"): "EP06",
    ("CH03", "CH04"): "EP07",
})


def select_chapter_interlude(
    before: GameState,
    after: GameState,
) -> str | None:
    """Select a candidate from a verified first-entry transition."""

    if not isinstance(before, GameState):
        raise TypeError("GameState required")

    if not isinstance(after, GameState):
        raise TypeError("GameState required")

    if (
        before.case_id != "CASE-001"
        or after.case_id != before.case_id
        or before.session_id != after.session_id
        or before.content_version != "case001_1120"
        or after.content_version != before.content_version
        or before.phase != GamePhase.INVESTIGATION
        or after.phase != GamePhase.INVESTIGATION
        or before.outcome not in (None, "ONGOING")
        or after.outcome != before.outcome
        or after.revision != before.revision + 1
    ):
        return None

    source = before.current_chapter
    target = after.current_chapter

    # Revisits must not automatically replay interludes.
    if target in before.unlocked_chapters:
        return None

    if source not in before.unlocked_chapters:
        return None

    if after.unlocked_chapters != [
        *before.unlocked_chapters,
        target,
    ]:
        return None

    if target == "CH04" and not {
        "CH02", "CH03"
    }.issubset(before.unlocked_chapters):
        return None

    return INTERLUDE_ROUTES.get((source, target))

# Reserved identifiers are separate from the evidence-based story namespace.
INTERLUDE_SCENE_RANGES = MappingProxyType({
    'EP01': (201, 203), 'EP02': (204, 206), 'EP03': (207, 209),
    'EP04': (210, 213), 'EP05': (214, 217), 'EP06': (218, 221),
    'EP07': (222, 225),
})


def interlude_story_ids(episode: str) -> tuple[str, ...]:
    start, end = INTERLUDE_SCENE_RANGES[episode]
    return tuple(f'STORY_{number:03d}' for number in range(start, end + 1))


def interlude_scene_contract(story_id: str):
    """Return episode, event key, target chapter, and server-owned route flag."""
    for (_, target), episode in INTERLUDE_ROUTES.items():
        if story_id in interlude_story_ids(episode):
            return episode, f'EVT-{target}-{story_id[-3:]}', target, f'ACT_CHAPTER_INTERLUDE_{episode}'
    return None
