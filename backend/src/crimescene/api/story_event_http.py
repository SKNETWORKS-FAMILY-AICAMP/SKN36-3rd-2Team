"""Owner-scoped HTTP endpoints for approved story events."""

import re
from collections.abc import Callable, Mapping

from fastapi import APIRouter, Cookie, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from crimescene.api.django_content_client import (
    ContentServiceError,
    ContentServiceNotFoundError,
)
from crimescene.api.story_event_delivery_gate import StoryEventBinding
from crimescene.api.story_event_delivery_service import (
    acknowledge_story_event_atomic,
    get_pending_story_event,
)
from crimescene.api.story_event_image_service import (
    IMAGE_HEADERS,
    resolve_story_event_image,
)
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository

from fastapi.responses import JSONResponse, Response
from crimescene.api.story_event_image_service import (
    read_verified_story_image,
)

from crimescene.api.story_event_conditions import (
    StoryEventConditions,
    matches_story_event_prerequisites,
)
from crimescene.api.story_event_delivery_gate import (
    select_approved_queued_story_event,
)
from crimescene.api.story_event_image_service import SUPPORTED_STORIES


EVENT_KEY_PATTERN = re.compile(r"EVT-CH0[0-4]-[0-9]{3}")

LoadOwnedRequest = Callable[
    [str, Request, str | None],
    GameState,
]


class PendingStoryEventResponse(BaseModel):
    eventKey: str
    chapter: str
    title: str
    text: str
    hasImage: bool | None = None


class PendingStoryEventsResponse(BaseModel):
    items: list[PendingStoryEventResponse]


class StoryEventAckResponse(BaseModel):
    eventKey: str
    acknowledged: bool
    created: bool
    revision: int


def create_story_event_router(
    *,
    repository: SQLiteCase001Repository,
    load_owned_request: LoadOwnedRequest,
) -> APIRouter:
    """Attach routes without weakening existing session ownership."""

    router = APIRouter()

    def require_binding(
        request: Request,
        event_key: str,
    ) -> StoryEventBinding:
        if not EVENT_KEY_PATTERN.fullmatch(event_key):
            raise HTTPException(status_code=404, detail="Event not found")

        # No bindings are enabled by default.
        bindings = getattr(
            request.app.state,
            "story_event_bindings",
            None,
        )

        if not isinstance(bindings, Mapping):
            raise HTTPException(status_code=404, detail="Event not found")

        binding = bindings.get(event_key)

        if not isinstance(binding, StoryEventBinding) or binding.event_key != event_key:
            raise HTTPException(status_code=404, detail="Event not found")

        return binding

    def approved_fetcher(request: Request):
        client = getattr(
            request.app.state,
            "django_content_client",
            None,
        )

        if client is None or not callable(
            getattr(client, "get_approved_story_event", None)
        ):
            raise HTTPException(
                status_code=503,
                detail="Content service unavailable",
            )

        def fetch(event_key: str):
            return client.get_approved_story_event(
                "CASE-001",
                event_key,
            )

        return fetch

    @router.get(
        "/api/games/{session_id}/story-events/pending",
        response_model=PendingStoryEventsResponse,
        response_model_exclude_none=True,
    )
    def list_pending_story_events(
        session_id: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ) -> PendingStoryEventsResponse:
        """List only approved, queued, unacknowledged events."""

        state = load_owned_request(
            session_id,
            request,
            case001_owner,
        )

        bindings = getattr(
            request.app.state,
            "story_event_bindings",
            None,
        )

        # No approved runtime registry: expose nothing.
        if bindings is None:
            return PendingStoryEventsResponse(items=[])

        if not isinstance(bindings, Mapping) or len(bindings) > 100:
            raise HTTPException(
                status_code=503,
                detail="Story event configuration unavailable",
            )

        verified_bindings = []

        for event_key, binding in bindings.items():
            if (
                not isinstance(event_key, str)
                or not EVENT_KEY_PATTERN.fullmatch(event_key)
                or not isinstance(binding, StoryEventBinding)
                or binding.event_key != event_key
            ):
                raise HTTPException(
                    status_code=503,
                    detail="Story event configuration unavailable",
                )

            verified_bindings.append(binding)

        if not verified_bindings:
            return PendingStoryEventsResponse(items=[])

        fetch = approved_fetcher(request)
        items = []

        # The queue is the authoritative acquisition order. Numeric event keys
        # alone would reverse EP03/EP05 on the present-first route.
        from crimescene.scenario.chapter_interlude import interlude_scene_contract

        queue_order = {sid: index for index, sid in enumerate(state.queued_story_events)}

        def pending_order(binding):
            if interlude_scene_contract(binding.source_story_id) is not None:
                return (0, queue_order.get(binding.source_story_id, len(queue_order)), binding.event_key)
            return (1, 0, binding.event_key)

        try:
            for binding in sorted(verified_bindings, key=pending_order):
                try:
                    event = get_pending_story_event(
                        repository,
                        session_id,
                        binding,
                        fetch,
                    )
                except ContentServiceNotFoundError:
                    # Unpublished or unapproved content remains hidden.
                    continue

                if event is None:
                    continue

                items.append(
                    PendingStoryEventResponse(
                        eventKey=event.event_key,
                        chapter=event.chapter,
                        title=event.title,
                        text=event.text,
                        hasImage=(
                            True
                            if resolve_story_event_image(binding)
                            else None
                        ),
                    )
                )

        except ContentServiceError:
            # Never return a partial list if Django fails midway.
            raise HTTPException(
                status_code=503,
                detail="Content service unavailable",
            ) from None
        except ValueError:
            raise HTTPException(
                status_code=409,
                detail="Game state changed",
            ) from None

        latest = load_owned_request(
            session_id,
            request,
            case001_owner,
        )

        if latest != state:
            raise HTTPException(
                status_code=409,
                detail="Game state changed",
            )

        return PendingStoryEventsResponse(items=items)


    def resolve_history_event(
        state,
        binding,
        request,
    ):
        """Read acknowledged optional stories without changing state."""

        sid = binding.source_story_id

        if (
            sid not in SUPPORTED_STORIES
            or sid in {"STORY_026", "STORY_030"}
            or state.case_id != "CASE-001"
            or state.content_version != "case001_1120"
            or sid not in state.queued_story_events
            or sid not in state.acknowledged_story_events
            or binding.chapter not in state.unlocked_chapters
        ):
            return None

        rules = getattr(
            request.app.state,
            "story_event_conditions",
            None,
        )

        if not isinstance(rules, Mapping):
            return None

        rule = rules.get(sid)

        if (
            not isinstance(rule, StoryEventConditions)
            or rule.story_id != sid
            or rule.chapter != binding.chapter
            or (rule.all_evidence | rule.any_evidence)
                & {"E07", "E26", "E30"}
        ):
            return None

        # Read-only chapter context for historical disclosure.
        # Never persist this temporary state.
        historical = state.model_copy(
            update={"current_chapter": binding.chapter}
        )

        if not matches_story_event_prerequisites(
            rule,
            historical,
        ):
            return None

        try:
            approved = approved_fetcher(request)(
                binding.event_key
            )
        except ContentServiceNotFoundError:
            return None
        except ContentServiceError:
            raise HTTPException(
                status_code=503,
                detail="Content service unavailable",
                headers=IMAGE_HEADERS,
            ) from None

        from crimescene.scenario.chapter_interlude import interlude_scene_contract
        trigger = ("CHAPTER_STARTED" if interlude_scene_contract(sid) is not None
                   else "EVIDENCE_COLLECTED")
        if (
            approved.trigger_type != trigger
            or set(approved.required_evidence_ids)
                != set(rule.all_evidence)
        ):
            return None

        return select_approved_queued_story_event(
            state=historical,
            binding=binding,
            approved_event=approved,
        )

    @router.get(
        "/api/games/{session_id}/story-events/history",
        response_model=PendingStoryEventsResponse,
    )
    def list_story_history(
        session_id: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ):
        state = load_owned_request(
            session_id,
            request,
            case001_owner,
        )

        bindings = getattr(
            request.app.state,
            "story_event_bindings",
            None,
        )

        if bindings is None:
            bindings = {}

        if not isinstance(bindings, Mapping) or len(bindings) > 100:
            raise HTTPException(
                status_code=503,
                detail="Story event configuration unavailable",
                headers=IMAGE_HEADERS,
            )

        by_story = {}

        for key, binding in bindings.items():
            if (
                not isinstance(binding, StoryEventBinding)
                or binding.event_key != key
                or binding.source_story_id in by_story
            ):
                raise HTTPException(
                    status_code=503,
                    detail="Invalid story configuration",
                    headers=IMAGE_HEADERS,
                )

            by_story[binding.source_story_id] = binding

        items = []

        # Preserve the original reading order.
        for sid in state.acknowledged_story_events:
            binding = by_story.get(sid)

            if binding is None:
                continue

            event = resolve_history_event(
                state,
                binding,
                request,
            )

            if event is None:
                continue

            items.append(
                PendingStoryEventResponse(
                    eventKey=event.event_key,
                    chapter=event.chapter,
                    title=event.title,
                    text=event.text,
                    hasImage=(
                        True
                        if resolve_story_event_image(binding)
                        else None
                    ),
                )
            )

        if load_owned_request(
            session_id,
            request,
            case001_owner,
        ) != state:
            raise HTTPException(
                status_code=409,
                detail="Game state changed",
                headers=IMAGE_HEADERS,
            )

        return JSONResponse(
            content=PendingStoryEventsResponse(
                items=items
            ).model_dump(
                mode="json",
                exclude_none=True,
            ),
            headers=IMAGE_HEADERS,
        )

    @router.get(
        "/api/games/{session_id}/story-events/history/{event_key}/image",
        response_class=FileResponse,
    )
    def get_story_history_image(
        session_id: str,
        event_key: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ):
        try:
            state = load_owned_request(
                session_id,
                request,
                case001_owner,
            )

            binding = require_binding(request, event_key)

            event = resolve_history_event(
                state,
                binding,
                request,
            )

            if event is None:
                raise HTTPException(
                    status_code=404,
                    detail="Event not found",
                )

            path = resolve_story_event_image(binding)

            if path is None:
                raise HTTPException(
                    status_code=404,
                    detail="Story image unavailable",
                )

            if load_owned_request(
                session_id,
                request,
                case001_owner,
            ) != state:
                raise HTTPException(
                    status_code=409,
                    detail="Game state changed",
                )

            data = read_verified_story_image(path, binding)

            if data is None:
                raise HTTPException(
                    status_code=404,
                    detail="Story image unavailable",
                )

            return Response(
                content=data,
                media_type="image/webp",
                headers=IMAGE_HEADERS,
            )

        except HTTPException as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.detail,
                headers={
                    **(exc.headers or {}),
                    **IMAGE_HEADERS,
                },
            ) from None

    @router.get(
        "/api/games/{session_id}/story-events/{event_key}",
        response_model=PendingStoryEventResponse,
        response_model_exclude_none=True,
    )
    def get_story_event(
        session_id: str,
        event_key: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ) -> PendingStoryEventResponse:
        # Ownership must be checked before looking up event metadata.
        load_owned_request(session_id, request, case001_owner)

        binding = require_binding(request, event_key)
        fetch = approved_fetcher(request)

        try:
            event = get_pending_story_event(
                repository,
                session_id,
                binding,
                fetch,
            )
        except ContentServiceNotFoundError:
            raise HTTPException(
                status_code=404,
                detail="Event not found",
            ) from None

        except ContentServiceError:
            raise HTTPException(
                status_code=503,
                detail="Content service unavailable",
            ) from None

        except ValueError:
            raise HTTPException(
                status_code=409,
                detail="Game state changed",
            ) from None

        if event is None:
            raise HTTPException(
                status_code=404,
                detail="Event not found",
            )

        return PendingStoryEventResponse(
            eventKey=event.event_key,
            chapter=event.chapter,
            title=event.title,
            text=event.text,
            hasImage=(
                True
                if resolve_story_event_image(binding)
                else None
            ),
        )

    @router.get(
        "/api/games/{session_id}/story-events/{event_key}/image",
        response_class=FileResponse,
    )
    def get_story_event_image(
        session_id: str,
        event_key: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ):
        try:
            # Reuse ownership, approval and disclosure checks.
            get_story_event(
                session_id,
                event_key,
                request,
                case001_owner,
            )

            binding = require_binding(request, event_key)
            path = resolve_story_event_image(binding)

            if path is None:
                raise HTTPException(
                    status_code=404,
                    detail="Story image unavailable",
                )

            data = read_verified_story_image(path, binding)

            if data is None:
                raise HTTPException(
                    status_code=404,
                    detail="Story image unavailable",
                )

            return Response(
                content=data,
                media_type="image/webp",
                headers=IMAGE_HEADERS,
            )

        except HTTPException as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.detail,
                headers={
                    **(exc.headers or {}),
                    **IMAGE_HEADERS,
                },
            ) from None

    @router.post(
        "/api/games/{session_id}/story-events/{event_key}/ack",
        response_model=StoryEventAckResponse,
    )
    def acknowledge_story_event(
        session_id: str,
        event_key: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ) -> StoryEventAckResponse:
        load_owned_request(session_id, request, case001_owner)

        binding = require_binding(request, event_key)
        fetch = approved_fetcher(request)

        try:
            result = acknowledge_story_event_atomic(
                repository,
                session_id,
                binding,
                fetch,
            )
        except (ContentServiceNotFoundError, PermissionError):
            raise HTTPException(
                status_code=404,
                detail="Event not found",
            ) from None
        except ContentServiceError:
            raise HTTPException(
                status_code=503,
                detail="Content service unavailable",
            ) from None
        except ValueError:
            raise HTTPException(
                status_code=409,
                detail="Game state changed",
            ) from None

        return StoryEventAckResponse(
            eventKey=event_key,
            acknowledged=True,
            created=result.created,
            revision=result.state.revision,
        )

    return router
