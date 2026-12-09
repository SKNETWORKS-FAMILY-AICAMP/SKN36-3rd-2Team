"""Validate approved Django story content against player state."""

import hashlib
import json
import re
from dataclasses import dataclass

from crimescene.api.django_content_client import ApprovedStoryEvent
from crimescene.api.story_event_gate import select_releasable_story_event
from crimescene.scenario.schemas.game_state import GamePhase, GameState

STORY_PATTERN = re.compile(r"STORY_[0-9]{3}")
EVENT_PATTERN = re.compile(r"EVT-CH0[0-4]-[0-9]{3}")
CHAPTER_PATTERN = re.compile(r"CH0[0-4]")


@dataclass(frozen=True)
class StoryEventBinding:
    """Explicit, trusted mapping approved by the backend."""

    source_story_id: str
    event_key: str
    chapter: str
    payload_sha256: str | None = None
    image_sha256: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.source_story_id, str) or not STORY_PATTERN.fullmatch(
            self.source_story_id
        ):
            raise ValueError("Invalid source story ID")

        if not isinstance(self.chapter, str) or not CHAPTER_PATTERN.fullmatch(
            self.chapter
        ):
            raise ValueError("Invalid chapter")

        if (
            not isinstance(self.event_key, str)
            or not EVENT_PATTERN.fullmatch(self.event_key)
            or not self.event_key.startswith(f"EVT-{self.chapter}-")
        ):
            raise ValueError("Event key and chapter mismatch")

        if self.source_story_id == "STORY_030":
            raise ValueError("Deep-ending event requires a separate gate")


def story_event_payload_sha256(event: ApprovedStoryEvent) -> str:
    if not isinstance(event, ApprovedStoryEvent):
        raise TypeError("ApprovedStoryEvent required")

    payload = json.dumps(
        event.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )

    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def select_approved_queued_story_event(
    *,
    state: GameState,
    binding: StoryEventBinding,
    approved_event: ApprovedStoryEvent,
) -> ApprovedStoryEvent | None:
    """Return content only after all player-state checks pass.

    approved_event must originate from the trusted Django content client.
    Do not construct it from user-supplied request data.
    """

    if not isinstance(state, GameState):
        raise TypeError("GameState required")

    if not isinstance(binding, StoryEventBinding):
        raise TypeError("StoryEventBinding required")

    if not isinstance(approved_event, ApprovedStoryEvent):
        raise TypeError("ApprovedStoryEvent required")

    if binding.source_story_id == "STORY_026":
        from crimescene.api.story_event_conditions import (
            StoryEventConditions,
            matches_story_event_prerequisites,
        )

        conditions = StoryEventConditions(
            story_id="STORY_026",
            chapter="CH03",
            all_evidence=frozenset({"E20", "E26"}),
            required_flags=frozenset({
                "ACT_AUDIT_LOG_ACCESS_VERIFIED",
                "INF_POST_EVENT_DELETE",
            }),
        )

        if (
            binding.chapter != "CH03"
            or set(approved_event.required_evidence_ids) != {"E20", "E26"}
            or binding.payload_sha256 != story_event_payload_sha256(
                approved_event
            )
            or not matches_story_event_prerequisites(
                conditions,
                state,
            )
        ):
            return None

    if state.case_id != "CASE-001":
        return None

    if state.phase != GamePhase.INVESTIGATION:
        return None

    if state.outcome is not None:
        return None

    if binding.source_story_id not in state.queued_story_events:
        return None

    from crimescene.scenario.chapter_interlude import interlude_scene_contract

    # An earned interlude may remain unread when the player changes chapters.
    # Evidence stories keep the original current-chapter restriction.
    interlude = interlude_scene_contract(binding.source_story_id)
    if (
        binding.chapter not in state.unlocked_chapters
        or (interlude is None and binding.chapter != state.current_chapter)
    ):
        return None

    if (
        approved_event.event_key != binding.event_key
        or approved_event.chapter != binding.chapter
    ):
        return None

    from crimescene.api.story_event_conditions import (
        MICRO_STORY_EVIDENCE,
        PROTECTED_MICRO_EVIDENCE,
    )

    micro_evidence = MICRO_STORY_EVIDENCE.get(binding.source_story_id)

    if micro_evidence is not None:
        if (
            state.content_version != "case001_1120"
            or micro_evidence in PROTECTED_MICRO_EVIDENCE
            or set(approved_event.required_evidence_ids) != {micro_evidence}
        ):
            return None

    # Prevent content changes outside the approved release.
    if (
        binding.payload_sha256 is not None
        and binding.payload_sha256
            != story_event_payload_sha256(approved_event)
    ):
        return None

    from crimescene.scenario.chapter_interlude import interlude_story_ids

    if interlude is not None:
        episode, key, chapter, flag = interlude
        if (state.content_version != "case001_1120"
            or binding.event_key != key or binding.chapter != chapter
            or approved_event.trigger_type != "CHAPTER_STARTED"
            or approved_event.required_evidence_ids
            or flag not in state.flags
            or not set(interlude_story_ids(episode)).issubset(state.queued_story_events)
            or not isinstance(binding.payload_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", binding.payload_sha256)
            or not isinstance(binding.image_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", binding.image_sha256)):
            return None
        return approved_event

    # Reuse the existing server-side evidence and chapter policy.
    if not select_releasable_story_event(approved_event, state):
        return None

    return approved_event
