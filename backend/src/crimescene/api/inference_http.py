"""Issue #165 - owner-scoped objective and inference API."""

from collections.abc import Callable
from types import MappingProxyType

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from crimescene.api.django_content_client import (
    ContentServiceError,
)
from crimescene.scenario.investigation_progress import (
    InferenceRule,
    ObjectiveRule,
    objective_priority,
    project_objective_rule,
    objective_status,
    is_sc0203_completed,
    submit_inference,
)
from crimescene.scenario.public_labels import (
    public_evidence_label,
    public_evidence_labels,
)
from crimescene.text.korean import with_particle
from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


# Issue #213: 플레이어에게 공개할 수 있는 목표 문구만 관리한다.
# 원본 힌트, 증거 ID 및 내부 완료 조건은 반환하지 않는다.
OBJECTIVE_DISPLAY_TEXT = MappingProxyType({
    "OBJ_FIND_STUDENT_RECORD": (
        "학생 기록 조사",
        "사진에서 지워진 이름과 관련된 학생 기록을 확인하세요.",
    ),
    "OBJ_CHECK_SCHOLARSHIP": (
        "장학금 기록 대조",
        "2층 기록실에서 장학금 수령 명단 원본을 확보하고 회람 자료와 비교하세요.",
    ),
    "OBJ_CHECK_SIGNOFF": (
        "학적 변경 승인 확인",
        "행정 자료 보관 구역에서 학적 변경 승인서를 확보하고 서명과 날짜를 확인하세요.",
    ),
    "OBJ_TALK_SEOMIRAN": (
        "2016년 학적 변경 및 후속 기록 조사",
        "서미란에게 학적 변경 승인서를 제시하고 "
        "학적 변경 경위 공식 면담을 확인하세요.",
    ),
    "OBJ_CHECK_2016_VIDEO": (
        "과거 영상 자료 조사",
        "정유라의 상담 기록과 관련 진술을 확인한 뒤 당시 촬영 영상 원본을 조사하세요.",
    ),
    "OBJ_VERIFY_DEPARTURE": (
        "당시 이탈 경위 조사",
        "행정 자료 보관 구역에서 당시 우편 접수 기록을 확보하고 기존 진술과 대조하세요.",
    ),
    "OBJ_CHECK_DRAFT_EMAIL": (
        "신기범의 일정 확인",
        "현재 공개된 조사 장소에서 관련 자료를 찾고, 일정과 메일에 기록된 날짜와 시간을 대조하세요.",
    ),
    "OBJ_FIND_CARD_USER": (
        "임시 카드 사용자 조사",
        "계단 주변의 이동 감지 기록을 확보하고 임시 카드 사용 기록과 대조하세요.",
    ),
    "OBJ_FIND_SHUTDOWN_REASON": (
        "CCTV 중단 원인 조사",
        "최민석이 공개되어 있다면 면담실에서 CCTV 중단 경위를 질문하고 관련 자료를 확인한 뒤, 확보한 기록을 대조하세요.",
    ),
    "OBJ_RECONSTRUCT_ROUTE": (
        "사건 당시 동선 재구성",
        "관련 행사 촬영 사진과 비상문 개폐 기록을 확보하여 이동 시각과 경로를 비교하세요.",
    ),
    "OBJ_CHECK_REFLECTION": (
        "사진 속 인물 조사",
        "관련 인물의 진술을 교차 검증하고 알리바이 확인 기록을 확보하세요.",
    ),
})

DEFAULT_OBJECTIVE_DISPLAY = (
    "수사 목표",
    "현재 공개된 자료와 인물을 조사하세요.",
)


def objective_display_text(
    rule: ObjectiveRule,
) -> tuple[str, str]:
    """공개된 목표에 대해 승인된 표시 문구만 반환한다."""

    title, description = OBJECTIVE_DISPLAY_TEXT.get(
        rule.objective_id,
        DEFAULT_OBJECTIVE_DISPLAY,
    )

    # 실제 사무실 조사 대상과 목표가 일치하는 경우만 안내한다.
    # 내부 증거 ID나 미공개 해금 조건은 반환하지 않는다.
    if (
        rule.objective_id == "OBJ_CHECK_DRAFT_EMAIL"
        and "E20" in rule.target_evidence
    ):
        description = (
            "신기범 사무실이 공개되어 있다면 "
            "2층 신기범 사무실의 컴퓨터 화면에서 "
            "사무실 자료를 조사하세요. "
            "확보한 일정과 메일의 날짜와 시간을 대조하세요."
        )

    return title, description


class InferenceRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    evidenceIds: list[str] = Field(
        min_length=2,
        max_length=3,
    )

    expectedRevision: int = Field(ge=0)


class InferenceResponse(BaseModel):
    accepted: bool
    created: bool
    inferenceIds: list[str]
    revision: int
    # 공개 상태 표현. 내부 추론/플래그 식별자는 기존처럼 반환하지 않는다.
    status: str = "no_new"
    meaning: str | None = None
    chapterReady: bool | None = None
    chapterBlockers: list[str] = Field(default_factory=list)


class ObjectiveItem(BaseModel):
    objectiveId: str
    status: str
    chapter: str
    title: str
    description: str


class ObjectiveResponse(BaseModel):
    items: list[ObjectiveItem]


def derive_public_inference_state(
    *,
    accepted: bool,
    created: bool,
    state: GameState,
    ready_chapters: set[str] | frozenset[str],
    blockers: list[str],
) -> tuple[str, str, bool]:
    """Return a public result state without exposing private rule IDs.

    ``accepted`` (the submitted pair is an approved relation) and ``created``
    (a new server flag was committed) remain independent.  Chapter readiness
    is evaluated from the committed state, so a newly accepted relation may
    still correctly report a required follow-up step.
    """

    acquired = {
        evidence_id
        for evidence_id, evidence in state.evidence.items()
        if evidence.stage in {"found", "resolved"}
    }
    follow_up_required = (
        "C06" in state.unlocked_characters
        and "E28" in acquired
        and (
            "E28" not in state.presented.get("C06", [])
            or "K-C06-02" not in state.disclosed_cards
        )
    )
    chapter_ready = "CH04" in ready_chapters

    if accepted and created:
        status = (
            "chapter_ready" if chapter_ready
            else "follow_up_required" if follow_up_required
            else "accepted"
        )
        meaning = "선택한 자료의 승인된 관계가 수사 기록에 추가되었습니다."
    elif accepted:
        status = "already_known"
        meaning = "이 자료 관계는 이미 수사 기록에 반영되어 있습니다."
    else:
        status = "needs_more_investigation" if blockers else "no_new"
        meaning = (
            "아직 새로 확인되는 관계가 없습니다. 공개된 장소와 인물을 더 조사하세요."
        )

    return status, meaning, chapter_ready


def seomiran_objective_guidance(state: GameState) -> str:
    """Guide the existing investigation without granting progression."""

    from crimescene.scenario.investigation_progress import (
        collected_evidence,
    )

    acquired = collected_evidence(state)

    if state.current_chapter != "CH02":
        return (
            "2016년 사건 조사 단계로 돌아가 "
            "학적 변경 관련 후속 조사를 이어가세요."
        )

    if "E13" not in acquired:
        return (
            "2층 기록실에서 재단 관련 기록을 "
            "먼저 확인하세요."
        )

    if "E14" not in acquired:
        return (
            "2층 기록실의 행정 자료 보관 구역에서 "
            "학적 관련 기록 조사를 진행하세요."
        )

    if not is_sc0203_completed(state):
        return (
            "서미란에게 학적 변경 승인서를 제시하고 "
            "학적 변경 경위 공식 면담을 완료하세요."
        )

    prefix = "서미란 공식 면담 완료. "

    if "E15" not in acquired:
        if "C05" in state.unlocked_characters:
            return prefix + (
                "정유라에게 당시 상담 경위를 질문하고 "
                "관련 상담 기록을 확보하세요."
            )

        return prefix + (
            "상담실 관련 조사와 공개된 인물의 "
            "면담을 이어가세요."
        )

    if "E16" not in acquired:
        if "E11" not in acquired:
            return prefix + (
                "옛 교실·졸업앨범실에서 "
                "앨범 원본을 조사하세요."
            )

        return prefix + (
            "확보한 상담 기록을 정유라에게 제시하고 "
            "당시 상담 경위를 확인한 뒤 "
            "관련 인물에게 영상 원본을 확인하세요."
        )

    if (
        "C08" in state.unlocked_characters
        and "E14" in state.presented.get("C08", [])
        and "E16" not in state.presented.get("C08", [])
    ):
        return prefix + (
            "확보한 영상 원본을 서미란에게 먼저 제시하고 "
            "관련 후속 진술을 확인하세요."
        )

    if "E18" not in acquired:
        return prefix + (
            "2층 기록실의 행정 자료 보관 구역으로 이동하세요. "
            "문서함에서 우편 접수 기록 조사를 진행하세요."
        )

    return "학적 변경 및 관련 후속 기록을 확인했습니다."


def create_inference_router(
    *,
    repository: SQLiteCase001Repository,
    load_owned_request: Callable,
    stage_events: Callable[[GameState], GameState],
) -> APIRouter:
    router = APIRouter()

    @router.get(
        "/api/games/{session_id}/objectives",
        response_model=ObjectiveResponse,
    )
    def list_objectives(
        session_id: str,
        request: Request,
        response: Response,
        case001_owner: str | None = Cookie(default=None),
    ) -> ObjectiveResponse:
        state = load_owned_request(
            session_id,
            request,
            case001_owner,
        )

        rules = getattr(
            request.app.state,
            "approved_objective_rules",
            (),
        )

        if (
            not isinstance(rules, tuple)
            or any(
                not isinstance(rule, ObjectiveRule)
                for rule in rules
            )
        ):
            raise HTTPException(503, "Objectives unavailable")

        items = []

        resources = getattr(request.app.state, "dialogue_resources", None)
        evidence_labels = public_evidence_labels(
            getattr(resources, "evidence_rules", None),
        )

        def evidence_name(evidence_id: str) -> str:
            return public_evidence_label(evidence_id, evidence_labels)

        def evidence_group(evidence_ids) -> str:
            return " + ".join(evidence_name(evidence_id) for evidence_id in evidence_ids)

        for rule in rules:
            # The approved source labels the student-record objective CH01,
            # but the approved E12 investigation is in CH02. Correct only
            # this exact public projection; never rewrite the signed manifest.
            rule = project_objective_rule(rule)
            status = objective_status(state, rule)

            if status == "LOCKED":
                continue

            title, description = objective_display_text(rule)

            # Read-only guidance for the exact published objective.
            # E18 remains the completion target.
            if (
                rule.objective_id == "OBJ_TALK_SEOMIRAN"
                and rule.chapter == "CH02"
                and rule.required_evidence == frozenset({"E14"})
                and rule.target_evidence == frozenset({"E18"})
                and not rule.completion_flags
                and status == "ACTIVE"
                and state.phase == GamePhase.INVESTIGATION
                and state.outcome in (None, "ONGOING")
            ):
                title = "2016년 학적 변경 및 후속 기록 조사"
                description = seomiran_objective_guidance(state)

            items.append(
                ObjectiveItem(
                    objectiveId=rule.objective_id,
                    status=status,
                    chapter=rule.chapter,
                    title=title,
                    description=description,
                )
            )

        # Display-only recovery guidance. Reveal only already collected evidence IDs.
        from crimescene.scenario.investigation_progress import collected_evidence

        departure_rules = getattr(request.app.state, "approved_inference_rules", ())
        if (
            state.case_id == "CASE-001"
            and state.content_version == "case001_1120"
            and state.phase == GamePhase.INVESTIGATION
            and state.outcome in (None, "ONGOING")
            and "CH02" in state.unlocked_chapters
            and "INF_2016_FORCED_DEPARTURE" not in state.flags
            and isinstance(departure_rules, tuple)
            and any(
                isinstance(rule, InferenceRule)
                and rule.inference_id == "INF_2016_FORCED_DEPARTURE"
                and rule.chapter == "CH02"
                and rule.evidence_ids == frozenset({"E14", "E16", "E18"})
                and rule.required_flags.issubset(state.flags)
                for rule in departure_rules
            )
        ):
            ready = frozenset({"E14", "E16", "E18"}).issubset(collected_evidence(state))
            items.append(ObjectiveItem(
                objectiveId="GUIDANCE_CH02_REVIEW",
                status="ACTIVE",
                chapter=state.current_chapter,
                title="2016년 기록 교차 검토",
                description=(
                    f"확보한 {with_particle(evidence_group(('E14', 'E16', 'E18')), '을/를')} 증거 비교 화면에서 함께 선택하고 추론을 제출하세요."
                    if ready else
                    "2016년 기록 조사에서 남은 자료를 확인하세요. 최종 추리 단계에서도 해당 조사로 돌아갈 수 있습니다."
                ),
            ))

        # CH03 final-entry guidance: use only an existing approved rule.
        # Never grant an inference, action, evidence, or chapter here.
        from crimescene.scenario.e26_section_policy import (
            can_access_e26_section_for_state,
        )
        from crimescene.api.investigation_http import ACTION_CANDIDATES
        from crimescene.scenario.chapter_progress import (
            CH03_SCHOLARSHIP_REVISIT_GUIDANCE,
            can_revisit_investigation_chapter,
            next_chapter_choices,
        )

        acquired = collected_evidence(state)
        approved_actions = getattr(
            request.app.state, "approved_investigation_actions", frozenset(),
        )
        if (
            state.case_id == "CASE-001"
            and state.content_version == "case001_1120"
            and state.phase == GamePhase.INVESTIGATION
            and state.outcome in (None, "ONGOING")
            and state.current_chapter == "CH03"
            and "CH03" in state.unlocked_chapters
            and "CH04" not in state.unlocked_chapters
            and isinstance(approved_actions, frozenset)
            and "inspect-e27-a" in approved_actions
            and can_access_e26_section_for_state(
                "A", state,
                section_a_approved=getattr(
                    request.app.state, "e26_section_a_approved", False,
                ),
            )
            and isinstance(departure_rules, tuple)
            and any(
                isinstance(rule, InferenceRule)
                and rule.inference_id == "INF_POST_EVENT_DELETE"
                and rule.chapter == "CH03"
                and rule.evidence_ids == frozenset({"E20", "E26"})
                and rule.required_flags.issubset(state.flags)
                and rule.evidence_ids.issubset(acquired)
                for rule in departure_rules
            )
        ):
            followup = ACTION_CANDIDATES["inspect-e27-a"]
            if "INF_POST_EVENT_DELETE" not in state.flags:
                items.insert(0, ObjectiveItem(
                    objectiveId="GUIDANCE_CH03_AUDIT_COMPARE",
                    status="ACTIVE", chapter="CH03",
                    title="감사 기록 교차 검토",
                    description=(
                        f"확보한 {with_particle(evidence_group(('E20', 'E26')), '을/를')} 증거 비교 화면에서 함께 선택하고 "
                        "추론을 제출하세요."
                    ),
                ))
            elif (
                followup.evidence_id not in acquired
                and followup.required_evidence - acquired == {"E17"}
                and followup.required_flags.issubset(state.flags)
                and can_revisit_investigation_chapter(state, "CH02")
            ):
                items.insert(0, ObjectiveItem(
                    objectiveId="GUIDANCE_CH03_SCHOLARSHIP_REVISIT",
                    status="ACTIVE",
                    chapter="CH03",
                    title='장학금 기록 추가 조사',
                    description=CH03_SCHOLARSHIP_REVISIT_GUIDANCE,
                ))
            elif (
                followup.evidence_id not in acquired
                and followup.required_evidence.issubset(acquired)
                and followup.required_flags.issubset(state.flags)
            ):
                items.insert(0, ObjectiveItem(
                    objectiveId="GUIDANCE_CH03_RECORDS_COMPARE",
                    status="ACTIVE", chapter="CH03",
                    title="보관 문서 대조",
                    description=(
                        "2층 기록실의 문서 보관함에서 보관 문서 대조를 진행하세요. "
                        "확보한 기록을 비교한 뒤 다음 챕터 조건을 확인하세요."
                    ),
                ))

        # E26 is not an objective target in the approved objective contract,
        # so provide the already-approved office action explicitly while it is
        # still actionable.  This is guidance only; collection remains gated
        # by prepare_investigation_action and the release policy.
        if (
            state.case_id == "CASE-001"
            and state.content_version == "case001_1120"
            and state.phase == GamePhase.INVESTIGATION
            and state.outcome in (None, "ONGOING")
            and state.current_chapter == "CH03"
            and "CH03" in state.unlocked_chapters
            and "E26" not in acquired
            and "E20" in acquired
            and isinstance(approved_actions, frozenset)
            and "inspect-e26-a" in approved_actions
            and getattr(request.app.state, "e26_section_a_approved", False)
        ):
            items.insert(0, ObjectiveItem(
                objectiveId="GUIDANCE_CH03_AUDIT_LOG_ACCESS",
                status="ACTIVE",
                chapter="CH03",
                title="파일 기록 조회",
                description=(
                    "2층 신기범 사무실의 컴퓨터 화면에서 파일 기록을 조회하세요. "
                    "확보한 기록은 다음 감사 기록 교차 검토에 사용됩니다."
                ),
            ))

        # Supplemental early CH02 recovery: do not wait until the CH03 audit
        # inference finishes. Keep the original objective ordering and late
        # guidance, and never create a second copy of the same objective.
        if (
            state.case_id == "CASE-001"
            and state.content_version == "case001_1120"
            and state.phase == GamePhase.INVESTIGATION
            and state.outcome in (None, "ONGOING")
            and state.current_chapter == "CH03"
            and "CH03" in state.unlocked_chapters
            and "CH04" not in state.unlocked_chapters
            and "E17" not in acquired
            and isinstance(approved_actions, frozenset)
            and "inspect-e27-a" in approved_actions
            and "E17" in ACTION_CANDIDATES["inspect-e27-a"].required_evidence
            and (
                "CH02" in next_chapter_choices(state)
                or can_revisit_investigation_chapter(state, "CH02")
            )
            and not any(
                item.objectiveId == "GUIDANCE_CH03_SCHOLARSHIP_REVISIT"
                for item in items
            )
        ):
            items.append(ObjectiveItem(
                objectiveId="GUIDANCE_CH03_SCHOLARSHIP_REVISIT",
                status="ACTIVE",
                chapter="CH03",
                title="장학금 기록 추가 조사",
                description=(
                    CH03_SCHOLARSHIP_REVISIT_GUIDANCE
                    if "CH02" in state.unlocked_chapters else
                    "2016년 기록 조사(CH02)로 이동해 장학금 기록 대조를 진행하세요. 완료 후 CH03으로 돌아오세요."
                ),
            ))

        # Read-only additions: retain all approved objectives and their completion states.
        from crimescene.chat.detective_investigation import protected_contact_guidance

        if (
            state.case_id == "CASE-001"
            and state.content_version == "case001_1120"
            and state.phase == GamePhase.INVESTIGATION
            and state.outcome in (None, "ONGOING")
            and state.current_chapter == "CH01"
            and "CH01" in state.unlocked_chapters
            and "E11" not in acquired
            and "E20" in acquired
            and "inspect-e11-a" in approved_actions
        ):
            items.append(ObjectiveItem(
                objectiveId="GUIDANCE_CH01_ALBUM", status="ACTIVE", chapter="CH01",
                title="학생 기록 조사", description="옛 교실·졸업앨범실의 앨범 보관함에서 앨범 원본을 조사하세요.",
            ))

        consent_step = protected_contact_guidance(state)
        if consent_step is not None:
            items.append(ObjectiveItem(
                objectiveId="GUIDANCE_CH04_CONSENT", status="ACTIVE", chapter="CH04",
                title="본인 동의 진술 확인 (심화 조사)",
                description=consent_step["instruction"],
            ))

        # Optional DEEP guidance only for the already registered, approved rule.
        # Never change an inference, ending condition, or protected evidence gate.
        from crimescene.api.responsibility_inference_runtime import (
            CHAPTER as RESPONSIBILITY_CHAPTER,
            EVIDENCE_IDS as RESPONSIBILITY_EVIDENCE,
            INFERENCE_ID as RESPONSIBILITY_INFERENCE,
        )

        if (
            state.case_id == "CASE-001"
            and state.content_version == "case001_1120"
            and state.phase == GamePhase.INVESTIGATION
            and state.outcome in (None, "ONGOING")
            and state.current_chapter == RESPONSIBILITY_CHAPTER
            and RESPONSIBILITY_CHAPTER in state.unlocked_chapters
            and RESPONSIBILITY_INFERENCE not in state.flags
            and RESPONSIBILITY_EVIDENCE.issubset(acquired)
            and isinstance(departure_rules, tuple)
            and any(
                isinstance(rule, InferenceRule)
                and rule.inference_id == RESPONSIBILITY_INFERENCE
                and rule.chapter == RESPONSIBILITY_CHAPTER
                and rule.evidence_ids == RESPONSIBILITY_EVIDENCE
                and rule.required_flags.issubset(state.flags)
                for rule in departure_rules
            )
        ):
            items.insert(0, ObjectiveItem(
                objectiveId="GUIDANCE_CH04_RESPONSIBILITY_COMPARE",
                status="ACTIVE", chapter=RESPONSIBILITY_CHAPTER,
                title="2016년 기록의 책임 관계 비교",
                description=(
                    f"확보한 {with_particle(evidence_group(('E14', 'E17')), '을/를')} 증거 비교 화면에서 함께 선택하고 "
                    "추론을 제출하세요."
                ),
            ))

        # Display-only guidance must never unlock content.
        chapter = state.current_chapter

        guidance = {
            "CH00": (
                "수사 시작",
                "프롤로그를 완료했습니다. 다음 챕터로 이동하여 수사를 시작하세요.",
            ),
            "CH01": (
                "CH01 초기 수사",
                "공개된 장소와 인물을 조사하고 확보한 자료를 비교하세요.",
            ),
            "CH02": (
                "CH02 수사 진행",
                "현재 공개된 장소와 인물을 조사하고 관련 자료를 비교하세요.",
            ),
            "CH03": (
                "CH03 수사 진행",
                "현재 확보한 기록과 진술을 비교하고 추가 단서를 조사하세요.",
            ),
        }

        has_chapter_rules = any(
            rule.chapter == (
                "CH01" if chapter == "CH00" else chapter
            )
            for rule in rules
        )

        if (
            state.case_id == "CASE-001"
            and state.content_version == "case001_1120"
            and state.phase == GamePhase.INVESTIGATION
            and state.outcome in (None, "ONGOING")
            and chapter in guidance
            and chapter in state.unlocked_chapters
            and has_chapter_rules
            and not any(item.chapter == chapter for item in items)
        ):
            title, description = guidance[chapter]

            items.append(
                ObjectiveItem(
                    objectiveId=f"GUIDANCE_{chapter}_INITIAL",
                    status="ACTIVE",
                    chapter=chapter,
                    title=title,
                    description=description,
                )
            )

        # Keep the server's active goal first.  Completed goals remain
        # available as history, but are never selected as the current target.
        items.sort(key=lambda item: (
            0 if item.status == "ACTIVE" else 1,
            0 if item.chapter == state.current_chapter else 1,
            0 if item.objectiveId == "GUIDANCE_CH04_CONSENT" else 1,
            objective_priority(item.objectiveId),
            item.objectiveId,
        ))

        response.headers["Cache-Control"] = "private, no-store"

        return ObjectiveResponse(items=items)

    @router.post(
        "/api/games/{session_id}/inferences",
        response_model=InferenceResponse,
    )
    def infer(
        session_id: str,
        body: InferenceRequest,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ) -> InferenceResponse:
        state = load_owned_request(
            session_id,
            request,
            case001_owner,
        )

        if state.revision != body.expectedRevision:
            raise HTTPException(409, "Game state changed")

        ids = frozenset(body.evidenceIds)

        if len(ids) != len(body.evidenceIds):
            raise HTTPException(422, "Duplicate evidence ID")

        rules = getattr(
            request.app.state,
            "approved_inference_rules",
            (),
        )

        if (
            not isinstance(rules, tuple)
            or any(
                not isinstance(rule, InferenceRule)
                for rule in rules
            )
        ):
            raise HTTPException(503, "Inference unavailable")

        try:
            result = submit_inference(
                state,
                evidence_ids=ids,
                rules=rules,
                **(
                    {
                        "e26_section_a_approved": getattr(
                            request.app.state,
                            "e26_section_a_approved",
                            False,
                        )
                    }
                    if "E26" in ids
                    else {}
                ),
            )

        except PermissionError:
            raise HTTPException(403, "Inference denied") from None

        except (TypeError, ValueError):
            raise HTTPException(422, "Invalid inference") from None

        committed = state

        try:
            if result.created:
                updated = stage_events(result.state)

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

        from crimescene.scenario.chapter_progress import (
            advanceable_chapters,
            chapter_blockers,
        )

        dialogue_enabled = getattr(
            request.app.state, "dialogue_driven_enabled", False
        )
        interview_approved = getattr(
            request.app.state, "dialogue_interview_gate", False
        )
        unlock_rules = getattr(
            request.app.state, "chapter_unlock_rules", None
        )
        ready_chapters = set(advanceable_chapters(
            committed,
            rules=unlock_rules,
            dialogue_enabled=dialogue_enabled,
            interview_approved=interview_approved,
        ))
        blockers = chapter_blockers(
            committed,
            rules=unlock_rules,
            dialogue_enabled=dialogue_enabled,
            interview_approved=interview_approved,
        ).get("CH04", [])

        status, meaning, chapter_ready = derive_public_inference_state(
            accepted=result.accepted,
            created=result.created,
            state=committed,
            ready_chapters=ready_chapters,
            blockers=list(blockers),
        )

        return InferenceResponse(
            accepted=result.accepted,
            created=result.created,
            inferenceIds=list(result.inference_ids),
            revision=committed.revision,
            status=status,
            meaning=meaning,
            chapterReady=chapter_ready,
            chapterBlockers=list(blockers),
        )

    return router
