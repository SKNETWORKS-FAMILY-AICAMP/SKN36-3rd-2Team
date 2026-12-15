
"""Issue #23 - NPC RAG, Ollama, 출력 검증 및 세션 저장 통합."""

import json
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from crimescene.chat.llm_turn_budget import track_openai_turn
from crimescene.chat.llm_client import (
    LLMProviderError,
    generate_npc_json,
)
from crimescene.chat.npc_conversation_memory import (
    build_revalidated_repeat_output,
    is_allowed_contextual_repeat,
)
from crimescene.chat.npc_dialogue_intent import build_npc_intent_prompt
from crimescene.chat.npc_dynamic_persona import build_dynamic_npc_prompt
from crimescene.chat.npc_emotional_state import (
    build_npc_emotion_prompt,
    derive_npc_emotional_state,
)
from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
    build_evidence_dialogue_prompt,
)
from crimescene.chat.npc_fallback import (
    FallbackReason,
    fallback_display,
    persona_fallback_enabled,
    report_fallback,
)
from crimescene.chat.npc_generative_storage import (
    generative_enabled,
    pack_verified_display,
    signing_key_configured,
)
from crimescene.chat.npc_generative_synthesis import (
    propose_synthesis,
    generate_character_verdict,
)
from crimescene.chat.npc_generative_validator import verify_synthesis
from crimescene.chat.npc_history_context import (
    build_contextual_npc_reply_plan,
)
from crimescene.chat.npc_input_security import protected_request
from crimescene.chat.npc_evidence_memory import (
    build_last_evidence_reply,
    is_last_evidence_question,
)
from crimescene.chat.npc_memory_recall import (
    build_memory_recall_from_history,
    is_memory_recall_question,
)
from crimescene.chat.npc_natural_reply import (
    LEGACY_HEADER,
    render_npc_speech,
)
from crimescene.chat.npc_pilot_speech import (
    pilot_speech_enabled,
    render_pilot_speech,
)
from crimescene.chat.npc_pressure_dialogue import (
    build_pressure_reply,
    is_generic_pressure_question,
    pressure_dialogue_enabled,
)
from crimescene.chat.npc_question_normalization import (
    RELATION_QUESTION,
    normalize_npc_question,
)
from crimescene.chat.npc_rag_service import (
    NPCRAGResources,
    prepare_npc_chat_rag,
)
from crimescene.chat.npc_reaction import (
    build_npc_reaction_prompt,
    detect_npc_reaction,
)
from crimescene.chat.npc_relevance_guard import (
    RelevanceDecision,
    judge_reply_relevance,
)
from crimescene.chat.npc_semantic_memory import (
    build_semantic_memory_from_history,
)
from crimescene.chat.npc_semantic_router import (
    SemanticRoute,
    build_semantic_search_suffix,
    build_semantic_social_reply,
    classify_semantic_route,
    resolve_semantic_followup,
    semantic_enabled,
    semantic_state_allowed,
    smalltalk_followup_sources,
)
from crimescene.chat.npc_session import (
    MAX_MESSAGE_LENGTH,
    NPCExchange,
    NPCSessionStore,
)
from crimescene.chat.npc_social_dialogue import (
    build_safe_social_reply,
    match_safe_social_intent,
)
from crimescene.chat.npc_source_speech import (
    name_requested,
    render_persona_speech,
    render_source_speech,
    select_identity_quote,
    source_speech_enabled,
)
from crimescene.retriever.npc_output_guard import (
    NPCGroundedReply,
    run_grounded_npc_response,
)
from crimescene.retriever.npc_response_gate import (
    FALLBACK_REPLY,
    NPCReplyPlan,
)
from crimescene.scenario.schemas.game_state import GameState


@dataclass(frozen=True, slots=True)
class NPCChatTurn:
    """검증된 NPC 대화 및 화면 표시 결과."""

    character_id: str
    reply: NPCGroundedReply
    exchange: NPCExchange
    display_text: str = ""


@track_openai_turn
def run_npc_chat(
    query: str,
    *,
    state: GameState,
    session_store: NPCSessionStore,
    resources: NPCRAGResources,
    generate: Callable[
        [list[dict[str, str]]],
        str,
    ] = generate_npc_json,
    matched_topics: Iterable[str] = (),
    evidence_just_presented: bool = False,
    evidence_dialogue: EvidenceDialogueContext | None = None,
    contact_acknowledged: bool = False,
) -> NPCChatTurn:
    """NPC 질문 처리부터 검증된 응답 저장까지 실행한다.

    보안 순서:
        1. 현재 NPC 기반 RAG 검색
        2. 접근 권한 검증 결과 확인
        3. Ollama 응답 생성
        4. 승인된 원문 인용 검증
        5. NPC 전환 및 GameState 변경 재확인
        6. 검증된 결과만 세션에 저장
    """

    # ==================================================
    # 1. 입력 검증
    # ==================================================

    if not isinstance(state, GameState):
        raise TypeError("GameState가 필요합니다.")

    if not isinstance(session_store, NPCSessionStore):
        raise TypeError("NPCSessionStore가 필요합니다.")

    if not callable(generate):
        raise TypeError("LLM 생성 함수가 필요합니다.")

    if not isinstance(evidence_just_presented, bool):
        raise TypeError(
            "증거 제시 상태가 올바르지 않습니다."
        )

    if isinstance(matched_topics, (str, bytes)):
        raise TypeError(
            "질문 주제는 문자열 목록이어야 합니다."
        )

    topics = tuple(matched_topics)

    if evidence_dialogue is not None:
        if not isinstance(evidence_dialogue, EvidenceDialogueContext):
            raise TypeError("Invalid evidence dialogue context")

        evidence_dialogue.validate(
            state,
            session_store.get_active_npc(state),
        )

        if (
            evidence_dialogue.first_presentation
            != evidence_just_presented
        ):
            raise PermissionError("Presentation status mismatch")

    if contact_acknowledged is True:
        from crimescene.scenario.e30_contact import (
            CONTACT_NPC, CONTACT_PAIR, meets_contact_requirements,
        )
        if (
            evidence_dialogue is None or evidence_dialogue.comparison_only
            or evidence_dialogue.character_id != CONTACT_NPC
            or frozenset(evidence_dialogue.evidence_ids) != CONTACT_PAIR
            or not meets_contact_requirements(state)
            or not CONTACT_PAIR.issubset(state.presented.get(CONTACT_NPC, ()))
        ):
            raise PermissionError("Invalid contact acknowledgement")

    evidence_turn = (
        evidence_just_presented
        or evidence_dialogue is not None
    )

    initial_revision = state.revision
    fallback_reason = FallbackReason.NO_AUTHORIZED_CONTEXT

    def render_contextual_fallback(character_id, **kwargs):
        from crimescene.chat.npc_fallback import (
            adaptive_refusal_enabled,
        )

        # Keep grounded/approved dialogue and protected-request refusals intact.
        if (
            contact_acknowledged is True and character_id == "C08"
            and fallback_reason not in {FallbackReason.PROTECTED_REQUEST, FallbackReason.PROVIDER_ERROR}
        ):
            from crimescene.chat.npc_fallback import CONTACT_ACKNOWLEDGEMENT
            return CONTACT_ACKNOWLEDGEMENT

        if kwargs.get("enabled") and not evidence_turn:
            from crimescene.chat.npc_fallback import material_question_guidance

            material = material_question_guidance(
                state, character_id, kwargs.get("question", query), fallback_reason,
            )
            if material is not None:
                return material

        if adaptive_refusal_enabled() and kwargs.get("enabled"):
            history = session_store.get_history(
                state, character_id
            )

            kwargs["reason"] = fallback_reason
            kwargs["recent_displays"] = tuple(
                exchange.display_text or exchange.npc_message
                for exchange in history[-12:]
            )

        return fallback_display(character_id, **kwargs)


    if not isinstance(query, str):
        raise TypeError("Invalid player question")

    if not query.strip() or len(query.strip()) > MAX_MESSAGE_LENGTH:
        raise ValueError("Invalid player question")

    # Independent of the semantic feature flag.
    # Evidence presentation never bypasses this boundary.
    if semantic_state_allowed(state) and protected_request(query):
        character_id = session_store.get_active_npc(state)

        if character_id not in state.unlocked_characters:
            raise PermissionError("NPC unavailable")

        fallback_reason = FallbackReason.PROTECTED_REQUEST
        report_fallback(
            character_id, FallbackReason.PROTECTED_REQUEST
        )

        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )

        if (
            state.revision != initial_revision
            or session_store.get_active_npc(state) != character_id
        ):
            raise RuntimeError("NPC state changed")

        display_text = render_contextual_fallback(
            character_id, enabled=persona_fallback_enabled(), question=query,
        )
        exchange = session_store.append_verified_exchange(
            state,
            character_id,
            user_message=query,
            reply=reply,
            display_text=display_text,
        )

        return NPCChatTurn(
            character_id=character_id,
            reply=reply,
            exchange=exchange,
            display_text=display_text,
        )

    # Approved public fact: independent of RAG ranking and
    # previous evidence conversation restoration.
    if semantic_state_allowed(state):
        from crimescene.chat.npc_approved_responses import (
            FIELD_RECORD_PUBLIC_ID,
            is_field_record_question,
            authorized_responses,
            bind_approved_responses,
            approved_response_fallback,
        )
        from crimescene.chat.npc_fallback import LAST_SEEN_UNCERTAINTY, SCHEDULE_UNCERTAINTY
        from crimescene.chat.npc_question_normalization import (
            ALIBI_QUESTION,
            RELATION_QUESTION,
            is_last_seen_question,
            is_night_location_alias,
            is_schedule_knowledge_question,
            is_victim_relationship_question,
        )

        public_npc = session_store.get_active_npc(state)
        field_record = not evidence_turn and public_npc == "C05" and is_field_record_question(query)
        last_seen = not evidence_turn and is_last_seen_question(query)
        initial_sighting_alibi = (
            last_seen
            and state.npc_stages.get(public_npc, 1) == 1
            and not {"E28", "E29"}.intersection(state.presented.get(public_npc, ()))
        )
        initial_alibi = (
            not evidence_turn
            and public_npc == "C02"
            and state.current_chapter == "CH01"
            and (is_night_location_alias(query) or initial_sighting_alibi)
        )
        relationship = (
            not evidence_turn and public_npc == "C09"
            and is_victim_relationship_question(query)
        )
        sighting_guard = (
            last_seen and public_npc in LAST_SEEN_UNCERTAINTY
            and public_npc in state.unlocked_characters
            and state.current_chapter in state.unlocked_chapters
        )
        # Only a real, collected and previously presented E01 may authorize
        # this narrow question. Read-only comparisons never create grants.
        schedule_item = state.evidence.get("E01")
        schedule_ack = (
            public_npc == "C01" and state.current_chapter == "CH01"
            and public_npc in state.unlocked_characters
            and state.current_chapter in state.unlocked_chapters
            and is_schedule_knowledge_question(query)
            and schedule_item is not None
            and schedule_item.stage in {"found", "resolved"}
            and "E01" in state.presented.get("C01", ())
            and (
                not evidence_turn
                or (evidence_dialogue is not None and evidence_dialogue.evidence_ids == ("E01",))
            )
        )
        if field_record or initial_alibi or relationship or sighting_guard or schedule_ack:
            fixed_question = (
                ALIBI_QUESTION if initial_alibi
                else RELATION_QUESTION if relationship
                else query
            )
            fixed_intent = (
                "FIELD_RECORD" if field_record else "ALIBI" if initial_alibi
                else "RELATIONSHIP" if relationship else "E01_ACK" if schedule_ack
                else "LAST_SEEN"
            )
            permitted = authorized_responses(
                getattr(resources, "approved_responses", ()),
                state,
                public_npc,
                topics,
            )

            selected = tuple(
                response
                for response in permitted
                if (
                    response.source_id == FIELD_RECORD_PUBLIC_ID
                    if field_record else (
                        response.intent == fixed_intent
                        and (
                            not schedule_ack or (
                                response.source_id == "PUBLIC-TRG-1120-014-E01"
                                and response.mandatory is True
                            )
                        )
                    )
                )
            )

            if len(selected) > 1 and field_record:
                raise PermissionError(
                    "Ambiguous public field record"
                )

            if len(selected) == 1:
                fixed_plan = bind_approved_responses(
                    NPCReplyPlan(
                        False, FALLBACK_REPLY, (), ()
                    ),
                    selected,
                    question=fixed_question,
                    system_prompt="Approved NPC speech",
                )

                verified = approved_response_fallback(
                    fixed_plan, selected, fixed_question
                )

                if (
                    verified is None
                    or verified.display_text != selected[0].text
                ):
                    raise PermissionError(
                        "Invalid public field record"
                    )

                if not signing_key_configured():
                    raise LLMProviderError(
                        "NPC 대화 서비스 설정을 확인해 주세요.",
                        status_code=503,
                    )

                if (
                    state.revision != initial_revision
                    or session_store.get_active_npc(state) != public_npc
                ):
                    raise RuntimeError("NPC state changed")

                reply = verified.canonical_reply

                stored = pack_verified_display(
                    verified,
                    character_id=public_npc,
                    binding=(
                        state.session_id,
                        state.revision,
                        query.strip(),
                    ),
                )

                exchange = session_store.append_verified_exchange(
                    state,
                    public_npc,
                    user_message=query,
                    reply=reply,
                    display_text=stored,
                )

                return NPCChatTurn(
                    character_id=public_npc,
                    reply=reply,
                    exchange=exchange,
                    display_text=verified.display_text,
                )

            if sighting_guard or schedule_ack:
                # No uniquely authorized claim: never promote a title or
                # the speaker's own location into a factual witness claim.
                if (
                    state.revision != initial_revision
                    or session_store.get_active_npc(state) != public_npc
                ):
                    raise RuntimeError("NPC state changed")
                reply = NPCGroundedReply(
                    text=FALLBACK_REPLY, source_ids=(), grounded=False,
                )
                display_text = (
                    SCHEDULE_UNCERTAINTY if schedule_ack
                    else LAST_SEEN_UNCERTAINTY[public_npc]
                )
                exchange = session_store.append_verified_exchange(
                    state, public_npc, user_message=query,
                    reply=reply, display_text=display_text,
                )
                return NPCChatTurn(
                    character_id=public_npc, reply=reply,
                    exchange=exchange, display_text=display_text,
                )

    # Only enable the combination reaction on a release that
    # contains the new explicitly approved departure speech.
    if (
        evidence_dialogue is not None
        and semantic_state_allowed(state)
        and any(
            item.intent == "DEPARTURE_INTERVIEW"
            for item in getattr(
                resources, "approved_responses", ()
            )
        )
    ):
        from crimescene.chat.npc_fallback import (
            academic_combination_refusal,
        )

        refusal = academic_combination_refusal(
            state, evidence_dialogue
        )

        if refusal is not None:
            character_id = evidence_dialogue.character_id
            evidence_dialogue.validate(state, character_id)

            if (
                state.revision != initial_revision
                or session_store.get_active_npc(state)
                != character_id
            ):
                raise RuntimeError("NPC state changed")

            reply = NPCGroundedReply(
                text=FALLBACK_REPLY,
                source_ids=(),
                grounded=False,
            )

            exchange = session_store.append_verified_exchange(
                state,
                character_id,
                user_message=query,
                reply=reply,
                display_text=refusal,
            )

            return NPCChatTurn(
                character_id=character_id,
                reply=reply,
                exchange=exchange,
                display_text=refusal,
            )

    # ==================================================
    # 2. 안전한 일상 대화 처리
    # ==================================================

    # 증거를 제시한 턴은 반드시 RAG 경로로 처리
    # Restore explicitly named, previously presented evidence.
    # Retrieval context only; never grant new access.
    if not evidence_turn and semantic_state_allowed(state):
        from crimescene.chat.npc_evidence_dialogue import PROTECTED_EVIDENCE

        active_npc = session_store.get_active_npc(state)
        rules = getattr(resources, "evidence_rules", {})
        normalized = "".join(query.split()).casefold()
        matched = []

        for eid in state.presented.get(active_npc, []):
            if eid in PROTECTED_EVIDENCE:
                continue

            rule = rules.get(eid)
            item = state.evidence.get(eid)

            if rule is None or item is None:
                continue

            if item.stage not in {"found", "resolved"}:
                continue

            title = "".join(rule.name.split()).casefold()

            if title and title in normalized:
                matched.append(eid)

        if len(matched) == 1:
            evidence_dialogue = EvidenceDialogueContext(
                session_id=state.session_id,
                character_id=active_npc,
                evidence_id=matched[0],
                revision=state.revision,
                first_presentation=False,
            )
            evidence_dialogue.validate(state, active_npc)
            evidence_turn = True

    if (
        not evidence_turn
        and semantic_state_allowed(state)
        and generative_enabled(state.session_id)
        and not is_memory_recall_question(query)
        and not is_last_evidence_question(query)
        and resources is not None
        and getattr(resources, "documents", ())
    ):
        from crimescene.chat.npc_conversation_context import (
            restore_evidence_followup,
            is_targeted_evidence_followup,
        )

        active_npc = session_store.get_active_npc(state)

        from crimescene.chat.npc_evidence_recovery import (
            restore_presented_schedule,
            supports_schedule_recovery,
        )

        presentation_anchor = session_store.get_presentation_anchor(state, active_npc)
        presented_recovery = restore_presented_schedule(
            query, state=state, character_id=active_npc,
            history=session_store.get_history(state, active_npc),
            anchor=presentation_anchor,
            resources=resources,
        )

        if (
            supports_schedule_recovery(resources)
            and (presentation_anchor is None or presentation_anchor.evidence_ids == ("E01",))
            and active_npc == "C01"
        ):
            # A rejected explicit anchor must not fall back to an older topic.
            recovered = presented_recovery
        else:
            recovered = restore_evidence_followup(
                query, state=state, character_id=active_npc,
                history=(
                    session_store.get_memory_history(state, active_npc, question=query)
                    if is_targeted_evidence_followup(query)
                    else session_store.get_history(state, active_npc)
                ),
                documents=resources.documents, evaluator=resources.evaluator,
            )

        if recovered is not None:
            evidence_dialogue = recovered
            evidence_turn = True

    social_intent = (
        None
        if evidence_turn
        else match_safe_social_intent(query)
    )

    recall_requested = (
        state.case_id == "CASE-001"
        and state.content_version == "case001_1120"
        and not evidence_turn
        and (
            is_memory_recall_question(query)
            or is_last_evidence_question(query)
        )
    )

    pressure_requested = (
        not evidence_turn
        and pressure_dialogue_enabled(state)
        and is_generic_pressure_question(query)
    )

    if (
        social_intent is not None
        or recall_requested
        or pressure_requested
    ):
        character_id = session_store.get_active_npc(state)

        if character_id is None:
            raise PermissionError(
                "현재 선택된 NPC가 없습니다."
            )

        history = session_store.get_history(
            state,
            character_id,
        )

        if pressure_requested:
            emotion = derive_npc_emotional_state(
                query,
                state=state,
                character_id=character_id,
                history=history,
                evidence_just_presented=False,
            )

            social_text = build_pressure_reply(
                query,
                state=state,
                character_id=character_id,
                emotion=emotion,
            )

        elif recall_requested and is_last_evidence_question(query):
            social_text = build_last_evidence_reply(
                state,
                character_id,
                query,
                *session_store.get_last_presentation_record(
                    state, character_id
                ),
            ) or FALLBACK_REPLY

        elif recall_requested:
            social_text = (
                build_memory_recall_from_history(
                    character_id,
                    query,
                    history,
                    current_revision=state.revision,
                )
                or FALLBACK_REPLY
            )

        else:
            reaction = detect_npc_reaction(
                query,
                character_id=character_id,
                state=state,
                history=history,
            )

            social_text = build_safe_social_reply(
                character_id,
                query,
                repeated=reaction.mode == "repeated",
            )

        reply = NPCGroundedReply(
            text=social_text,
            source_ids=(),
            grounded=False,
        )

        if state.revision != initial_revision:
            raise RuntimeError(
                "대화 처리 중 GameState가 변경됐습니다."
            )

        if session_store.get_active_npc(state) != character_id:
            raise RuntimeError(
                "대화 처리 중 NPC가 변경됐습니다."
            )

        exchange = session_store.append_verified_exchange(
            state,
            character_id,
            user_message=query,
            reply=reply,
        )

        return NPCChatTurn(
            character_id=character_id,
            reply=reply,
            exchange=exchange,
            display_text=social_text,
        )

    # ==================================================
    # 3. Hybrid RAG 검색 및 권한 검증
    # ==================================================

    # Independently approved fixed speech needs no generation.
    # Keep the existing E01 document recovery path unchanged.
    if (
        evidence_dialogue is not None
        and not evidence_dialogue.comparison_only
        and semantic_state_allowed(state)
    ):
        from crimescene.chat.npc_approved_responses import (
            approved_response_fallback,
            authorized_responses,
            bind_approved_responses,
            evidence_response_intent,
        )
        from crimescene.chat.npc_claim_contract_guard import (
            FIXED_EVIDENCE_SOURCE_IDS,
            validate_fixed_evidence_claims,
        )
        from crimescene.chat.npc_input_security import (
            history_question_allowed,
        )

        fixed_character = session_store.get_active_npc(state)

        evidence_dialogue.validate(state, fixed_character)

        release_responses = getattr(
            resources, "approved_responses", ()
        )

        if (
            isinstance(release_responses, tuple)
            and release_responses
            and history_question_allowed(query)
        ):
            permitted = authorized_responses(
                release_responses,
                state,
                fixed_character,
                topics,
            )

            fixed_intent = evidence_response_intent(
                evidence_dialogue,
                permitted,
            )

            from crimescene.chat.npc_reviewed_dialogue_display import (
                is_e01_meeting_confirmation,
            )

            exact_schedule_ack = (
                fixed_character == "C01"
                and state.current_chapter == "CH01"
                and evidence_dialogue.evidence_ids == ("E01",)
                and is_e01_meeting_confirmation(query)
            )

            selected_fixed = tuple(
                response
                for response in permitted
                if response.intent == fixed_intent
                and (
                    response.source_id in FIXED_EVIDENCE_SOURCE_IDS
                    or (
                        exact_schedule_ack
                        and response.source_id == "PUBLIC-TRG-1120-014-E01"
                        and response.mandatory is True
                    )
                )
            )

            if selected_fixed:
                from crimescene.chat.npc_approved_responses import (
                    COUNSELING_PUBLIC_IDS,
                )

                selected_ids = tuple(
                    item.source_id for item in selected_fixed
                )

                if fixed_intent == "COUNSELING_INTERVIEW":
                    if selected_ids != COUNSELING_PUBLIC_IDS:
                        raise PermissionError(
                            "Incomplete counseling speech contract"
                        )
                elif len(selected_fixed) != 1:
                    raise PermissionError(
                        "Ambiguous fixed speech contract"
                    )

                fixed_plan = bind_approved_responses(
                    NPCReplyPlan(
                        False, FALLBACK_REPLY, (), ()
                    ),
                    selected_fixed,
                    question=query,
                    system_prompt="Approved NPC speech",
                    evidence_dialogue=evidence_dialogue,
                )

                fixed_verified = approved_response_fallback(
                    fixed_plan,
                    selected_fixed,
                    query,
                    evidence_dialogue=evidence_dialogue,
                )

                requirements = tuple(
                    (
                        response.source_id,
                        response.text,
                        response.mandatory,
                    )
                    for response in selected_fixed
                )

                if (
                    fixed_verified is None
                    or (
                        exact_schedule_ack
                        and fixed_verified.display_text != selected_fixed[0].text
                    )
                    or not validate_fixed_evidence_claims(
                        fixed_verified.display_text,
                        requirements,
                    )
                ):
                    raise PermissionError(
                        "Invalid fixed speech contract"
                    )

                if not signing_key_configured():
                    raise LLMProviderError(
                        "NPC 대화 서비스 설정을 확인해 주세요.",
                        status_code=503,
                    )

                if (
                    state.revision != initial_revision
                    or session_store.get_active_npc(state)
                    != fixed_character
                ):
                    raise RuntimeError("NPC state changed")

                reply = fixed_verified.canonical_reply

                stored_display = pack_verified_display(
                    fixed_verified,
                    character_id=fixed_character,
                    binding=(
                        state.session_id,
                        state.revision,
                        query.strip(),
                    ),
                )

                exchange = session_store.append_verified_exchange(
                    state,
                    fixed_character,
                    user_message=query,
                    reply=reply,
                    display_text=stored_display,
                )

                logging.getLogger(__name__).warning(
                    "NPC_GENERATIVE_PATH path=APPROVED_FIXED npc=%s",
                    fixed_character,
                )

                return NPCChatTurn(
                    character_id=fixed_character,
                    reply=reply,
                    exchange=exchange,
                    display_text=fixed_verified.display_text,
                )

    # Keep evidence presentation and exact public identity
    # handling on the existing, independently verified paths.
    comparison_turn = (
        evidence_dialogue is not None
        and evidence_dialogue.comparison_only
        and not evidence_just_presented
    )

    # E01 single presentations may use grounded synthesis.
    # Presentation authorization and progression remain unchanged.
    schedule_presentation_turn = (
        state.content_version == "case001_1120"
        and state.current_chapter == "CH01"
        and evidence_dialogue is not None
        and not evidence_dialogue.comparison_only
        and evidence_dialogue.evidence_ids == ("E01",)
    )

    natural_evidence_routes = {
        "C04": {frozenset({"E01"}), frozenset({"E04", "E05"})},
        "C06": {frozenset({"E02"})},
        "C08": {frozenset({"E04"}), frozenset({"E16"})},
    }

    natural_evidence_turn = (
        semantic_state_allowed(state)
        and state.current_chapter in {"CH01", "CH02"}
        and evidence_dialogue is not None
        and not evidence_dialogue.comparison_only
        and frozenset(evidence_dialogue.evidence_ids)
        in natural_evidence_routes.get(
            evidence_dialogue.character_id, set()
        )
    )

    generative_active = (
        generative_enabled(state.session_id)
        and semantic_state_allowed(state)
        and (
            not evidence_turn
            or comparison_turn
            or schedule_presentation_turn
            or natural_evidence_turn
        )
        and not name_requested(query)
    )

    # Semantic routing and synthesis are complementary.
    # The router classifies intent; it does not grant access.
    semantic_active = (
        semantic_enabled()
        and semantic_state_allowed(state)
        and not evidence_turn
    )

    semantic_route = SemanticRoute.INVESTIGATION
    semantic_suffix = ""

    if semantic_active:
        if (
            not isinstance(query, str)
            or not query.strip()
            or len(query.strip()) > MAX_MESSAGE_LENGTH
        ):
            raise ValueError("Invalid player question")

        character_id = session_store.get_active_npc(state)

        if character_id not in state.unlocked_characters:
            raise PermissionError("NPC unavailable")

        history = session_store.get_history(
            state,
            character_id,
        )

        # The input security gate has already run.
        # Only strict public name/job questions use this route.
        if source_speech_enabled() and name_requested(query):
            semantic_route = SemanticRoute.IDENTITY
        else:
            semantic_route = classify_semantic_route(
                query,
                history,
                current_revision=state.revision,
            )

        semantic_route = resolve_semantic_followup(
            semantic_route,
            history,
            current_revision=state.revision,
            question=query,
        )

        previous_reply = None

        if history:
            previous = history[-1]

            if (
                type(previous.state_revision) is int
                and 0 <= previous.state_revision <= state.revision
                and not previous.source_ids
            ):
                previous_reply = previous.npc_message

        semantic_mood = None

        if semantic_route is SemanticRoute.PRESSURE:
            semantic_mood = derive_npc_emotional_state(
                query,
                state=state,
                character_id=character_id,
                history=history,
                evidence_just_presented=False,
            ).mood

        social_reply = build_semantic_social_reply(
            character_id,
            semantic_route,
            previous_reply=previous_reply,
            mood=semantic_mood,
        )

        # Personal questions may have approved profile facts.
        # Do not terminate them with a generic social refusal.
        if (
            generative_active
            and semantic_route is SemanticRoute.PERSONAL
        ):
            social_reply = None

        if semantic_route in {
            SemanticRoute.RECALL_FIRST,
            SemanticRoute.RECALL_LAST,
        }:
            social_reply = build_semantic_memory_from_history(
                character_id,
                history,
                kind=(
                    "first"
                    if semantic_route is SemanticRoute.RECALL_FIRST
                    else "last"
                ),
                current_revision=state.revision,
            ) or FALLBACK_REPLY

        if (
            social_reply is not None
            or semantic_route is SemanticRoute.BLOCKED
        ):
            answer = (
                social_reply
                if social_reply is not None
                else FALLBACK_REPLY
            )

            if (
                state.revision != initial_revision
                or session_store.get_active_npc(state)
                != character_id
            ):
                raise RuntimeError("NPC state changed")

            reply = NPCGroundedReply(
                text=answer,
                source_ids=(),
                grounded=False,
            )

            exchange = session_store.append_verified_exchange(
                state,
                character_id,
                user_message=query,
                reply=reply,
            )

            return NPCChatTurn(
                character_id=character_id,
                reply=reply,
                exchange=exchange,
                display_text=answer,
            )

        semantic_suffix = build_semantic_search_suffix(
            semantic_route,
            history,
            current_revision=state.revision,
        )

    smalltalk_source_ids = ()

    if (
        generative_active
        and semantic_active
        and not evidence_turn
        and semantic_route in {
            SemanticRoute.ELABORATE,
            SemanticRoute.FOLLOW_UP,
            SemanticRoute.INVESTIGATION,
            SemanticRoute.PERSONAL,
        }
    ):
        smalltalk_source_ids = smalltalk_followup_sources(
            query,
            history,
            character_id=character_id,
            current_revision=state.revision,
        )

    smalltalk_only = (
        generative_active
        and semantic_active
        and not evidence_turn
        and (
            semantic_route is SemanticRoute.PERSONAL
            or bool(smalltalk_source_ids)
        )
    )

    rag_result = prepare_npc_chat_rag(
        query,
        **(
            {"smalltalk_only": True}
            if smalltalk_only else {}
        ),
        **(
            {"smalltalk_source_ids": smalltalk_source_ids}
            if smalltalk_source_ids else {}
        ),
        state=state,
        session_store=session_store,
        resources=resources,
        matched_topics=topics,
        **(
            {"include_authorized_catalog": True}
            if generative_active else {}
        ),
        **(
            {"semantic_vector_suffix": semantic_suffix}
            if semantic_suffix else {}
        ),
        **(
            {"evidence_dialogue": evidence_dialogue}
            if evidence_dialogue is not None else {}
        ),
        **(
            {"use_memory_context": True}
            if (
                state.content_version == "case001_1120"
                and not evidence_turn
            )
            else {}
        ),
    )

    character_id = rag_result.character_id
    plan = rag_result.reply_plan

    if evidence_dialogue is not None:
        evidence_dialogue.validate(state, character_id)

    if not isinstance(plan, NPCReplyPlan):
        raise TypeError("NPCReplyPlan이 필요합니다.")

    # ==================================================
    # 4. Ollama 호출 및 근거 인용 검증
    # ==================================================

    emotion = None
    cached_output = None
    identity_selection = None

    if (
        state.content_version == "case001_1120"
        and (
            not evidence_just_presented
            or evidence_dialogue is not None
        )
        and plan.can_call_llm
    ):
        emotion = derive_npc_emotional_state(
            query,
            state=state,
            character_id=character_id,
            history=rag_result.history,
            evidence_just_presented=evidence_turn,
        )

    if generative_active:
        logging.getLogger(__name__).warning(
            "NPC_GENERATIVE_CONTEXT allowed=%s sources=%d",
            plan.can_call_llm,
            len(plan.source_ids),
        )

    if plan.can_call_llm:
        context = plan.authorized_context

        if context is None:
            raise RuntimeError(
                "검증된 RAG 컨텍스트가 없습니다."
            )

        # 기존 검증된 대화 이력 연결
        contextual_plan = build_contextual_npc_reply_plan(
            plan,
            rag_result.history,
            current_revision=state.revision,
            **(
                {
                    "generative_history": True,
                    "history_binding": (
                        state.session_id,
                        character_id,
                    ),
                }
                if generative_active else {}
            ),
        )

        reaction_prompt = build_npc_reaction_prompt(
            query,
            character_id=character_id,
            state=state,
            history=rag_result.history,
            evidence_just_presented=evidence_just_presented,
        )

        if len(contextual_plan.messages) != 2:
            raise ValueError(
                "NPC 메시지 형식이 올바르지 않습니다."
            )

        system_message, user_message = (
            contextual_plan.messages
        )

        if (
            system_message.get("role") != "system"
            or user_message.get("role") != "user"
        ):
            raise ValueError(
                "NPC 메시지 역할이 올바르지 않습니다."
            )

        # Apply expanded persona guidance only after RAG authorization.
        persona_suffix = ""

        if state.content_version == "case001_1120":
            persona_suffix = "\n\n" + build_dynamic_npc_prompt(
                state=state,
                character_id=character_id,
            )

        intent_suffix = ""

        if state.content_version == "case001_1120":
            intent_suffix = "\n\n" + build_npc_intent_prompt(
                query,
                evidence_just_presented=evidence_turn,
            )

        if semantic_active:
            intent_suffix += (
                "\n\n[SEMANTIC DIALOGUE]\n"
                f"질문 의미: {semantic_route.value}\n"
                "표현이 달라도 질문의 실제 의미를 이해한다.\n"
                "복합 질문에서는 승인 근거로 답할 수 있는 부분만 답한다.\n"
                "근거가 없는 부분을 추측하거나 무관한 인용으로 채우지 않는다.\n"
                "character_claim은 인물의 승인된 주장으로 취급한다.\n"
                "인물의 주장을 객관적인 사건 사실로 확정하지 않는다.\n"
                "승인된 진술을 임의로 정정하거나 새 자백을 생성하지 않는다.\n"
                "마지막 연락, 대면, 목격 시점을 서로 구분한다.\n"
                "추가 설명은 직전 주제와 연결되는 새로운 원문을 선택한다.\n"
                "승인 근거에 없는 인물 관계와 감정을 추론하지 않는다."
            )

        if (
            semantic_active
            and semantic_route is SemanticRoute.PERSONAL
        ):
            intent_suffix += (
                "\n[PERSONAL CONVERSATION]\n"
                "질문에 관련된 공개 인물 정보부터 확인한다.\n"
                "승인된 취향, 취미, 일상 정보가 있으면 자연스럽게 답한다.\n"
                "개인적 질문이라는 이유만으로 거절하지 않는다.\n"
                "설정에 없는 취향, 가족, 경험은 만들어내지 않는다.\n"
                "사건 비밀과 일상적인 인물 정보는 구분한다."
            )

        evidence_suffix = ""

        if evidence_dialogue is not None:
            evidence_suffix = (
                "\n\n"
                + build_evidence_dialogue_prompt(
                    evidence_dialogue,
                    context,
                )
            )

        if natural_evidence_turn:
            evidence_suffix += (
                "\n\n[NPC PERSONAL KNOWLEDGE FIRST]\n"
                "\uc9c8\ubb38\uc5d0 \uad00\ub828\ub41c NPC \ubcf8\uc778\uc758 "
                "\uc2b9\uc778\ub41c \uc9c4\uc220\uc744 \uc6b0\uc120\ud55c\ub2e4.\n"
                "\ubb38\uc11c\ub97c \uadf8\ub300\ub85c \ub0ad\ub3c5\ud558\uc9c0 \uc54a\ub294\ub2e4.\n"
                "\ubb38\uc11c\uc758 \uae30\ub85d\uacfc \ubcf8\uc778\uc758 "
                "\uacbd\ud5d8\uc744 \uad6c\ubd84\ud55c\ub2e4.\n"
                "Never invent personal knowledge or new facts."
            )

        contextual_plan = replace(
            contextual_plan,
            messages=(
                {
                    **system_message,
                    "content": (
                        system_message["content"]
                        + "\n\n"
                        + reaction_prompt
                        + persona_suffix
                        + intent_suffix
                        + evidence_suffix
                        + (
                            "\n\n" + build_npc_emotion_prompt(emotion)
                            if emotion is not None
                            else ""
                        )
                    ),
                },
                user_message,
            ),
        )

        # Generative synthesis is independently guarded.
        # No rejected candidate is written to the session.
        if generative_active:
            if not signing_key_configured():
                raise LLMProviderError(
                    "NPC 대화 서비스 설정을 확인해 주세요.",
                    status_code=503,
                )

            partial_policy = (
                state.content_version == "case001_1120"
                and (
                    not evidence_turn
                    or (
                        evidence_dialogue is not None
                        and evidence_dialogue.comparison_only
                    )
                )
            )

            from crimescene.chat.npc_approved_responses import (
                approved_response_fallback,
            )
            approved_responses = getattr(resources, "approved_responses", ())
            approved_fallback = approved_response_fallback(
                contextual_plan, approved_responses, query,
                evidence_dialogue=evidence_dialogue,
            )
            from crimescene.chat.npc_evidence_recovery import schedule_fallback
            approved_fallback = schedule_fallback(
                contextual_plan, approved_fallback, state=state,
                character_id=character_id, comparison=evidence_dialogue,
                resources=resources,
            )
            approved_ids = (
                set(approved_fallback.canonical_reply.source_ids)
                if approved_fallback is not None
                else set()
            )

            claim_requirements = tuple(
                (
                    response.source_id,
                    response.text,
                    response.mandatory,
                )
                for response in approved_responses
                if response.source_id in approved_ids
            )

            from crimescene.chat.npc_question_normalization import (
                is_occupation_question,
            )

            profile_relationship_question = (
                not evidence_turn
                and normalize_npc_question(query) == RELATION_QUESTION
            )

            occupation_question = (
                not evidence_turn
                and is_occupation_question(query)
            )

            from crimescene.chat.npc_question_normalization import (
                ALIBI_QUESTION,
                ALIBI_ACTIVITY_QUESTION,
            )

            direct_claim_turn = (
                not evidence_turn
                and bool(claim_requirements)
                and normalize_npc_question(query) in {
                    RELATION_QUESTION,
                    ALIBI_QUESTION,
                    ALIBI_ACTIVITY_QUESTION,
                }
            )

            if claim_requirements:
                required_sources = [
                    {
                        "source_id": source_id,
                        "mandatory": mandatory,
                    }
                    for source_id, _, mandatory
                    in claim_requirements
                ]

                system, user = contextual_plan.messages

                contextual_plan = replace(
                    contextual_plan,
                    messages=(
                        {
                            **system,
                            "content": system["content"] + (
                                "\n\n[STORY CLAIM CONSTRAINTS]\n"
                                "승인 진술을 근거로 캐릭터의 말투와 "
                                "현재 문맥에 맞게 자연스럽게 답하세요.\n"
                                "mandatory=true인 진술은 모든 핵심 "
                                "사실을 유지해야 합니다.\n"
                                "거짓말이나 회피도 승인된 주장의 "
                                "의미를 변경하지 마세요.\n"
                                "mandatory=false인 진술은 질문과 "
                                "관련된 핵심 사실을 선택하세요.\n"
                                "원문을 그대로 읽을 필요는 없습니다.\n"
                                "대사에 반영한 사실의 출처를 "
                                "정확하게 인용하세요.\n"
                                "승인 진술 목록: "
                                + json.dumps(
                                    required_sources,
                                    ensure_ascii=False,
                                )
                            ),
                        },
                        user,
                    ),
                )

            if profile_relationship_question or occupation_question:
                system, user = contextual_plan.messages

                contextual_plan = replace(
                    contextual_plan,
                    messages=(
                        {
                            **system,
                            "content": system["content"] + (
                                (
                                    "\n\n[OCCUPATION ANSWER]\n"
                                    "현재 NPC 본인의 직업이나 담당 업무를 "
                                    "질문 시점에 맞게 먼저 설명한다. "
                                    "과거 직업과 현재 직책을 구분한다. "
                                    "다른 인물의 업무나 사건 행적은 "
                                    "직업 답변을 대신할 수 없다. "
                                    "승인된 업무 정보만 답한다."
                                )
                                if occupation_question else (
                                "\n\n[RELATIONSHIP ANSWER]\n"
                                "질문의 대상은 NPC와 신기범 사이의 관계다.\n"
                                "승인 진술에서 확인된 관계를 먼저 답한다.\n"
                                "업무, 동창, 과거 역할 등의 주체를 구분한다.\n"
                                "자신의 직책을 피해자의 직책처럼 설명하지 않는다.\n"
                                "관계가 명확하지 않다면 승인된 접점만 설명한다.\n"
                                "개인적인 친밀도나 감정을 추측하지 않는다.\n"
                                "직업 소개만으로 관계 질문을 답하지 않는다."
                                "내부 근거 부족이나 승인 정책을 말하지 않는다."
                                )
                            ),
                        },
                        user,
                    ),
                )

            from crimescene.chat.npc_conversation_context import (
                is_evidence_followup,
            )

            novelty_requested = (
                not evidence_just_presented
                and not claim_requirements
                and (
                    is_evidence_followup(query)
                    or (
                        semantic_active
                        and semantic_route in {
                            SemanticRoute.ELABORATE,
                            SemanticRoute.FOLLOW_UP,
                        }
                    )
                )
            )

            provider_failed = False
            provider_error_code = None

            def generate_and_verify(
                active_plan, *, history=rag_result.history
            ):
                nonlocal provider_failed, provider_error_code

                from crimescene.chat.npc_long_term_memory import (
                    long_term_memory_enabled,
                )

                if long_term_memory_enabled():
                    system_message, user_message = active_plan.messages

                    dialogue_policy = """

[NPC CONVERSATION MEMORY AND NATURAL DIALOGUE]

- 당신은 AI 상담사가 아니라 현재 사건의 등장인물이다.
- 현재 NPC의 성격, 직업, 말투, 관계 및 진술 정책을 유지한다.
- 현재 질문과 이전 대화의 연결 관계를 먼저 이해한다.
- 이전에 설명한 내용은 기억하되 불필요하게 반복하지 않는다.
- 대화 이력은 문맥이며 독립적인 사건 사실의 근거가 아니다.
- 현재 승인된 자료와 진술만 사건 사실의 근거로 사용한다.
- 질문의 시각, 인물, 장소, 행동, 사건을 서로 구분한다.
- 같은 문서에 있는 별개의 일정을 혼동하지 않는다.
- 예정된 일정과 실제 만남, 실제 상의 내용을 구분한다.
- 일정표를 읽고 답할 수 있는 내용은 직접 답한다.
- 구체적인 상의 내용이 확인되지 않더라도 확인된 일정은 설명한다.
- 답할 수 있는 부분이 있다면 전체 질문을 거절하지 않는다.
- 답변이 불가능한 부분은 등장인물의 말투로 자연스럽게 제한한다.
- 이미 답변한 질문을 다시 받으면 이전 대화를 인지하고 반응한다.
- 새로운 근거가 없다면 기존 사실을 자연스럽게 다시 설명해도 된다.
- 새 사실이 없는 상황에서 억지로 정보를 만들어 내지 않는다.
- 반복 질문이나 추궁에는 말투의 변화를 허용한다.
- 근거 없는 감정, 자백, 동기, 사건 관련 주장은 추가하지 않는다.
- 승인된 필수 진술과 시나리오상 거짓말은 유지한다.
- 비공개 정보와 내부 시스템 정보는 공개하지 않는다.
- 기존 JSON 출력 형식과 인용 규칙을 반드시 준수한다.
"""

                    if "[NPC CONVERSATION MEMORY AND NATURAL DIALOGUE]" not in system_message["content"]:
                        active_plan = replace(
                            active_plan,
                            messages=(
                                {
                                    **system_message,
                                    "content": (
                                        system_message["content"]
                                        + dialogue_policy
                                    ),
                                },
                                user_message,
                            ),
                        )

                try:
                    if novelty_requested and history:
                        system_message, user_message = active_plan.messages

                        active_plan = replace(
                            active_plan,
                            messages=(
                                {
                                    **system_message,
                                    "content": system_message["content"] + (
                                        "\n\n[FOLLOWUP INFORMATION EXPANSION]\n"
                                        "이전 검증 대사와 현재 질문을 비교하세요. "
                                        "이미 설명한 사실의 표현만 바꾸어 반복하지 마세요. "
                                        "현재 질문에 관련된 새로운 승인 사실이 있다면 "
                                        "그 사실을 우선 설명하세요. "
                                        "새로운 근거가 없다면 내용을 지어내지 말고 "
                                        "알고 있는 범위에서 간결하게 답하세요. "
                                        "필요한 재확인과 정정은 허용합니다. "
                                        "기존 사실 검증과 접근 권한은 변경하지 않습니다."
                                    ),
                                },
                                user_message,
                            ),
                        )

                    proposal = propose_synthesis(active_plan)
                except LLMProviderError as exc:
                    provider_failed = True
                    provider_error_code = exc.code

                    logging.getLogger(__name__).warning(
                        "NPC_PROVIDER_FAILURE stage=generation "
                        "code=%s status_code=%s fallback_available=%s",
                        exc.code,
                        exc.status_code,
                        approved_fallback is not None,
                    )

                    if approved_fallback is None and not natural_evidence_turn:
                        raise

                    return None, None

                if proposal is None:
                    return None, None

                # Deterministic checks precede the LLM validator.
                # Only claims already bound to the authorized plan
                # are eligible for this additional validation.
                from crimescene.chat.npc_claim_contract_guard import (
                    validate_fixed_evidence_claims,
                )

                if not validate_fixed_evidence_claims(
                    proposal.display_text,
                    claim_requirements,
                ):
                    logging.getLogger(__name__).warning(
                        "NPC_FIXED_EVIDENCE_CLAIM_REJECTED npc=%s",
                        character_id,
                    )
                    return proposal, None

                if direct_claim_turn:
                    from crimescene.chat.npc_claim_contract_guard import (
                        validate_direct_claims,
                    )

                    if not validate_direct_claims(
                        proposal.display_text,
                        claim_requirements,
                    ):
                        logging.getLogger(__name__).warning(
                            "NPC_DIRECT_CLAIM_REJECTED npc=%s",
                            character_id,
                        )
                        return proposal, None

                # C08 relationship speech must match the
                # independently approved single claim.
                # Preserve the normal generation/retry pipeline.
                if (
                    direct_claim_turn
                    and character_id == "C08"
                    and profile_relationship_question
                    and len(claim_requirements) == 1
                ):
                    from unicodedata import normalize

                    approved_text = claim_requirements[0][1]

                    def normalize_claim(value):
                        return " ".join(
                            normalize("NFKC", value).split()
                        )

                    if normalize_claim(
                        proposal.display_text
                    ) != normalize_claim(approved_text):
                        logging.getLogger(__name__).warning(
                            "NPC_C08_RELATIONSHIP_REJECTED"
                        )
                        return proposal, None

                def record_validation_provider_error(
                    exc: LLMProviderError,
                ) -> None:
                    nonlocal provider_failed, provider_error_code

                    provider_failed = True
                    provider_error_code = exc.code

                    logging.getLogger(__name__).warning(
                        "NPC_PROVIDER_FAILURE stage=validation "
                        "code=%s status_code=%s fallback_available=%s",
                        exc.code,
                        exc.status_code,
                        approved_fallback is not None,
                    )

                result = verify_synthesis(
                    active_plan,
                    proposal,
                    on_provider_error=record_validation_provider_error,
                    assess_novelty=novelty_requested and bool(history),
                    history=history,
                    current_revision=state.revision,
                    history_binding=(
                        state.session_id,
                        character_id,
                    ),
                    **(
                        {"generate": generate_character_verdict}
                        if "[CHARACTER EVIDENCE DIALOGUE V4]"
                        in active_plan.messages[0]["content"]
                        else {}
                    ),
                    **(
                        {"allow_partial": True}
                        if partial_policy and not claim_requirements
                        else {}
                    ),
                    **(
                        {"claim_requirements": claim_requirements}
                        if claim_requirements else {}
                    ),
                )

                return proposal, result

            from crimescene.chat.npc_shared_evidence import (
                build_character_evidence_plan,
            )

            first_plan = contextual_plan

            if (
                evidence_dialogue is not None
                and resources is not None
                and getattr(resources, "documents", ())
            ):
                persona = getattr(
                    resources, "personas", {},
                ).get(character_id)

                first_plan = build_character_evidence_plan(
                    contextual_plan,
                    state=state,
                    character_id=character_id,
                    comparison=evidence_dialogue,
                    documents=resources.documents,
                    evaluator=resources.evaluator,
                    persona=persona,
                    emotion=emotion,
                    claim_requirements=claim_requirements,
                )

            character_dialogue = first_plan is not contextual_plan

            if character_dialogue:
                logging.getLogger(__name__).warning(
                    "NPC_CHARACTER_DIALOGUE_FIRST npc=%s",
                    character_id,
                )

            first_history = rag_result.history

            if direct_claim_turn:
                from crimescene.chat.npc_approved_responses import (
                    build_approved_question_plan,
                )

                narrowed = build_approved_question_plan(
                    first_plan,
                    claim_requirements,
                )

                if narrowed is not first_plan:
                    first_plan = narrowed
                    first_history = ()

                    logging.getLogger(__name__).warning(
                        (
                            "NPC_APPROVED_RELATIONSHIP_FIRST npc=%s"
                            if profile_relationship_question
                            else "NPC_APPROVED_ALIBI_FIRST npc=%s"
                        ),
                        character_id,
                    )

            candidate, verified = generate_and_verify(
                first_plan,
                history=first_history,
            )

            initial_candidate = candidate is not None
            retry_attempted = False
            response_path = (
                "GENERATED" if verified is not None else "UNVERIFIED"
            )

            if (
                state.revision != initial_revision
                or session_store.get_active_npc(state)
                != character_id
            ):
                raise RuntimeError("NPC state changed")

            payload = json.loads(
                contextual_plan.messages[1]["content"]
            )

            requested_date = payload.get(
                "game_time", {}
            ).get("requested_date")

            relationship_question = (
                not evidence_turn
                and normalize_npc_question(query) == RELATION_QUESTION
            )

            comparison_question = (
                evidence_dialogue is not None
                and evidence_dialogue.comparison_only
            )

            pair_natural_retry = (
                natural_evidence_turn
                and character_id == "C04"
                and frozenset(evidence_dialogue.evidence_ids)
                == frozenset({"E04", "E05"})
            )

            targeted_retry = bool(
                pair_natural_retry
                or claim_requirements
                or requested_date
                or relationship_question
                or occupation_question
                or comparison_question
                or schedule_presentation_turn
            )

            if claim_requirements:
                retry_guidance = (
                    "[STORY CLAIM RETRY] "
                    "현재 질문과 관련된 승인 진술을 다시 확인하세요. "
                    "필수 진술의 핵심 사실을 누락하거나 바꾸지 마세요. "
                    "시간, 장소, 관계, 행동의 주체를 구분하세요. "
                    "승인된 주장의 의미는 유지하되 표현은 자연스럽게 "
                    "바꿀 수 있습니다. "
                    "관련 없는 관계나 행적을 추가하지 마세요. "
                    "내부 진술 유형과 출처 ID는 대사에 넣지 마세요."
                )
            elif pair_natural_retry:
                retry_guidance = (
                    "CCTV 기록과 출입 기록의 확인된 사실을 각각 설명하세요. "
                    "시각과 조작 계정, 출입카드, 출구 기록을 구분하세요. "
                    "계정명만으로 실제 조작자를 단정하지 마세요. "
                    "두 기록의 인과관계나 동일 행위자를 추정하지 마세요. "
                    "각 대사는 실제로 뒷받침하는 출처와 연결하세요."
                )
            elif occupation_question:
                retry_guidance = (
                    "질문은 현재 NPC 본인의 직업 및 담당 업무에 관한 것입니다. "
                    "현재 직책과 과거 직업을 구분하세요. "
                    "승인된 근거 중 질문에 직접 대응하는 사실만 답하세요. "
                    "관계, 알리바이, 사건 행적으로 답을 대신하지 마세요."
                )
            elif (
                schedule_presentation_turn
                or (
                    comparison_question
                    and evidence_dialogue.secondary_evidence_id is None
                )
            ):
                retry_guidance = (
                    "제시된 자료에서 질문과 관련된 내용을 확인하세요. "
                    "자료에 적힌 사실과 본인이 경험한 사실을 구분하세요. "
                    "승인된 근거가 있는 부분만 설명하세요. "
                    "미공개 정보나 확인되지 않은 일정을 추측하지 마세요."
                )
            elif comparison_question:
                retry_guidance = (
                    "두 자료를 각각 검토하세요. "
                    "한쪽의 근거만 확인되면 그 사실만 답하세요. "
                    "두 자료의 관계를 추측하지 마세요."
                )
            elif requested_date:
                retry_guidance = (
                    "요청한 날짜에 해당하는 행동만 검토하세요. "
                    "서명일과 실제 행동 날짜를 혼동하지 마세요."
                )
            else:
                retry_guidance = (
                    "피해자와의 승인된 관계를 먼저 설명하세요. "
                    "관련 근거가 있다면 가장 직접적인 사실만 답하세요. "
                    "감정이나 친밀도를 추정하지 마세요."
                )

            # Retry only selected factual questions, using the same
            # authorized context. Never reuse rejected model output.
            if (
                verified is None
                and targeted_retry
                and not provider_failed
            ):
                retry_attempted = True

                logging.getLogger(__name__).warning(
                    "NPC_GROUNDING_TARGETED_RETRY candidate=%s",
                    candidate is not None,
                )

                system_message, user_message = first_plan.messages

                retry_plan = replace(
                    first_plan,
                    messages=(
                        {
                            **system_message,
                            "content": system_message["content"] + (
                                "\n승인된 근거를 다시 확인하세요. "
                                + retry_guidance
                                + " 근거가 있는 최소 사실만 답하세요. "
                                "근거가 없다면 답을 생성하지 마세요."
                            ),
                        },
                        user_message,
                    ),
                )

                if direct_claim_turn:
                    from crimescene.chat.npc_approved_responses import (
                        build_approved_question_plan,
                    )

                    retry_plan = build_approved_question_plan(
                        retry_plan,
                        claim_requirements,
                    )

                # The retry plan may intentionally omit conversation
                # history. Apply the same boundary to semantic validation.
                retry_payload = json.loads(
                    retry_plan.messages[1]["content"]
                )

                retry_history = (
                    rag_result.history
                    if "conversation_history" in retry_payload
                    else ()
                )

                candidate, verified = generate_and_verify(
                    retry_plan,
                    history=retry_history,
                )

                if verified is not None:
                    response_path = "GENERATED_RETRY"

            # Verbatim approved speech is a last-resort fallback.
            if verified is None and approved_fallback is not None:
                logging.getLogger(__name__).warning(
                    "NPC_APPROVED_CLAIM_FALLBACK reason=%s",
                    provider_error_code or (
                        "NO_CANDIDATE" if candidate is None else "GROUNDING_REJECTED"
                    ),
                )
                verified = approved_fallback
                response_path = "APPROVED_FALLBACK"

            if (
                state.revision != initial_revision
                or session_store.get_active_npc(state) != character_id
            ):
                raise RuntimeError("NPC state changed")

            if verified is None:
                response_path = (
                    "LEGACY_FALLBACK" if natural_evidence_turn else "REFUSAL"
                )

            logging.getLogger(__name__).warning(
                "NPC_GENERATIVE_PATH path=%s initial_candidate=%s "
                "retry_attempted=%s provider_failed=%s "
                "provider_error_code=%s",
                response_path,
                initial_candidate,
                retry_attempted,
                provider_failed,
                provider_error_code or "NONE",
            )

            logging.getLogger(__name__).warning(
                "NPC_GENERATIVE_RESULT candidate=%s verified=%s",
                candidate is not None,
                verified is not None,
            )

            if verified is None and natural_evidence_turn:
                logging.getLogger(__name__).warning(
                    "NPC_NATURAL_EVIDENCE_FALLBACK npc=%s",
                    character_id,
                )
            else:
                if verified is not None:
                    reply = verified.canonical_reply
                    display_text = verified.display_text

                    stored_display = pack_verified_display(
                        verified,
                        character_id=character_id,
                        binding=(
                            state.session_id,
                            state.revision,
                            query.strip(),
                        ),
                    )

                    exchange = session_store.append_verified_exchange(
                        state,
                        character_id,
                        user_message=query,
                        reply=reply,
                        display_text=stored_display,
                    )

                else:
                    fallback_reason = FallbackReason.GROUNDING_REJECTED
                    report_fallback(
                        character_id,
                        FallbackReason.GROUNDING_REJECTED,
                    )

                    reply = NPCGroundedReply(
                        text=FALLBACK_REPLY,
                        source_ids=(),
                        grounded=False,
                    )

                    display_text = render_contextual_fallback(
                        character_id,
                        enabled=True,
                        question=query,
                    )

                    exchange = session_store.append_verified_exchange(
                        state,
                        character_id,
                        user_message=query,
                        reply=reply,
                        display_text=display_text,
                    )

                return NPCChatTurn(
                    character_id=character_id,
                    reply=reply,
                    exchange=exchange,
                    display_text=display_text,
                )

        # Reuse only a currently authorized, exact matching reply.
        if (
            state.content_version == "case001_1120"
            and not evidence_turn
        ):
            cached_output = build_revalidated_repeat_output(
                query,
                rag_result.history,
                current_revision=state.revision,
                context=context,
            )

        selected_generate = generate

        if (
            semantic_active
            and source_speech_enabled()
            and semantic_route is SemanticRoute.IDENTITY
            and name_requested(query)
            and not evidence_turn
        ):
            identity_selection = select_identity_quote(
                context,
                character_id,
            )

        if identity_selection is not None:
            source, quote = identity_selection

            def generate_verified_identity(_messages):
                return json.dumps(
                    {
                        "quotes": [{
                            "source_id": source,
                            "quote": quote,
                        }]
                    },
                    ensure_ascii=False,
                )

            selected_generate = generate_verified_identity

        elif cached_output is not None:
            # Cached output passes the same guard as model output.
            def replay_verified_quotes(_messages):
                return cached_output

            selected_generate = replay_verified_quotes

        # 기존 RAG 원문 및 출처 검증 유지
        try:
            reply = run_grounded_npc_response(
                contextual_plan,
                context,
                generate=selected_generate,
                **(
                    {
                        "retry_empty_quotes": (
                            evidence_dialogue is not None
                            and not is_memory_recall_question(query)
                            and any(
                                item.kind == "evidence"
                                and item.item_id in evidence_dialogue.evidence_ids
                                and item.source_id == item.item_id
                                for item in context.items
                            )
                        )
                    }
                    if state.content_version == "case001_1120"
                    else {}
                ),
            )

        except LLMProviderError as exc:
            logging.getLogger(__name__).warning(
                "NPC_PROVIDER_FAILURE stage=grounded_response "
                "code=%s status_code=%s",
                exc.code,
                exc.status_code,
            )
            from crimescene.chat.npc_required_interview_fallback import (
                recover_required_interview,
            )

            recovered = recover_required_interview(
                state=state,
                character_id=character_id,
                evidence_dialogue=evidence_dialogue,
                resources=resources,
                plan=contextual_plan,
                context=context,
                matched_topics=topics,
                question=query,
            )

            if recovered is None:
                fallback_reason = FallbackReason.PROVIDER_ERROR
                report_fallback(
                    character_id, FallbackReason.PROVIDER_ERROR
                )
                raise

            reply = recovered

            logging.getLogger(__name__).warning(
                "NPC_REQUIRED_INTERVIEW_FALLBACK npc=%s",
                character_id,
            )

        # S2: same explicit interview, same approved card, independent of
        # whether the player used a short or long formulation. Preserve the
        # existing output guard and successful responses.
        if character_id == "C05" and evidence_dialogue is not None:
            from crimescene.chat.npc_required_interview_fallback import (
                complete_short_counseling_reply,
            )
            previous_reply = reply
            reply = complete_short_counseling_reply(
                reply=reply, state=state, character_id=character_id,
                evidence_dialogue=evidence_dialogue, resources=resources,
                plan=contextual_plan, context=context, matched_topics=topics,
                question=query,
            )
            if reply != previous_reply:
                logging.getLogger(__name__).warning(
                    "NPC_SHORT_COUNSELING_RECOVERY: VERIFIED"
                )

        if not reply.grounded:
            fallback_reason = FallbackReason.GROUNDING_REJECTED
            report_fallback(
                character_id, FallbackReason.GROUNDING_REJECTED
            )

    else:
        # 승인된 근거가 없으면 LLM을 호출하지 않음
        if (
            plan.fallback_reply != FALLBACK_REPLY
            or plan.messages
            or plan.source_ids
            or plan.authorized_context is not None
        ):
            raise ValueError(
                "차단된 NPC 응답 계획이 올바르지 않습니다."
            )

        fallback_reason = FallbackReason.NO_AUTHORIZED_CONTEXT
        report_fallback(
            character_id, FallbackReason.NO_AUTHORIZED_CONTEXT
        )

        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )

    # ==================================================
    # 5. 반복 인용 응답 처리
    # ==================================================

    # 무관한 반복 응답은 차단한다.
    # 정상적인 재확인은 현재 승인 근거와 함께 재검증한다.
    semantic_relevant = False

    if semantic_active and reply.grounded:
        if identity_selection is not None:
            source, quote = identity_selection

            # The standard Output Guard has already validated
            # the exact canonical quote and current source.
            expected = (
                LEGACY_HEADER + "\n"
                + f"“{quote}” (근거: {source})"
            )

            semantic_relevant = (
                reply.text == expected
                and reply.source_ids == (source,)
                and render_source_speech(
                    reply.text,
                    reply.source_ids,
                    character_id,
                    include_name=True,
                ) is not None
            )
        else:
            relevance = judge_reply_relevance(
                query,
                reply,
                rag_result.history,
                context=context,
                current_revision=state.revision,
                require_previous_grounded=(
                    semantic_route is SemanticRoute.ELABORATE
                ),
            )

            semantic_relevant = relevance in {
                RelevanceDecision.DIRECT,
                RelevanceDecision.PARTIAL,
            }

        if not semantic_relevant:
            fallback_reason = FallbackReason.RELEVANCE_REJECTED
            report_fallback(
                character_id, FallbackReason.RELEVANCE_REJECTED
            )

            reply = NPCGroundedReply(
                text=FALLBACK_REPLY,
                source_ids=(),
                grounded=False,
            )

    contextual_repeat = False

    if (
        reply.grounded
        and state.content_version == "case001_1120"
        and not evidence_turn
    ):
        contextual_repeat = is_allowed_contextual_repeat(
            query,
            rag_result.history,
            current_revision=state.revision,
            context=context,
            reply_text=reply.text,
            source_ids=reply.source_ids,
        )
    if (
        reply.grounded
        and not evidence_just_presented
        and not contextual_repeat
        and not (
            semantic_relevant
            and semantic_route in {
                SemanticRoute.IDENTITY,
                SemanticRoute.RELATIONSHIP,
                SemanticRoute.FOLLOW_UP,
            }
        )
        and cached_output is None
        and any(
            previous.npc_message == reply.text
            and previous.user_message.strip() != query.strip()
            for previous in rag_result.history[-4:]
        )
    ):
        fallback_reason = FallbackReason.REPEATED_IRRELEVANT_REPLY
        report_fallback(
            character_id,
            FallbackReason.REPEATED_IRRELEVANT_REPLY,
        )

        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )

    # ==================================================
    # 6. GameState 및 NPC 상태 재검증
    # ==================================================

    if state.revision != initial_revision:
        raise RuntimeError(
            "대화 처리 중 GameState가 변경됐습니다."
        )

    if session_store.get_active_npc(state) != character_id:
        raise RuntimeError(
            "대화 처리 중 NPC가 변경됐습니다."
        )

    # ==================================================
    # 7. 자연스러운 NPC 말풍선 생성
    # ==================================================

    display_text = reply.text

    if reply.grounded:
        reaction = detect_npc_reaction(
            query,
            character_id=character_id,
            state=state,
            history=rag_result.history,
            evidence_just_presented=evidence_just_presented,
        )

        display_text = render_npc_speech(
            reply,
            context=context,
            reaction=reaction,
            **(
                {
                    "expanded_persona": True,
                    **(
                        {"evidence_dialogue": evidence_dialogue}
                        if evidence_dialogue is not None
                        else {}
                    ),
                    **(
                        {"emotion": emotion}
                        if emotion is not None
                        else {}
                    ),
                }
                if state.content_version == "case001_1120"
                else {}
            ),
        )

    # ==================================================
    # 8. 검증된 NPC 응답 저장
    # ==================================================

    # A rejected display must never be recorded as a successful
    # disclosure or become an authorized conversation memory.
    if reply.grounded and display_text == FALLBACK_REPLY:
        fallback_reason = FallbackReason.DISPLAY_REJECTED
        report_fallback(
            character_id, FallbackReason.DISPLAY_REJECTED
        )

        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )
        display_text = FALLBACK_REPLY

    if (
        not reply.grounded
        and reply.text == FALLBACK_REPLY
    ):
        display_text = render_contextual_fallback(
            character_id,
            enabled=(
                semantic_active
                or (
                    semantic_state_allowed(state)
                    and not evidence_turn
                    and persona_fallback_enabled()
                )
            ),
        )

    # An already presented document may receive a character-specific
    # refusal. This never constitutes a grounded disclosure.
    if (
        not reply.grounded
        and state.content_version == "case001_1120"
        and evidence_dialogue is not None
        and not evidence_dialogue.comparison_only
        and not protected_request(query)
        and fallback_reason in {
            FallbackReason.NO_AUTHORIZED_CONTEXT,
            FallbackReason.GROUNDING_REJECTED,
            FallbackReason.RELEVANCE_REJECTED,
        }
    ):
        from crimescene.chat.npc_fallback import evidence_refusal

        specific = evidence_refusal(
            character_id,
            evidence_dialogue.evidence_ids,
        )

        if specific is not None:
            display_text = specific

    # Natural speech never changes canonical evidence.
    source_speech = None

    if (
        semantic_active
        and source_speech_enabled()
        and not evidence_turn
        and reply.grounded
        and display_text != FALLBACK_REPLY
    ):
        source_speech = render_persona_speech(
            reply.text,
            reply.source_ids,
            character_id,
            context=context,
            verified_display=display_text,
            include_name=(
                semantic_route is SemanticRoute.IDENTITY
                and name_requested(query)
            ),
        )

        if source_speech is not None:
            display_text = source_speech

    # Legacy pilot remains isolated behind its own flag.
    if (
        source_speech is None
        and semantic_active
        and pilot_speech_enabled()
        and not evidence_turn
        and reply.grounded
        and display_text != FALLBACK_REPLY
    ):
        speech = render_pilot_speech(
            reply.text,
            reply.source_ids,
            character_id,
        )

        if speech is not None:
            display_text = speech

    # Mandatory interview display is a separate, optional projection.
    # Preserve the canonical reply and the original transaction result.
    stored_interview_display = None
    if (
        reply.grounded and display_text != FALLBACK_REPLY
        and evidence_dialogue is not None and not evidence_dialogue.comparison_only
        and state.content_version == "case001_1120"
    ):
        from crimescene.chat.npc_interview_display import (
            INTERVIEWS, interview_display_fallback, verified_interview_display,
        )

        pair = INTERVIEWS.get(character_id)
        if pair is not None and evidence_dialogue.evidence_ids == (pair[0],):
            natural = verified_interview_display(
                state=state, character_id=character_id, query=query,
                evidence_dialogue=evidence_dialogue, reply=reply,
                plan=plan, context=context,
            )
            if natural is not None:
                display_text, stored_interview_display = natural
            else:
                cleaned = interview_display_fallback(
                    reply.text, reply.source_ids, character_id,
                )
                if cleaned is not None:
                    display_text = cleaned

    # S3: only a reviewed, exact canonical quote set may change presentation.
    # Never replace a signed synthesis or a refused answer.
    if (
        state.content_version == "case001_1120"
        and reply.grounded and display_text != FALLBACK_REPLY
        and stored_interview_display is None
    ):
        from crimescene.chat.npc_reviewed_dialogue_display import reviewed_dialogue_display

        reviewed = reviewed_dialogue_display(reply.text, reply.source_ids, character_id)
        if reviewed is not None:
            display_text = reviewed

    # Keep canonical quotes for memory validation.
    # Persist presentation separately for expanded grounded turns.
    exchange = session_store.append_verified_exchange(
        state,
        character_id,
        user_message=query,
        reply=reply,
        **(
            {"display_text": stored_interview_display or display_text}
            if (
                state.content_version == "case001_1120"
                and (
                    reply.grounded
                    or display_text != reply.text
                )
            )
            else {}
        ),
    )

    return NPCChatTurn(
        character_id=character_id,
        reply=reply,
        exchange=exchange,
        display_text=display_text,
    )
