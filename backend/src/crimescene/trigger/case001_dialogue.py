"""CASE-001 증거 제시, NPC 트리거, Hybrid RAG의 서버 측 연결 계층."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from crimescene.chat.npc_chat_runtime import NPCChatTurn, run_npc_chat
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.chat.npc_session import (
    MAX_MESSAGE_LENGTH,
    NPCSessionStore,
)
from crimescene.scenario.acquisition_policy import AcquisitionPolicy
from crimescene.scenario.e30_contact import (
    contact_pair_recipients,
)
from crimescene.scenario.loaders.unlock_graph_loader import Case001UnlockRules
from crimescene.scenario.npc_access import (
    NPCKnowledgeCardV71,
    select_authorized_npc_cards,
)
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.evidence_presentation import process_npc_dialogue_event
from crimescene.trigger.npc_stage_rules import PresentationStageRule
from crimescene.trigger.npc_trigger import NPCTriggerRule


@dataclass(frozen=True, slots=True)
class Case001DialogueResult:
    """검증된 NPC 답변과 호출자가 영구 저장할 새 게임 상태."""

    turn: NPCChatTurn
    state: GameState
    presentation_created: bool
    trigger_ids: tuple[str, ...]
    disclosed_card_ids: tuple[str, ...]
    collected_evidence_ids: tuple[str, ...] = ()
    unlocked_npc_ids: tuple[str, ...] = ()


def build_case001_recipients(
    *,
    policies: Mapping[str, AccessPolicy],
    npc_cards: Iterable[Mapping[str, object]],
    evidence_rules: Mapping[str, EvidenceRule],
    presentation_stage_rules: tuple[PresentationStageRule, ...] = (),
    approved_acquisition_routes: Mapping[str, AcquisitionPolicy] | None = None,
) -> dict[str, frozenset[str]]:
    """실제 지식 카드와 접근 정책에 명시된 증거 제시 대상만 허용한다.

    증거 규칙의 presentation 필드는 의미가 확정되지 않아
    권한으로 사용하지 않는다.
    """

    if not isinstance(policies, Mapping):
        raise TypeError("접근 정책은 매핑이어야 합니다.")

    if not isinstance(evidence_rules, Mapping):
        raise TypeError("증거 규칙은 매핑이어야 합니다.")

    recipients: dict[str, set[str]] = defaultdict(set)
    seen_card_ids: set[str] = set()

    for raw_card in npc_cards:
        card = NPCKnowledgeCardV71.model_validate(raw_card)

        if card.id in seen_card_ids:
            raise ValueError("중복된 NPC 지식 카드 ID입니다.")

        seen_card_ids.add(card.id)

        if card.case_id != "CASE-001":
            continue

        policy = policies.get(card.policy_id)

        if policy is None:
            continue

        if not isinstance(policy, AccessPolicy):
            raise TypeError("접근 정책 타입이 올바르지 않습니다.")

        if policy.required_character not in (None, card.character_id):
            continue

        requirements = (
            *policy.required_presentations,
            *card.required_presentations,
        )

        for requirement in requirements:
            parts = requirement.split(":")

            if len(parts) != 2:
                continue

            npc_id, evidence_id = parts

            if npc_id != card.character_id:
                continue

            if evidence_id not in evidence_rules:
                continue

            recipients[evidence_id].add(npc_id)

    # Explicit reviewed stage contracts may supplement recipients.
    # This does not authorize evidence acquisition or private cards.
    from crimescene.chat.npc_approved_responses import (
        FIXED_EVIDENCE_CONTRACTS,
    )

    for rule in presentation_stage_rules:
        if not isinstance(rule, PresentationStageRule):
            raise TypeError("Approved stage rule required")

        contract = FIXED_EVIDENCE_CONTRACTS.get(rule.source_id)

        if contract is None:
            continue

        npc, eid, stage, _, _, _ = contract
        required = frozenset(eid.split("+"))

        if (
            rule.character_id == npc
            and rule.target_stage == stage
            and rule.evidence_ids == required
            and required.issubset(evidence_rules)
        ):
            for evidence_id in required:
                recipients[evidence_id].add(npc)

    # Presentation permission is independent of evidence acquisition.
    # Only exact, published legacy contracts can supplement recipients.
    reviewed_dependencies = {
        "E03": ("C06", {"E02"}, {"C06:E02"}),
        "E04": ("C04", {"E01"}, {"C04:E01"}),
        "E06": (
            "C04",
            {"E03", "E04", "E05"},
            {"C04:E04", "C04:E05"},
        ),
        "E07": (
            "C08",
            {"E03", "E04"},
            {"C08:E04"},
        ),
    }

    if approved_acquisition_routes is not None:
        if not isinstance(approved_acquisition_routes, Mapping):
            raise TypeError("Approved acquisition routes must be a mapping")

        for target, contract in reviewed_dependencies.items():
            npc, prerequisites, presentations = contract
            acquisition = approved_acquisition_routes.get(target)

            if (
                not isinstance(acquisition, AcquisitionPolicy)
                or acquisition.evidence_id != target
                or len(acquisition.routes) != 1
                or not ({target} | prerequisites).issubset(evidence_rules)
            ):
                continue

            route = acquisition.routes[0]
            policy = route.policy

            if (
                route.route_id != f"{target}-LEGACY"
                or route.chapter != "CH01"
                or route.action_flag != f"ACT_LEGACY_{target}_INSPECTED"
                or policy.required_character != npc
                or set(policy.required_evidence) != prerequisites
                or len(policy.required_evidence) != len(prerequisites)
                or set(policy.required_presentations) != presentations
                or len(policy.required_presentations) != len(presentations)
                or policy.required_flags
                or policy.required_topics
                or policy.required_disclosed_cards
                or policy.required_ending is not None
                or policy.required_npc_stage is not None
            ):
                continue

            for presentation in presentations:
                recipient, evidence_id = presentation.split(":", 1)

                if (
                    recipient == npc
                    and evidence_id in prerequisites
                    and evidence_id in evidence_rules
                    and evidence_id not in {"E26", "E30"}
                ):
                    recipients[evidence_id].add(recipient)

    return {
        evidence_id: frozenset(npc_ids) for evidence_id, npc_ids in recipients.items()
    }


def run_case001_npc_dialogue(
    question: str,
    *,
    state: GameState,
    session_store: NPCSessionStore,
    resources: NPCRAGResources,
    policies: Mapping[str, AccessPolicy],
    trigger_rules: Iterable[NPCTriggerRule],
    presented_evidence_id: str | None = None,
    presented_evidence_ids: tuple[str, ...] = (),
    comparison_evidence_ids: tuple[str, ...] = (),
    player_question: str | None = None,
    expected_character_id: str | None = None,
    contact_route_approved: bool = False,
    flag_config: Case001UnlockRules | None = None,
    presentation_stage_rules: tuple[PresentationStageRule, ...] = (),
    approved_acquisition_routes: Mapping[str, AcquisitionPolicy] | None = None,
) -> Case001DialogueResult:
    """증거 제시 → 승인된 트리거 → 기존 보안 RAG → 실제 인용 카드 기록.

    상태를 저장하지 않는다.
    호출자가 변경된 GameState를 영구 저장해야 한다.
    """

    if not isinstance(state, GameState):
        raise TypeError("GameState가 필요합니다.")

    if not isinstance(session_store, NPCSessionStore):
        raise TypeError("NPCSessionStore가 필요합니다.")

    if not isinstance(resources, NPCRAGResources):
        raise TypeError("NPCRAGResources가 필요합니다.")

    active_npc = session_store.get_active_npc(state)

    if active_npc is None or active_npc not in state.unlocked_characters:
        raise PermissionError("현재 대화 가능한 NPC가 없습니다.")

    # 실제 접근 정책과 NPC 지식 카드에서
    # 증거별 제시 가능한 NPC 목록을 계산한다.
    if (
        expected_character_id is not None
        and active_npc != expected_character_id
    ):
        raise PermissionError("NPC selection changed")

    dialogue_question = question

    if player_question is not None:
        selected_ids = (
            comparison_evidence_ids
            or presented_evidence_ids
            or (
                (presented_evidence_id,)
                if presented_evidence_id is not None
                else ()
            )
        )

        if (
            state.content_version != "case001_1120"
            or not selected_ids
            or set(selected_ids).intersection(
                {"E26", "E27", "E29", "E30"}
            )
        ):
            raise PermissionError("Invalid player question context")

        if (
            not isinstance(player_question, str)
            or not player_question.strip()
            or len(player_question.strip()) > MAX_MESSAGE_LENGTH
        ):
            raise ValueError("Invalid player question")

        dialogue_question = player_question

    if comparison_evidence_ids:
        from crimescene.chat.npc_evidence_dialogue import (
            EvidenceDialogueContext,
        )

        if (
            not isinstance(comparison_evidence_ids, tuple)
            or len(comparison_evidence_ids) not in {1, 2}
            or presented_evidence_id is not None
            or presented_evidence_ids
            or contact_route_approved
        ):
            raise PermissionError("Invalid comparison request")

        if any(
            not isinstance(eid, str)
            or eid not in resources.evidence_rules
            for eid in comparison_evidence_ids
        ):
            raise PermissionError("Unknown comparison evidence")

        comparison = EvidenceDialogueContext(
            session_id=state.session_id,
            character_id=active_npc,
            revision=state.revision,
            evidence_id=comparison_evidence_ids[0],
            secondary_evidence_id=(
                comparison_evidence_ids[1]
                if len(comparison_evidence_ids) == 2
                else None
            ),
            first_presentation=False,
            comparison_only=True,
        )

        comparison.validate(state, active_npc)

        turn = run_npc_chat(
            dialogue_question,
            state=state,
            session_store=session_store,
            resources=resources,
            matched_topics=(),
            evidence_just_presented=False,
            evidence_dialogue=comparison,
        )

        return Case001DialogueResult(
            turn=turn,
            state=state,
            presentation_created=False,
            trigger_ids=(),
            disclosed_card_ids=(),
        )

    recipients = build_case001_recipients(
        policies=policies,
        npc_cards=resources.npc_cards,
        evidence_rules=resources.evidence_rules,
        **(
            {"presentation_stage_rules": presentation_stage_rules}
            if (
                state.content_version == "case001_1120"
                and presentation_stage_rules
            )
            else {}
        ),
        **(
            {"approved_acquisition_routes": approved_acquisition_routes}
            if (
                state.content_version == "case001_1120"
                and "CH01" in state.unlocked_chapters
                and (presented_evidence_id or presented_evidence_ids)
                and approved_acquisition_routes is not None
            )
            else {}
        ),
    )

    # 증거 제시와 질문 트리거를 적용한다.
    if presented_evidence_ids and contact_route_approved:
        recipients = contact_pair_recipients(
            state,
            character_id=active_npc,
            evidence_ids=presented_evidence_ids,
            recipients=recipients,
            approved=contact_route_approved,
        )

    stage_options = (
        {"presentation_stage_rules": presentation_stage_rules}
        if presentation_stage_rules else {}
    )

    if presented_evidence_ids:
        stage_options["presented_evidence_ids"] = presented_evidence_ids

    event = process_npc_dialogue_event(
        question,
        state=state,
        active_character_id=active_npc,
        trigger_rules=trigger_rules,
        evaluator=resources.evaluator,
        evidence_rules=resources.evidence_rules,
        allowed_recipients=recipients,
        presented_evidence_id=presented_evidence_id,
        **stage_options,
        flag_config=flag_config,  # 추가
    )

    # matched_topics는 플레이어 입력이 아니라
    # 서버 정책 검증을 통과한 결과만 사용한다.
    evidence_options = {}
    context_evidence_id = presented_evidence_id

    if presented_evidence_ids:
        previous = set(state.presented.get(active_npc, []))

        # Preserve the primary ID for backward compatibility.
        # Prefer an evidence ID newly presented during this turn.
        context_evidence_id = next(
            (
                eid for eid in presented_evidence_ids
                if eid not in previous
            ),
            presented_evidence_ids[0],
        )

    if (
        state.content_version == "case001_1120"
        and context_evidence_id is not None
    ):
        from crimescene.chat.npc_evidence_dialogue import (
            build_evidence_dialogue_context,
        )

        evidence_options["evidence_dialogue"] = (
            build_evidence_dialogue_context(
                before=state,
                after=event.state,
                character_id=active_npc,
                evidence_id=context_evidence_id,
                presentation_created=event.presentation_created,
                **(
                    {
                        "secondary_evidence_id": next(
                            eid for eid in presented_evidence_ids
                            if eid != context_evidence_id
                        )
                    }
                    if len(presented_evidence_ids) == 2
                    else {}
                ),
            )
        )

    if presented_evidence_ids and contact_route_approved is True:
        from crimescene.scenario.e30_contact import (
            CONTACT_NPC, CONTACT_PAIR, meets_contact_requirements,
        )
        if (
            active_npc == CONTACT_NPC
            and frozenset(presented_evidence_ids) == CONTACT_PAIR
            and meets_contact_requirements(event.state)
            and CONTACT_PAIR.issubset(event.state.presented.get(CONTACT_NPC, ()))
        ):
            evidence_options["contact_acknowledged"] = True

    turn = run_npc_chat(
        dialogue_question,
        state=event.state,
        session_store=session_store,
        resources=resources,
        matched_topics=event.matched_topics,
        evidence_just_presented=event.presentation_created,
        **evidence_options,
    )

    # NPC가 실제 인용한 지식 카드만 공개 완료 처리한다.
    disclosed: list[str] = []
    next_state = event.state

    if turn.reply.grounded:
        approved_cards = select_authorized_npc_cards(
            resources.npc_cards,
            event.state,
            resources.evaluator,
            active_character_id=active_npc,
            matched_topics=event.matched_topics,
        )

        authorized_ids = {card.card_id for card in approved_cards}

        already_disclosed = set(event.state.disclosed_cards)

        # Fixed speech does not ordinarily expose the underlying card.
        # Counseling is an explicit progression contract requiring
        # the existing authorized card to be marked as disclosed.
        from crimescene.chat.npc_approved_responses import (
            COUNSELING_PUBLIC_IDS,
            authorized_responses,
        )
        from crimescene.chat.npc_verified_quotes import (
            parse_canonical_quotes,
        )

        disclosure_sources = list(turn.reply.source_ids)

        if (
            active_npc == "C05"
            and event.state.current_chapter == "CH02"
            and tuple(turn.reply.source_ids) == COUNSELING_PUBLIC_IDS
            and "K-C05-05" in authorized_ids
        ):
            permitted = authorized_responses(
                getattr(resources, "approved_responses", ()),
                event.state,
                active_npc,
                event.matched_topics,
            )

            expected = tuple(
                (response.source_id, response.text)
                for response in permitted
                if response.intent == "COUNSELING_INTERVIEW"
            )

            actual = tuple(
                (item.source_id, item.quote)
                for item in parse_canonical_quotes(
                    turn.reply.text,
                    turn.reply.source_ids,
                )
            )

            if (
                tuple(source_id for source_id, _ in expected)
                == COUNSELING_PUBLIC_IDS
                and actual == expected
            ):
                disclosure_sources.append("K-C05-05")

        for source_id in disclosure_sources:
            if source_id not in authorized_ids:
                continue

            if source_id in already_disclosed:
                continue

            disclosed.append(source_id)
            already_disclosed.add(source_id)

        if disclosed:
            next_state = GameState.model_validate(
                {
                    **event.state.model_dump(),
                    "disclosed_cards": [
                        *event.state.disclosed_cards,
                        *disclosed,
                    ],
                    "revision": event.state.revision + 1,
                }
            )

    # Comparison requests return earlier and cannot create
    # acknowledgement flags. Persist with the grounded turn.
    if presented_evidence_id == "E01" and not presented_evidence_ids:
        from crimescene.chat.npc_approved_responses import (
            record_e01_acknowledgement,
        )

        next_state = record_e01_acknowledgement(
            next_state,
            character_id=active_npc,
            presented_evidence_id=presented_evidence_id,
            reply=turn.reply,
            responses=getattr(
                resources, "approved_responses", ()
            ),
        )

    from crimescene.scenario.dialogue_driven_policy import (
        record_verified_alibi,
    )

    next_state = record_verified_alibi(
        next_state,
        character_id=active_npc,
        reply=turn.reply,
        responses=getattr(
            resources, "approved_responses", ()
        ),
        evidence_turn=bool(
            presented_evidence_id or presented_evidence_ids
        ),
    )

    return Case001DialogueResult(
        turn=turn,
        state=next_state,
        presentation_created=event.presentation_created,
        trigger_ids=event.trigger_ids,
        disclosed_card_ids=tuple(disclosed),
    )
