"""Issue #165 - reconstruction and give-up endpoints."""

from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, Cookie, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from crimescene.api.django_content_client import ContentServiceError
from crimescene.scenario.expanded_ending import (
    FINAL_FLAG,
    ExpandedCaseTruth,
    acquired_ids,
    verify_reconstruction,
)
from crimescene.scenario.game_progress import (
    EXPANDED_EVIDENCE_IDS,
    meets_accusation_requirements,
)
from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


class RevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    expectedRevision: int = Field(ge=0)


class ReconstructionRequest(RevisionRequest):
    selections: dict[str, list[str]] = Field(
        min_length=3,
        max_length=4,
    )


class ReconstructionResponse(BaseModel):
    accepted: bool
    created: bool
    revision: int
    status: Literal["accepted", "already_known", "needs_review"] = "needs_review"
    meaning: str = "선택한 근거를 다시 검토해 주세요."


class GiveUpResponse(BaseModel):
    ending: str
    revision: int


def create_expanded_ending_router(
    *,
    repository: SQLiteCase001Repository,
    load_owned_request: Callable,
    stage_events: Callable[[GameState], GameState],
) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/games/{session_id}/reconstruction",
        response_model=ReconstructionResponse,
    )
    def reconstruct(
        session_id: str,
        body: ReconstructionRequest,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ) -> ReconstructionResponse:
        state = load_owned_request(
            session_id, request, case001_owner
        )

        if state.revision != body.expectedRevision:
            raise HTTPException(409, "Game state changed")

        truth = getattr(
            request.app.state,
            "case_truth",
            None,
        )

        if not isinstance(truth, ExpandedCaseTruth):
            raise HTTPException(503, "Reconstruction unavailable")

        if FINAL_FLAG in state.flags:
            # 완료된 세션은 공개 기록을 읽을 수만 있고, 재구성 POST는
            # 기존 종료 세션 보호 정책에 따라 다시 허용하지 않는다.
            if (
                state.phase != GamePhase.INVESTIGATION
                or state.outcome not in (None, "ONGOING")
            ):
                raise HTTPException(403, "Reconstruction denied")
            return ReconstructionResponse(
                accepted=True,
                created=False,
                revision=state.revision,
                status="already_known",
                meaning="사건 재구성이 이미 수사 기록에 반영되어 있습니다.",
            )

        try:
            updated = verify_reconstruction(
                state,
                selections=body.selections,
                truth=truth,
            )

        except PermissionError:
            raise HTTPException(403, "Reconstruction denied") from None

        except (ValueError, TypeError):
            raise HTTPException(422, "Invalid reconstruction") from None

        created = updated != state

        try:
            if created:
                updated = repository.commit_state(
                    expected_state=state,
                    updated_state=stage_events(updated),
                )

            elif repository.load_state(session_id) != state:
                raise ValueError("Game state changed")

        except ContentServiceError:
            raise HTTPException(503, "Story unavailable") from None

        except ValueError:
            raise HTTPException(409, "Game state changed") from None

        accepted = FINAL_FLAG in updated.flags

        review_meaning = "전체 근거의 연결성을 다시 확인해 주세요."

        if not accepted and truth.proof_policy == "four_axes_v2":
            labels = {
                "motive": "동기",
                "access": "접근",
                "timeline": "시간",
                "coverup": "은폐",
            }

            rules = {
                rule.axis: rule
                for rule in truth.proof_axes
            }

            guidance = []

            for axis, label in labels.items():
                sizes = sorted({
                    len(option)
                    for option in rules[axis].evidence_options
                })

                size_text = "~".join(map(str, sizes))
                guidance.append(f"{label} {size_text}개")

            review_labels = []
            acquired = acquired_ids(state)
            valid_feedback_input = (
                set(body.selections).issubset(rules)
                and all(
                    len(ids) in (2, 3)
                    and len(ids) == len(set(ids))
                    and set(ids).issubset(acquired)
                    for ids in body.selections.values()
                )
            )
            if valid_feedback_input:
                for axis, label in labels.items():
                    rule = rules[axis]
                    selected = frozenset(body.selections.get(axis, ()))
                    if (
                        selected not in {frozenset(option) for option in rule.evidence_options}
                        or not set(rule.required_flags).issubset(state.flags)
                    ):
                        review_labels.append(label)

            review_meaning = (
                "각 항목에 직접 관련된 핵심 증거만 선택해 주세요. "
                "정답 조합에 불필요한 증거를 추가하면 "
                "인정되지 않을 수 있습니다. "
                "항목별 제출 개수: "
                + " / ".join(guidance)
            )
            if review_labels:
                review_meaning = (
                    "다시 확인할 항목: " + ", ".join(review_labels) + ". "
                    "선택한 증거 또는 선행 추론을 다시 확인해 주세요. "
                    + review_meaning
                )

        return ReconstructionResponse(
            accepted=accepted,
            created=created,
            revision=updated.revision,
            status="accepted" if accepted else "needs_review",
            meaning=(
                "사건 재구성이 수사 기록에 반영되었습니다."
                if accepted
                else review_meaning
            ),
        )

    @router.post(
        "/api/games/{session_id}/give-up",
        response_model=GiveUpResponse,
    )
    def give_up(
        session_id: str,
        body: RevisionRequest,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ) -> GiveUpResponse:
        state = load_owned_request(
            session_id, request, case001_owner
        )

        if (
            state.content_version != "case001_1120"
            or state.phase != GamePhase.INVESTIGATION
            or state.outcome not in (None, "ONGOING")
            or state.attempts_left <= 0
            or state.revision != body.expectedRevision
        ):
            raise HTTPException(409, "Give-up unavailable")

        resources = getattr(
            request.app.state,
            "dialogue_resources",
            None,
        )

        rules = getattr(resources, "evidence_rules", None)

        if not rules or set(rules) != EXPANDED_EVIDENCE_IDS:
            raise HTTPException(503, "Evidence engine unavailable")

        try:
            sufficient = meets_accusation_requirements(
                state, rules
            )

            if sufficient:
                raise HTTPException(
                    409, "Accusation requirements already met"
                )

            updated = GameState.model_validate({
                **state.model_dump(),
                "phase": GamePhase.FINISHED,
                "outcome": "FAILURE",
                "ending_code": "NO_EVIDENCE",
                "deep_eligible": False,
                "revision": state.revision + 1,
            })

            committed = repository.commit_state(
                expected_state=state,
                updated_state=updated,
            )

        except (TypeError, ValueError):
            raise HTTPException(409, "Game state changed") from None

        return GiveUpResponse(
            ending="NO_EVIDENCE",
            revision=committed.revision,
        )

    return router
