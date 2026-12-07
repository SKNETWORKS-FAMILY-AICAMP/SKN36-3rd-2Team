"""Owner-scoped, server-verified puzzle API."""

from collections.abc import Callable
from typing import Annotated

from fastapi import (
    APIRouter,
    Cookie,
    HTTPException,
    Request,
    Response,
)

from pydantic import BaseModel, ConfigDict, Field

from crimescene.api.django_content_client import (
    ContentServiceError,
)
from crimescene.api.expanded_puzzle_runtime import ApprovedPuzzleBinding

from crimescene.scenario.fund_gap_puzzle import (
    FundGapPuzzle,
    FundGapRow,
    PUZZLE_FLAG,
    INFERENCE_FLAG,
    REQUIRED_EVIDENCE,
)

from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)

from crimescene.trigger.atomic_dialogue import (
    SQLiteCase001Repository,
)


RowID = Annotated[
    str,
    Field(pattern=r"^[A-Za-z0-9_-]{1,40}$"),
]


class FundGapSubmitRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    expectedRevision: int = Field(ge=0)

    selectedRowIds: list[RowID] = Field(
        min_length=1,
        max_length=64,
    )


class FundGapResponse(BaseModel):

    puzzleId: str
    revision: int
    completed: bool
    rows: list[FundGapRow]
    requiredEvidenceIds: list[str]


class FundGapSubmitResponse(BaseModel):

    accepted: bool
    created: bool
    completed: bool
    revision: int


def create_puzzle_router(
    *,
    repository: SQLiteCase001Repository,
    load_owned_request: Callable,
    stage_events: Callable[[GameState], GameState],
) -> APIRouter:

    router = APIRouter()

    def require_puzzle(state, request):

        if (
            state.case_id != "CASE-001"
            or state.content_version != "case001_1120"
            or state.phase != GamePhase.INVESTIGATION
            or state.outcome not in (None, "ONGOING")
            or state.current_chapter != "CH02"
            or "CH02" not in state.unlocked_chapters
        ):
            raise HTTPException(
                403, "Puzzle unavailable"
            )

        collected = {
            eid
            for eid, item in state.evidence.items()
            if item.stage in {"found", "resolved"}
        }

        if not REQUIRED_EVIDENCE.issubset(collected):
            raise HTTPException(
                403, "Puzzle requirements not satisfied"
            )

        puzzle = getattr(
            request.app.state,
            "fund_gap_puzzle",
            None,
        )

        if not isinstance(puzzle, FundGapPuzzle):
            raise HTTPException(
                503, "Puzzle approval unavailable"
            )

        binding = getattr(request.app.state, "fund_gap_puzzle_binding", None)
        if (
            not isinstance(binding, ApprovedPuzzleBinding)
            or binding.puzzle is not puzzle
            or binding.component_version != puzzle.release_version
            or binding.release_version != getattr(
                request.app.state, "investigation_release_version", None,
            )
        ):
            raise HTTPException(
                503, "Puzzle release unavailable"
            )

        flags = {PUZZLE_FLAG, INFERENCE_FLAG}

        if (
            flags.intersection(state.flags)
            and not flags.issubset(state.flags)
        ):
            raise HTTPException(
                409, "Invalid puzzle completion state"
            )

        return puzzle

    @router.get(
        "/api/games/{session_id}/puzzles/fund-gap",
        response_model=FundGapResponse,
    )
    def get_puzzle(
        session_id: str,
        request: Request,
        response: Response,
        case001_owner: str | None = Cookie(default=None),
    ):

        state = load_owned_request(
            session_id,
            request,
            case001_owner,
        )

        puzzle = require_puzzle(state, request)

        if repository.load_state(session_id) != state:
            raise HTTPException(
                409, "Game state changed"
            )

        response.headers["Cache-Control"] = (
            "private, no-store"
        )

        return FundGapResponse(
            puzzleId="fund-gap",
            revision=state.revision,
            completed=PUZZLE_FLAG in state.flags,
            rows=list(puzzle.rows),
            requiredEvidenceIds=sorted(REQUIRED_EVIDENCE),
        )

    @router.post(
        "/api/games/{session_id}/puzzles/fund-gap/submit",
        response_model=FundGapSubmitResponse,
    )
    def submit(
        session_id: str,
        body: FundGapSubmitRequest,
        request: Request,
        response: Response,
        case001_owner: str | None = Cookie(default=None),
    ):

        state = load_owned_request(
            session_id,
            request,
            case001_owner,
        )

        if state.revision != body.expectedRevision:
            raise HTTPException(
                409, "Game state changed"
            )

        puzzle = require_puzzle(state, request)

        try:

            accepted = puzzle.verify(
                body.selectedRowIds
            )

        except ValueError:

            raise HTTPException(
                422, "Invalid puzzle selection"
            ) from None

        completed = PUZZLE_FLAG in state.flags
        created = accepted and not completed

        committed = state

        try:

            if created:

                updated = GameState.model_validate({
                    **state.model_dump(),
                    "revision": state.revision + 1,
                    "flags": sorted(
                        set(state.flags)
                        | {
                            PUZZLE_FLAG,
                            INFERENCE_FLAG,
                        }
                    ),
                })

                # 기존 승인된 스토리 이벤트만 처리.
                updated = stage_events(updated)

                committed = repository.commit_state(
                    expected_state=state,
                    updated_state=updated,
                )

            elif repository.load_state(session_id) != state:

                raise ValueError("Game state changed")

        except ContentServiceError:

            raise HTTPException(
                503, "Story approval unavailable"
            ) from None

        except ValueError:

            raise HTTPException(
                409, "Game state changed"
            ) from None

        response.headers["Cache-Control"] = (
            "private, no-store"
        )

        return FundGapSubmitResponse(
            accepted=accepted,
            created=created,
            completed=PUZZLE_FLAG in committed.flags,
            revision=committed.revision,
        )

    return router
