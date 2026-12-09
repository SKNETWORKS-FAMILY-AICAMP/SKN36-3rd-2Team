"""Owner-scoped timeline based on collected public evidence."""

import hashlib
from collections.abc import Mapping

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import BaseModel

from crimescene.api.django_content_client import (
    ContentServiceError,
    DjangoContentClient,
)
from crimescene.scenario.acquisition_policy import AcquisitionPolicy
from crimescene.api.public_evidence_projection import (
    public_evidence_records, public_timeline_points,
)


EXCLUDED_IDS = frozenset({
    "E07", "E26", "E27", "E29", "E30"
})

HEADERS = {"Cache-Control": "private, no-store"}


class TimelineItem(BaseModel):
    id: str
    occurredAt: str | None = None
    timeLabel: str | None = None
    # Source timestamp is not necessarily the actual event time.
    recordedAt: str | None = None
    clockTime: str | None = None
    timeKind: str | None = None
    title: str
    description: str
    chapterId: str | None = None
    sourceIds: list[str]
    discoveryOrder: int | None = None
    discoveredRevision: int | None = None


class TimelineResponse(BaseModel):
    revision: int
    contradictionMarkingAvailable: bool = False
    items: list[TimelineItem]


def create_timeline_router(*, repository, load_owned_request):
    router = APIRouter()

    @router.get(
        "/api/games/{session_id}/timeline",
        response_model=TimelineResponse,
    )
    def timeline(
        session_id: str,
        request: Request,
        response: Response,
        case001_owner: str | None = Cookie(default=None),
    ):
        state = load_owned_request(
            session_id, request, case001_owner
        )

        response.headers.update(HEADERS)

        if state.content_version != "case001_1120":
            return TimelineResponse(
                revision=state.revision, items=[]
            )

        acquired = {
            eid for eid, item in state.evidence.items()
            if item.stage in {"found", "resolved"}
        }

        candidates = acquired - EXCLUDED_IDS

        if not candidates:
            return TimelineResponse(
                revision=state.revision, items=[]
            )

        resources = getattr(
            request.app.state, "dialogue_resources", None
        )
        rules = getattr(resources, "evidence_rules", None)
        policies = getattr(
            request.app.state,
            "approved_acquisition_routes",
            None,
        )
        django = getattr(
            request.app.state, "django_content_client", None
        )

        if (
            not isinstance(rules, Mapping)
            or not isinstance(policies, Mapping)
            or not isinstance(django, DjangoContentClient)
        ):
            raise HTTPException(
                503, "타임라인 공개 정보를 확인할 수 없습니다.",
                headers=HEADERS,
            )

        history = {
            row["evidence_id"]: row
            for row in repository.load_timeline_discoveries(
                session_id
            )
        }

        items = []
        public_records = public_evidence_records(resources, policies, state)

        ordered = sorted(
            candidates,
            key=lambda eid: (
                eid not in history,
                history.get(eid, {}).get("discovery_order", 0),
                eid,
            ),
        )

        for eid in ordered:
            policy = policies.get(eid)
            rule = rules.get(eid)

            if (
                rule is None
                or not isinstance(policy, AcquisitionPolicy)
                or policy.evidence_id != eid
                or not any(
                    route.chapter in state.unlocked_chapters
                    for route in policy.routes
                )
            ):
                continue

            record = history.get(eid)

            if record is not None and (
                record["chapter"] not in state.unlocked_chapters
                or record["discovered_revision"] > state.revision
            ):
                continue

            try:
                approval = django.get_evidence_requirements(
                    state.case_id, eid
                )
            except (ContentServiceError, ValueError):
                raise HTTPException(
                    503, "타임라인 공개 정보를 확인할 수 없습니다.",
                    headers=HEADERS,
                ) from None

            if (
                approval.evidence_id != eid
                or not set(approval.prerequisites).issubset(acquired)
            ):
                continue

            item_id = hashlib.sha256(
                f"{session_id}:evidence:{eid}".encode("utf-8")
            ).hexdigest()

            items.append(TimelineItem(
                id=f"tl_{item_id}",
                title=rule.name,
                description="조사를 통해 확보한 증거입니다.",
                chapterId=record["chapter"] if record else None,
                sourceIds=[eid],
                discoveryOrder=(
                    record["discovery_order"] if record else None
                ),
                discoveredRevision=(
                    record["discovered_revision"] if record else None
                ),
            ))

            # Keep the existing discovery row/ID; append independently sourced
            # time rows only after all original Django and chapter gates pass.
            for point in public_timeline_points(eid, public_records.get(eid, ())):
                point_id = hashlib.sha256(
                    f"{session_id}:{eid}:{point.source_line}:{point.label}".encode("utf-8")
                ).hexdigest()
                items.append(TimelineItem(
                    id=f"tl_time_{point_id}",
                    occurredAt=point.occurred_at,
                    recordedAt=point.recorded_at,
                    clockTime=point.clock_time,
                    timeKind=point.kind,
                    timeLabel=point.label,
                    title=rule.name,
                    description=point.description,
                    chapterId=record["chapter"] if record else None,
                    sourceIds=[eid],
                    discoveryOrder=record["discovery_order"] if record else None,
                    discoveredRevision=record["discovered_revision"] if record else None,
                ))

        if repository.load_state(session_id) != state:
            raise HTTPException(
                409, "게임 상태가 변경되었습니다.",
                headers=HEADERS,
            )

        return TimelineResponse(
            revision=state.revision,
            items=items,
        )

    return router
