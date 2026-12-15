"""Issue #131 - 기존 NPC 대화 엔진 Agent Adapter."""

from collections.abc import Callable, Mapping

from pydantic import Field, SkipValidation

from crimescene.agents.contracts import (
    AgentContext,
    AgentRequest,
    AgentResult,
    AgentType,
)
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.chat.npc_session import MAX_MESSAGE_LENGTH
from crimescene.scenario.acquisition_policy import AcquisitionPolicy
from crimescene.scenario.e30_contact import (
    approve_contact_route,
    contact_pair_recipients,
    is_contact_pair,
)
from crimescene.scenario.loaders.unlock_graph_loader import (
    Case001UnlockRules,
)
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.atomic_dialogue import (
    SQLiteCase001Repository,
    run_case001_npc_dialogue_atomic,
)
from crimescene.trigger.case001_dialogue import (
    Case001DialogueResult,
    build_case001_recipients,
)
from crimescene.trigger.evidence_reaction import (
    resolve_evidence_reaction,
)
from crimescene.trigger.expanded_dialogue import ReviewedDialogueBinding
from crimescene.trigger.npc_stage_rules import PresentationStageRule
from crimescene.trigger.npc_trigger import NPCTriggerRule


class NPCEvidenceReactionError(ValueError):
    """증거 제시 질문 구성에 실패했습니다."""


class NPCDisplayError(ValueError):
    """NPC 화면 표시 응답이 올바르지 않습니다."""


class NPCAgentResult(AgentResult):
    """기존 대화 결과를 보존하는 NPC 전용 내부 결과."""

    dialogue: SkipValidation[Case001DialogueResult] = Field(
        exclude=True,
        repr=False,
    )


class NPCAgent:
    """기존 원자적 NPC 대화 엔진을 Agent 인터페이스로 연결합니다."""

    def __init__(
        self,
        *,
        repository: SQLiteCase001Repository,
        resources: NPCRAGResources,
        policies: Mapping[str, AccessPolicy],
        trigger_rules: tuple[NPCTriggerRule, ...] = (),
        flag_config: Case001UnlockRules | None = None,
        stage_events: Callable[[GameState], GameState] | None = None,
        npc_acquisition: Callable[..., GameState] | None = None,
        reviewed_dialogue_bindings: tuple[ReviewedDialogueBinding, ...] = (),
        presentation_stage_rules: tuple[PresentationStageRule, ...] = (),
        approved_acquisition_routes: Mapping[str, AcquisitionPolicy] | None = None,
        e30_contact_approval: Callable[[GameState], bool] | None = None,
    ) -> None:
        if not isinstance(repository, SQLiteCase001Repository):
            raise TypeError("SQLiteCase001Repository가 필요합니다.")

        if not isinstance(resources, NPCRAGResources):
            raise TypeError("NPCRAGResources가 필요합니다.")

        if not isinstance(policies, Mapping):
            raise TypeError("접근 정책은 Mapping이어야 합니다.")

        if not isinstance(trigger_rules, tuple):
            raise TypeError("트리거 규칙은 tuple이어야 합니다.")

        self._repository = repository
        self._resources = resources
        self._policies = dict(policies)
        self._trigger_rules = trigger_rules
        self._flag_config = flag_config

        if stage_events is not None and not callable(stage_events):
            raise TypeError("이벤트 평가 함수가 올바르지 않습니다.")

        self._stage_events = stage_events

        if npc_acquisition is not None and not callable(npc_acquisition):
            raise TypeError("Invalid NPC acquisition callback")

        self._npc_acquisition = npc_acquisition
        self._reviewed_dialogue_bindings = reviewed_dialogue_bindings
        self._presentation_stage_rules = presentation_stage_rules
        self._approved_acquisition_routes = approved_acquisition_routes
        self._e30_contact_approval = e30_contact_approval

    @property
    def agent_type(self) -> AgentType:
        return AgentType.NPC

    def execute(
        self,
        request: AgentRequest,
        *,
        context: AgentContext,
    ) -> NPCAgentResult:
        """검증된 컨텍스트를 사용하여 기존 대화 엔진을 한 번 호출합니다."""

        if not isinstance(request, AgentRequest):
            raise TypeError("AgentRequest가 필요합니다.")

        if not isinstance(context, AgentContext):
            raise TypeError("AgentContext가 필요합니다.")

        if request.agent_type != AgentType.NPC:
            raise ValueError("NPC Agent 요청이 아닙니다.")

        active_npc = context.active_character_id

        if active_npc is None:
            raise PermissionError("현재 선택된 NPC가 없습니다.")

        question = request.message
        evidence_id = request.presented_evidence_id

        pair_ids = request.presented_evidence_ids
        pair_options = {}

        acquisition_options = (
            {
                "approved_acquisition_routes":
                    self._approved_acquisition_routes
            }
            if (
                context.content_version == "case001_1120"
                and self._approved_acquisition_routes is not None
            )
            else {}
        )

        if pair_ids:
            if context.content_version != "case001_1120":
                raise PermissionError("Pair presentation unavailable")

            recipients = build_case001_recipients(
                **acquisition_options,
                policies=self._policies,
                npc_cards=self._resources.npc_cards,
                evidence_rules=self._resources.evidence_rules,
                presentation_stage_rules=self._presentation_stage_rules,
            )

            contact_route_approved = False
            ordinary_ch02_comparison = False

            if is_contact_pair(active_npc, pair_ids):
                state = self._repository.load_state(
                    context.session_id
                )

                if state.revision != context.revision:
                    raise ValueError("Game state changed")

                # The same pair also occurs during the ordinary
                # historical investigation. Do not interpret an earlier
                # read-only discussion as a protected contact request.
                ordinary_ch02_comparison = (
                    state.current_chapter == "CH02"
                    and set(pair_ids).issubset(
                        state.presented.get(active_npc, [])
                    )
                )

                contact_route_approved = (
                    approve_contact_route(
                        state,
                        character_id=active_npc,
                        evidence_ids=pair_ids,
                        approval_check=self._e30_contact_approval,
                    )
                    if state.current_chapter == "CH04"
                    else False
                )

                if (
                    state.current_chapter == "CH04"
                    and not contact_route_approved
                ):
                    raise PermissionError(
                        "Protected contact approval required"
                    )

                recipients = contact_pair_recipients(
                    state,
                    character_id=active_npc,
                    evidence_ids=pair_ids,
                    recipients=recipients,
                    approved=contact_route_approved,
                )

            # Preserve acquisition and protected-evidence checks.
            for eid in pair_ids:
                if (
                    eid not in context.collected_evidence_ids
                    or eid not in self._resources.evidence_rules
                    or eid in {"E26", "E30"}
                ):
                    raise PermissionError("Evidence pair denied")

            authorized_pair = all(
                active_npc in recipients.get(eid, ())
                for eid in pair_ids
            )

            pair_options = {
                "expected_revision": context.revision,
                "expected_character_id": active_npc,
            }

            try:
                from crimescene.chat.npc_approved_responses import (
                    has_reviewed_security_interview,
                    is_security_interview_pair,
                )

                # E22 is a real presentation; the unrelated companion is
                # only selected for comparison. Never record it as presented.
                # Both IDs have already passed collection/protection checks.
                mixed_security_interview = (
                    not authorized_pair
                    and request.allow_unrelated_evidence
                    and is_security_interview_pair(active_npc, pair_ids)
                    and active_npc in recipients.get("E22", ())
                    and has_reviewed_security_interview(
                        getattr(self._resources, "approved_responses", ())
                    )
                    and any(
                        rule.source_id == "TRG-1120-069"
                        and rule.character_id == "C04"
                        and rule.target_stage == 3
                        and rule.evidence_ids == frozenset({"E22"})
                        for rule in self._presentation_stage_rules
                    )
                )

                if mixed_security_interview:
                    question, evidence_id = resolve_evidence_reaction(
                        question,
                        "E22",
                        active_npc=active_npc,
                        rules=self._resources.evidence_rules,
                        authorized_recipients=recipients,
                        max_length=MAX_MESSAGE_LENGTH,
                    )
                    if evidence_id != "E22":
                        raise PermissionError("Security interview denied")
                    # The existing single-presentation atomic transaction
                    # now applies the reviewed stage and returns E22 speech.
                    # The companion does not create a trigger or new grant.
                elif authorized_pair:
                    # Preserve the existing atomic presentation contract.
                    for eid in pair_ids:
                        question, verified_id = resolve_evidence_reaction(
                            question,
                            eid,
                            active_npc=active_npc,
                            rules=self._resources.evidence_rules,
                            authorized_recipients=recipients,
                            max_length=MAX_MESSAGE_LENGTH,
                        )

                        if verified_id != eid:
                            raise PermissionError("Evidence pair denied")

                    pair_options["presented_evidence_ids"] = pair_ids

                    if contact_route_approved:
                        pair_options["contact_route_approved"] = True

                else:
                    # Ordinary comparison never grants presentation rights.
                    if (
                        not request.allow_unrelated_evidence
                        or (
                            is_contact_pair(active_npc, pair_ids)
                            and not ordinary_ch02_comparison
                        )
                    ):
                        raise PermissionError("Evidence pair denied")

                    for eid in pair_ids:
                        question, _ = resolve_evidence_reaction(
                            question,
                            eid,
                            active_npc=active_npc,
                            rules=self._resources.evidence_rules,
                            authorized_recipients={},
                            max_length=MAX_MESSAGE_LENGTH,
                        )

                    # 일반 비교는 제시 트리거를 만들지 않는다. 비교 의도만 명확히 한다.
                    comparison = (
                        " 두 자료에서 질문과 관련해 확인되는 내용을 각각 설명해 주세요."
                        " 두 자료 사이의 관계는 확인되는 경우에만 말해 주세요."
                        " 한쪽만 설명할 수 있으면 그 부분만 답해 주세요."
                    )
                    if len(question) + len(comparison) > MAX_MESSAGE_LENGTH:
                        raise ValueError("Comparison question too long")
                    question += comparison

                    # Do not convert ordinary comparison into presentation.
                    pair_options["comparison_evidence_ids"] = pair_ids

                    evidence_id = None

            except ValueError as exc:
                raise NPCEvidenceReactionError(
                    "Invalid evidence pair"
                ) from exc

        elif evidence_id is not None:
            requested_evidence_id = evidence_id

            if evidence_id not in context.collected_evidence_ids:
                raise PermissionError("수집하지 않은 증거입니다.")

            # Approved acquisition dependencies may authorize presentation.
            recipients = build_case001_recipients(
                **acquisition_options,
                policies=self._policies,
                npc_cards=self._resources.npc_cards,
                evidence_rules=self._resources.evidence_rules,
                **(
                    {
                        "presentation_stage_rules":
                            self._presentation_stage_rules,
                    }
                    if (
                        context.content_version == "case001_1120"
                        and self._presentation_stage_rules
                    )
                    else {}
                ),
            )

            try:
                question, evidence_id = resolve_evidence_reaction(
                    question,
                    evidence_id,
                    active_npc=active_npc,
                    rules=self._resources.evidence_rules,
                    authorized_recipients=recipients,
                    max_length=MAX_MESSAGE_LENGTH,
                )
            except ValueError as exc:
                raise NPCEvidenceReactionError(
                    "증거 데이터가 올바르지 않습니다."
                ) from exc

        # 기존 대화 엔진 호출과의 호환성을 유지합니다.
        # A document may be shown without granting a story trigger.
        if (
            request.presented_evidence_id is not None
            and not pair_ids
            and evidence_id is None
            and context.content_version == "case001_1120"
            and requested_evidence_id not in {
                "E26", "E27", "E29", "E30"
            }
        ):
            pair_options.update({
                "comparison_evidence_ids": (
                    requested_evidence_id,
                ),
                "expected_revision": context.revision,
                "expected_character_id": active_npc,
            })

        stage_options = (
            {"stage_events": self._stage_events}
            if self._stage_events is not None
            else {}
        )

        if self._reviewed_dialogue_bindings:
            stage_options["reviewed_dialogue_bindings"] = (
                self._reviewed_dialogue_bindings
            )

        if self._presentation_stage_rules:
            stage_options["presentation_stage_rules"] = (
                self._presentation_stage_rules
            )

        if acquisition_options and (
            evidence_id is not None
            or pair_options.get("presented_evidence_ids")
        ):
            stage_options.update(acquisition_options)

        if self._npc_acquisition is not None:
            stage_options["npc_acquisition"] = self._npc_acquisition

        # Keep server-generated trigger text separate from player speech.
        # Protected and legacy routes retain their existing contracts.
        selected_ids = (
            pair_ids
            or (
                (request.presented_evidence_id,)
                if request.presented_evidence_id is not None
                else ()
            )
        )

        if (
            context.content_version == "case001_1120"
            and selected_ids
            and not set(selected_ids).intersection(
                {"E26", "E27", "E29", "E30"}
            )
            and (
                evidence_id is not None
                or pair_options.get("presented_evidence_ids")
                or pair_options.get("comparison_evidence_ids")
            )
        ):
            stage_options["player_question"] = request.message

        dialogue = run_case001_npc_dialogue_atomic(
            question,
            session_id=context.session_id,
            repository=self._repository,
            resources=self._resources,
            policies=self._policies,
            trigger_rules=self._trigger_rules,
            presented_evidence_id=evidence_id,
            flag_config=self._flag_config,
            **stage_options,
            **pair_options,
        )

        if not isinstance(dialogue, Case001DialogueResult):
            raise TypeError("NPC 대화 결과 형식이 올바르지 않습니다.")

        if (
            dialogue.state.session_id != context.session_id
            or dialogue.state.case_id != context.case_id
            or dialogue.turn.character_id != active_npc
        ):
            raise RuntimeError("NPC 대화 결과의 세션 또는 NPC가 일치하지 않습니다.")

        display_text = dialogue.turn.display_text

        if not isinstance(display_text, str) or not display_text.strip():
            raise NPCDisplayError("NPC 응답 형식이 올바르지 않습니다.")

        return NPCAgentResult(
            agent_type=AgentType.NPC,
            text=display_text,
            source_ids=dialogue.turn.reply.source_ids,
            dialogue=dialogue,
        )
