"""Issue #23 - NPC 세션과 접근 제어 Hybrid RAG 검색 연결."""

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from neo4j import Driver
from qdrant_client import QdrantClient

from crimescene.chat.npc_behavior import build_npc_behavior_prompt
from crimescene.chat.npc_context_query import (
    build_evidence_search_query,
)
from crimescene.chat.npc_conversation_memory import (
    build_memory_search_query,
)
from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
)
from crimescene.chat.npc_persona import NPCPersona
from crimescene.chat.npc_question_normalization import normalize_npc_question
from crimescene.chat.npc_session import (
    MAX_MESSAGE_LENGTH,
    NPCExchange,
    NPCSessionStore,
)
from crimescene.chat.npc_social_style import build_social_personas
from crimescene.chat.npc_temporal_grounding import temporal_question_context
from crimescene.ingest.hybrid_chunker import HybridChunkRecord
from crimescene.ingest.ollama_embedder import OllamaEmbedder
from crimescene.retriever.korean_bm25 import KoreanBM25Encoder
from crimescene.retriever.npc_presearch_access import (
    search_policy_scoped_multisource_candidates,
)
from crimescene.retriever.npc_response_gate import (
    NPCReplyPlan,
    prepare_npc_reply,
)
from crimescene.retriever.query_graph_retriever import (
    QuestionGraphContext,
    retrieve_question_graph,
)
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.document import PlayerDocument
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import GameState
from crimescene.scenario.schemas.relationship import RelationshipSourceEdge

# ============================================================
# Constants
# ============================================================

# 게임 시작부터 공개된 엔티티
# V01: 신기범 (피해자)
PUBLIC_ENTITY_IDS = frozenset({"V01"})


# ============================================================
# RAG Resources
# ============================================================


@dataclass(frozen=True, slots=True, repr=False)
class NPCRAGResources:
    """서버에서 로딩한 신뢰 데이터와 검색 클라이언트."""

    personas: Mapping[str, NPCPersona]

    qdrant_client: QdrantClient
    neo4j_driver: Driver
    embedder: OllamaEmbedder
    encoder: KoreanBM25Encoder

    trusted_records: Sequence[HybridChunkRecord]
    documents: Sequence[PlayerDocument]
    npc_cards: Sequence[Mapping[str, object]]

    registry: Sequence[Mapping[str, object]]
    trusted_edges: Sequence[RelationshipSourceEdge]
    evidence_rules: Mapping[str, EvidenceRule]

    evaluator: PolicyEvaluator

    # 서버가 승인한 Graph 접근 권한만 전달한다.
    # 기본값은 기존 호출부와 호환되도록 유지한다.
    allowed_entity_ids: tuple[str, ...] = ()
    known_relation_ids: tuple[str, ...] = ()
    known_evidence_ids: tuple[str, ...] = ()
    published_holder_ids: tuple[str, ...] = ()
    content_version: str = "case001_v7_1"
    collection_name: str | None = None
    ch01_reference_date: str | None = None
    approved_responses: tuple = ()
    release_version: str | None = None


@dataclass(frozen=True, slots=True)
class NPCChatRAGResult:
    """검색 및 접근 검증을 완료한 NPC 대화 준비 결과."""

    character_id: str
    history: tuple[NPCExchange, ...]
    reply_plan: NPCReplyPlan


# ============================================================
# Validation
# ============================================================


def _validate_query(query: str) -> str:
    """플레이어 질문을 검증한다."""

    if not isinstance(query, str):
        raise TypeError("질문은 문자열이어야 합니다.")

    normalized = query.strip()

    if not normalized:
        raise ValueError("질문이 비어 있습니다.")

    if len(normalized) > MAX_MESSAGE_LENGTH:
        raise ValueError("질문 길이 제한을 초과했습니다.")

    return normalized


def _empty_graph(character_id: str) -> QuestionGraphContext:
    """Graph 후보가 없을 때 사용할 빈 컨텍스트."""

    return QuestionGraphContext(
        character_id=character_id,
        matched_entity_ids=(),
        relations=(),
        evidence=(),
    )


def _resolve_allowed_entity_ids(
    resources: NPCRAGResources,
) -> tuple[str, ...]:
    """기본 공개 엔티티와 서버 승인 엔티티를 통합한다.

    보안:
        - 공개 엔티티 V01만 기본 허용한다.
        - 다른 NPC의 해금 권한을 변경하지 않는다.
        - 증거 수집 및 공개 조건을 우회하지 않는다.
        - 실제 RAG 문서 접근 정책은 기존 엔진에서 검증한다.
    """

    if isinstance(resources.allowed_entity_ids, (str, bytes)):
        raise TypeError("허용 엔티티 목록 형식이 올바르지 않습니다.")

    allowed_ids = set(PUBLIC_ENTITY_IDS)

    for entity_id in resources.allowed_entity_ids:
        if not isinstance(entity_id, str) or not entity_id.strip():
            raise ValueError("유효하지 않은 엔티티 ID입니다.")

        allowed_ids.add(entity_id)

    return tuple(sorted(allowed_ids))


# ============================================================
# NPC Hybrid RAG
# ============================================================


def prepare_npc_chat_rag(
    query: str,
    *,
    state: GameState,
    session_store: NPCSessionStore,
    resources: NPCRAGResources,
    matched_topics: Iterable[str] = (),
    candidate_k: int = 30,
    relation_top_k: int = 20,
    evidence_top_k: int = 10,
    top_k: int = 10,
    use_memory_context: bool = False,
    semantic_vector_suffix: str = "",
    evidence_dialogue: EvidenceDialogueContext | None = None,
    include_authorized_catalog: bool = False,
    smalltalk_only: bool = False,
    smalltalk_source_ids: tuple[str, ...] = (),
) -> NPCChatRAGResult:
    """현재 NPC에 한정된 Hybrid RAG 응답 계획을 생성한다.

    처리 순서:
        1. 입력값 및 세션 검증
        2. 공개 엔티티 접근 권한 구성
        3. NPC 페르소나 및 진술 규칙 구성
        4. 정책 제한 Hybrid RAG 검색
        5. Graph 검색 컨텍스트 검증
        6. 최종 RAG 접근 권한 검증
        7. 현재 NPC 대화 이력 반환

    이 함수는 LLM을 직접 호출하지 않는다.
    """

    # --------------------------------------------------------
    # 1. 입력값 검증
    # --------------------------------------------------------

    question = _validate_query(query)

    if type(use_memory_context) is not bool:
        raise TypeError("Invalid memory context option")

    if not isinstance(state, GameState):
        raise TypeError("GameState가 필요합니다.")

    if not isinstance(session_store, NPCSessionStore):
        raise TypeError("NPCSessionStore가 필요합니다.")

    if not isinstance(resources, NPCRAGResources):
        raise TypeError("NPCRAGResources가 필요합니다.")

    if isinstance(matched_topics, (str, bytes)):
        raise TypeError("질문 주제는 문자열 목록이어야 합니다.")

    if resources.content_version != state.content_version:
        raise PermissionError("RAG content version mismatch")

    if state.content_version == "case001_1120":
        question = normalize_npc_question(question)

    temporal = {}

    if state.content_version == "case001_1120":
        temporal = temporal_question_context(
            question,
            resources.ch01_reference_date
            if state.current_chapter == "CH01"
            else None,
        )

    if type(smalltalk_only) is not bool:
        raise TypeError("Invalid Smalltalk mode")

    if smalltalk_source_ids and not smalltalk_only:
        raise PermissionError("Smalltalk source scope mismatch")

    if smalltalk_only and (
        state.content_version != "case001_1120"
        or evidence_dialogue is not None
        or not include_authorized_catalog
    ):
        raise PermissionError("Invalid Smalltalk context")

    if type(include_authorized_catalog) is not bool:
        raise TypeError("Invalid catalog scan option")

    if include_authorized_catalog:
        if state.content_version != "case001_1120":
            raise PermissionError("Catalog scan requires expanded content")

        # Existing context validator allows up to 100 items.
        top_k = 100

    topics = tuple(matched_topics)

    # --------------------------------------------------------
    # 2. 공개 엔티티 접근 권한 구성
    # --------------------------------------------------------

    # 피해자 V01은 최초부터 질문할 수 있도록 허용한다.
    # 기존 서버 승인 엔티티 목록은 그대로 유지한다.
    allowed_entity_ids = _resolve_allowed_entity_ids(resources)

    # --------------------------------------------------------
    # 3. 현재 선택된 NPC 확인
    # --------------------------------------------------------

    character_id = session_store.get_active_npc(state)

    if character_id is None:
        raise PermissionError("현재 대화 가능한 NPC가 없습니다.")

    # --------------------------------------------------------
    # 4. NPC 페르소나 및 진술 규칙
    # --------------------------------------------------------

    graph_options = (
        {"published_holder_ids": resources.published_holder_ids}
        if resources.published_holder_ids else {}
    )

    social_personas = build_social_personas(
        resources.personas,
        active_character_id=character_id,
    )

    system_prompt = build_npc_behavior_prompt(
        social_personas,
        active_character_id=character_id,
        state=state,
        npc_cards=resources.npc_cards,
        evaluator=resources.evaluator,
        matched_topics=topics,
    )

    # --------------------------------------------------------
    # 5. Hybrid RAG 검색
    # --------------------------------------------------------

    # Only the search query is expanded.
    # The original player question remains the LLM input.
    search_question = question
    vector_query = None

    from crimescene.chat.npc_long_term_memory import (
        long_term_memory_enabled,
    )

    memory_history = None

    if (
        long_term_memory_enabled()
        and state.content_version == "case001_1120"
        and not smalltalk_only
    ):
        memory_history = session_store.get_memory_history(
            state,
            character_id,
            question=question,
        )

    if (
        use_memory_context
        and state.content_version == "case001_1120"
    ):
        current_history = (
            memory_history
            if memory_history is not None
            else session_store.get_history(
                state,
                character_id,
            )
        )

        expanded_question = build_memory_search_query(
            question,
            current_history,
            current_revision=state.revision,
        )

        # Memory expands retrieval only, not graph scope.
        if expanded_question.endswith(" " + question):
            anchor = expanded_question[:-(len(question) + 1)]

            candidate = f"{question} {anchor}"

            if (
                1 <= len(anchor) <= 200
                and len(candidate) <= 4000
                and not any(ord(c) < 32 for c in anchor)
            ):
                vector_query = candidate

    if semantic_vector_suffix:
        if (
            state.content_version != "case001_1120"
            or evidence_dialogue is not None
            or not use_memory_context
            or not isinstance(semantic_vector_suffix, str)
            or len(semantic_vector_suffix) > 200
            or any(
                c in semantic_vector_suffix
                for c in ("\n", "\r", "\x00")
            )
        ):
            raise ValueError("Invalid semantic search suffix")

        # 원래 질문과 접근 정책은 유지하고
        # 벡터 검색에만 문맥을 추가한다.
        search_question = question
        candidate = f"{question} {semantic_vector_suffix}"

        if len(candidate) <= 4000:
            vector_query = candidate

    if (
        state.content_version == "case001_1120"
        and evidence_dialogue is None
        and not smalltalk_only
    ):
        from crimescene.chat.npc_question_normalization import (
            profile_search_suffix,
        )

        profile_suffix = profile_search_suffix(question)

        if profile_suffix:
            candidate_query = f"{question} {profile_suffix}"

            if len(candidate_query) <= 4000:
                vector_query = candidate_query

    if evidence_dialogue is not None:
        expanded = build_evidence_search_query(
            question,
            state=state,
            character_id=character_id,
            evidence_dialogue=evidence_dialogue,
            evidence_rules=resources.evidence_rules,
        )

        if expanded != question:
            vector_query = expanded

        # Explicit comparison targets improve graph matching.
        # Existing graph and document access checks still apply.
        # Use validated evidence targets for all presentation searches.
        search_question = expanded

    # Date expansion changes retrieval ranking, not access rights.
    requested_date = temporal.get("requested_date")

    if requested_date:
        year, month, day = map(int, requested_date.split("-"))
        base_query = vector_query or search_question
        expanded = (
            f"{base_query} {requested_date} "
            f"{month}월 {day}일 {month}/{day}"
        )

        if len(expanded) <= 4000:
            vector_query = expanded

    requested_year = temporal.get("requested_year")
    if requested_year:
        base_query = vector_query or search_question
        expanded = f"{base_query} {requested_year}년 {requested_year}"
        if len(expanded) <= 4000:
            vector_query = expanded

    candidates = search_policy_scoped_multisource_candidates(
        search_question,
        qdrant_client=resources.qdrant_client,
        neo4j_driver=resources.neo4j_driver,
        embedder=resources.embedder,
        encoder=resources.encoder,
        state=state,
        evaluator=resources.evaluator,
        active_character_id=character_id,
        trusted_records=resources.trusted_records,
        npc_cards=resources.npc_cards,
        registry=resources.registry,
        trusted_edges=list(resources.trusted_edges),
        evidence_rules=resources.evidence_rules,
        allowed_entity_ids=allowed_entity_ids,
        matched_topics=topics,
        candidate_k=candidate_k,
        **(
            {"include_authorized_catalog": True}
            if include_authorized_catalog else {}
        ),
        **(
            {"vector_query": vector_query}
            if vector_query is not None else {}
        ),
        relation_top_k=relation_top_k,
        evidence_top_k=evidence_top_k,
        **graph_options,
        **(
            {"collection_name": resources.collection_name}
            if resources.collection_name is not None
            else {}
        ),
    )

    # --------------------------------------------------------
    # 6. Graph 검색 결과 검증
    # --------------------------------------------------------

    if include_authorized_catalog and len(candidates) > 100:
        raise ValueError("Expanded context capacity exceeded")

    if any(item.kind in {"relation", "evidence"} for item in candidates):
        graph_context = retrieve_question_graph(
            search_question,
            driver=resources.neo4j_driver,
            active_character_id=character_id,
            state=state,
            registry=resources.registry,
            trusted_edges=list(resources.trusted_edges),
            evidence_rules=resources.evidence_rules,
            allowed_entity_ids=allowed_entity_ids,
            relation_top_k=relation_top_k,
            evidence_top_k=evidence_top_k,
            **graph_options,
        )

        if graph_context.character_id != character_id:
            raise ValueError("Graph 검색 대상 NPC가 일치하지 않습니다.")

        relation_ids = {relation.edge_id for relation in graph_context.relations}

        evidence_ids = {evidence.evidence_id for evidence in graph_context.evidence}

        # Graph 검색 결과가 변경되었다면 근거 생성 전에 차단한다.
        for candidate in candidates:
            if candidate.kind == "relation" and candidate.item_id not in relation_ids:
                raise ValueError("Graph 관계 후보가 일치하지 않습니다.")

            if candidate.kind == "evidence" and candidate.item_id not in evidence_ids:
                raise ValueError("Graph 증거 후보가 일치하지 않습니다.")

    else:
        graph_context = _empty_graph(character_id)

    # --------------------------------------------------------
    # 7. 검색 도중 NPC 변경 여부 확인
    # --------------------------------------------------------

    if session_store.get_active_npc(state) != character_id:
        raise RuntimeError("검색 도중 NPC가 변경되었습니다.")

    # --------------------------------------------------------
    # 8. 최종 RAG 접근 권한 검증
    # --------------------------------------------------------

    reply_plan = prepare_npc_reply(
        question,
        **(
            {"smalltalk_only": True}
            if smalltalk_only else {}
        ),
        **(
            {"smalltalk_source_ids": smalltalk_source_ids}
            if smalltalk_source_ids else {}
        ),
        **(
            {"comparison_context": evidence_dialogue}
            if (
                evidence_dialogue is not None
                and (
                    not evidence_dialogue.comparison_only
                    or include_authorized_catalog
                )
            )
            else {}
        ),
        **({"published_holder_ids": resources.published_holder_ids} if resources.published_holder_ids else {}),
        candidates=candidates,
        graph_context=graph_context,
        state=state,
        active_character_id=character_id,
        trusted_records=resources.trusted_records,
        documents=resources.documents,
        npc_cards=resources.npc_cards,
        registry=resources.registry,
        trusted_edges=resources.trusted_edges,
        evidence_rules=resources.evidence_rules,
        evaluator=resources.evaluator,
        npc_persona=system_prompt,
        known_relation_ids=resources.known_relation_ids,
        known_evidence_ids=(
            tuple(
                eid for eid in resources.published_holder_ids
                if eid not in {"E26", "E30"}
                and resources.evidence_rules[eid].holder
                == character_id
            )
            if state.content_version == "case001_1120"
            else resources.known_evidence_ids
        ),
        allowed_entity_ids=allowed_entity_ids,
        matched_topics=topics,
        top_k=top_k,
    )

    if resources.approved_responses and not smalltalk_only:
        from crimescene.chat.npc_approved_responses import (
            authorized_responses,
            bind_approved_responses,
        )
        responses = authorized_responses(
            resources.approved_responses, state, character_id, topics,
        )
        reply_plan = bind_approved_responses(
            reply_plan, responses,
            question=question,
            system_prompt=system_prompt,
            evidence_dialogue=evidence_dialogue,
        )

    # --------------------------------------------------------
    # 9. 최종 NPC 상태 검증
    # --------------------------------------------------------

    if session_store.get_active_npc(state) != character_id:
        raise RuntimeError("검색 도중 NPC가 변경되었습니다.")

    # --------------------------------------------------------
    # 10. 대화 이력 조회
    # --------------------------------------------------------

    history = (
        memory_history
        if memory_history is not None
        else session_store.get_history(
            state,
            character_id,
        )
    )

    if state.content_version == "case001_1120":
        if temporal and reply_plan.can_call_llm:
            system, user = reply_plan.messages
            payload = json.loads(user["content"])
            payload["game_time"] = temporal
            reply_plan = replace(reply_plan, messages=(system, {
                **user, "content": json.dumps(payload, ensure_ascii=False),
            }))

    return NPCChatRAGResult(
        character_id=character_id,
        history=history,
        reply_plan=reply_plan,
    )
