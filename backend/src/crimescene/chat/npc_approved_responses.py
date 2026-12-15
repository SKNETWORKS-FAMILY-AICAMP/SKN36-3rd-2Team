"""Separately published speech; never grant access to its underlying secret card."""

import csv
import hashlib
import json
from dataclasses import dataclass

from crimescene.chat.npc_generative_synthesis import parse_synthesis_candidate
from crimescene.chat.npc_generative_validator import VerifiedSynthesis, _safe_display
from crimescene.chat.npc_input_security import history_question_allowed
from crimescene.chat.npc_question_normalization import (
    ALIBI_ACTIVITY_QUESTION,
    ALIBI_QUESTION,
    RELATION_QUESTION,
    normalize_npc_question,
)
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    AuthorizedMultisourceItem,
    _render_context,
)
from crimescene.retriever.npc_response_gate import NPCReplyPlan
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.game_state import GamePhase


@dataclass(frozen=True)
class ApprovedResponse:
    source_id: str
    card_id: str
    character_id: str
    intent: str
    text: str
    policy: AccessPolicy
    chapters: tuple[str, ...]
    max_stage: int
    mandatory: bool



# Explicit contract metadata only.
# Actual speech is loaded from the reviewed source CSV.
FIXED_EVIDENCE_CONTRACTS = {
    "TRG-1120-014": (
        "C01", "E01", 2, "K-C01-04", "CLAIM", "E01_ACK",
    ),
    "TRG-1120-015": (
        "C01", "E20", 2, "K-C01-04", "FACT", "E20_BEFORE_ACK",
    ),
    "TRG-1120-016": (
        "C01", "E20", 2, "K-C01-04", "FACT", "E20_AFTER_ACK",
    ),
    "TRG-1120-038": (
        "C02", "E28", 2, "K-C02-05", "CLAIM", "E28_ACK",
    ),
    "TRG-1120-041": (
        "C02", "E29", 2, "K-C02-05", "CLAIM", "E29_ACK",
    ),
    "TRG-1120-042": (
        "C02", "E28+E29", 3, "K-C02-05", "CLAIM", "E28_E29_ACK",
    ),
    "TRG-1120-067": (
        "C04", "E04", 2, "K-C04-02", "FACT", "E04_ACK",
    ),
    "TRG-1120-069": (
        "C04", "E22", 3, "K-C04-02", "FACT", "E22_ACK",
    ),
    "TRG-1120-080": (
        "C05", "E15", 2, "K-C05-05", "FACT", "COUNSELING_INTERVIEW",
    ),
    "TRG-1120-081": (
        "C05", "E15", 2, "K-C05-05", "FACT", "COUNSELING_INTERVIEW",
    ),
    "TRG-1120-082": (
        "C05", "E15", 2, "K-C05-05", "FACT", "COUNSELING_INTERVIEW",
    ),
    "TRG-1120-122": (
        "C08", "E14", 2, "K-C08-03", "FACT", "ACADEMIC_INTERVIEW",
    ),
    "TRG-1120-128": (
        "C08", "E14+E16+E18", 3, "K-C08-05", "FACT",
        "DEPARTURE_INTERVIEW",
    ),
}

COUNSELING_FIXED_IDS = (
    "TRG-1120-080",
    "TRG-1120-081",
    "TRG-1120-082",
)

COUNSELING_PUBLIC_IDS = tuple(
    f"PUBLIC-{source_id}-E15"
    for source_id in COUNSELING_FIXED_IDS
)

INTERVIEW_FIXED_ORDERS = {
    "TRG-1120-080": "1",
    "TRG-1120-081": "2",
    "TRG-1120-082": "3",
}

INTERVIEW_FIXED_CHAPTERS = {
    **{
        source_id: ("CH02",)
        for source_id in COUNSELING_FIXED_IDS
    },
    "TRG-1120-122": ("CH02",),
    "TRG-1120-128": ("CH02",),
}


E01_ACK_FLAG = "ACT_C01_E01_ACKNOWLEDGED"

FIXED_CONDITIONS = {
    "TRG-1120-015": "E01_not_acknowledged",
    "TRG-1120-016": "E01_acknowledged",
}

E20_CONTRACT_IDS = frozenset(FIXED_CONDITIONS)


def load_approved_schedule_response(manifest, dataset_root):
    """Load explicitly approved evidence speech without exposing private cards."""

    approvals = manifest.get("approved_npc_fixed_responses", {})

    if not approvals:
        return ()

    if (
        not isinstance(approvals, dict)
        or not set(approvals).issubset(FIXED_EVIDENCE_CONTRACTS)
    ):
        raise PermissionError("Unsupported fixed response approval")

    if (
        set(approvals).intersection(E20_CONTRACT_IDS)
        and not E20_CONTRACT_IDS.issubset(approvals)
    ):
        raise PermissionError("Incomplete E20 branch approval")

    counseling_ids = set(COUNSELING_FIXED_IDS)

    if (
        counseling_ids.intersection(approvals)
        and not counseling_ids.issubset(approvals)
    ):
        raise PermissionError(
            "Incomplete counseling speech approval"
        )

    from crimescene.trigger.expanded_dialogue import (
        compile_dialogue_index,
    )

    paths = list(
        (dataset_root.parent / "case001_1120_source").rglob(
            "09_NPC_DIALOGUE_TRIGGERS.csv"
        )
    )

    if len(paths) != 1:
        raise ValueError("Fixed response source unavailable")

    source = paths[0]

    if hashlib.sha256(source.read_bytes()).hexdigest() != (
        manifest.get("dialogue_source_sha256")
    ):
        raise PermissionError("Dialogue source hash mismatch")

    with source.open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        rows = list(csv.DictReader(handle))

    index = compile_dialogue_index(rows)

    stage_approvals = manifest.get(
        "approved_presentation_stage_rules", {}
    )

    if not isinstance(stage_approvals, dict):
        raise PermissionError("Invalid presentation stage approvals")

    results = []

    for row, metadata in zip(rows, index):
        source_id = metadata["source_id"]

        if source_id not in approvals:
            continue

        npc, eid, stage, card, tag, intent = (
            FIXED_EVIDENCE_CONTRACTS[source_id]
        )

        digest = metadata["source_sha256"]
        evidence_ids = tuple(eid.split("+"))

        trigger_type = (
            "evidence_combo"
            if len(evidence_ids) > 1
            else "evidence"
        )

        if (
            approvals[source_id] != digest
            or stage_approvals.get(source_id) != digest
            or metadata["character_id"] != npc
            or metadata["stage"] != stage
            or metadata["next_stage"] != stage
            or metadata["trigger_type"] != trigger_type
            or metadata["source_evidence_ids"] != eid
            or metadata["condition_key"] != FIXED_CONDITIONS.get(
                source_id, "always"
            )
            or metadata["output_mode"] != "fixed"
            or metadata["output_order"]
            != INTERVIEW_FIXED_ORDERS.get(source_id, "1")
            or (
                row["tag"] != tag
                and not (
                    source_id in {"TRG-1120-080", "TRG-1120-122"}
                    and row["tag"] in {"FACT", "CLAIM"}
                )
            )
        ):
            raise PermissionError("Fixed response approval mismatch")

        # New contracts may not refer to unpublished evidence.
        if eid != "E01" and not set(evidence_ids).issubset(
            manifest.get("approved_evidence", {})
        ):
            raise PermissionError("Fixed response evidence unpublished")

        speech = row["response_text"].strip()

        if not 6 <= len(speech) <= 320 or not _safe_display(speech):
            raise PermissionError("Unsafe fixed response")

        results.append(
            ApprovedResponse(
                source_id=f"PUBLIC-{source_id}-{'-'.join(evidence_ids)}",
                card_id=card,
                character_id=npc,
                intent=intent,
                text=speech,
                policy=AccessPolicy(
                    required_character=npc,
                    required_evidence=list(evidence_ids),
                    required_presentations=[
                        f"{npc}:{item}"
                        for item in evidence_ids
                    ],
                    required_npc_stage=stage,
                    required_flags=(
                        [E01_ACK_FLAG]
                        if intent == "E20_AFTER_ACK"
                        else []
                    ),
                    required_ending=None,
                    required_topics=[],
                    required_disclosed_cards=[],
                ),
                chapters=INTERVIEW_FIXED_CHAPTERS.get(
                    source_id,
                    ("CH01",)
                    if eid == "E01"
                    else ("CH01", "CH02", "CH03", "CH04"),
                ),
                max_stage=stage,
                mandatory=True,
            )
        )

    if len(results) != len(approvals):
        raise PermissionError("Fixed response coverage mismatch")

    return tuple(results)


def is_schedule_ack_context(evidence_dialogue):
    return (
        evidence_dialogue is not None
        and evidence_dialogue.character_id == "C01"
        and evidence_dialogue.evidence_ids == ("E01",)
        and (not evidence_dialogue.comparison_only or evidence_dialogue.restored_presentation)
    )


# Only these reviewed combinations may prioritize the E22 interview.
# This is not a general permission to present unrelated evidence.
SECURITY_INTERVIEW_SOURCE_ID = "PUBLIC-TRG-1120-069-E22"
SECURITY_INTERVIEW_PAIRS = frozenset({
    frozenset({"E21", "E22"}),
    frozenset({"E22", "E25"}),
})


def is_security_interview_pair(character_id, evidence_ids):
    return (
        character_id == "C04"
        and isinstance(evidence_ids, tuple)
        and len(evidence_ids) == 2
        and frozenset(evidence_ids) in SECURITY_INTERVIEW_PAIRS
    )


def has_reviewed_security_interview(responses):
    if not isinstance(responses, tuple):
        return False
    return sum(
        isinstance(response, ApprovedResponse)
        and response.source_id == SECURITY_INTERVIEW_SOURCE_ID
        and response.card_id == "K-C04-02"
        and response.character_id == "C04"
        and response.intent == "E22_ACK"
        and response.mandatory is True
        and response.max_stage == 3
        and response.policy.required_character == "C04"
        and response.policy.required_npc_stage == 3
        and response.policy.required_evidence == ["E22"]
        and response.policy.required_presentations == ["C04:E22"]
        for response in responses
    ) == 1


def evidence_response_intent(
    evidence_dialogue,
    responses=(),
):
    if is_schedule_ack_context(evidence_dialogue):
        return "E01_ACK"

    if (
        evidence_dialogue is None
        or evidence_dialogue.comparison_only
    ):
        return None

    selected = set(evidence_dialogue.evidence_ids)

    available = {
        response.intent
        for response in responses
        if response.character_id == evidence_dialogue.character_id
    }

    # E22's approved speech remains mandatory when the player also shows
    # E21 or E25. The caller has already applied presentation policy.
    if (
        is_security_interview_pair(
            evidence_dialogue.character_id, evidence_dialogue.evidence_ids
        )
        and has_reviewed_security_interview(tuple(responses))
    ):
        return "E22_ACK"

    # A combined contract is selected only when the complete
    # evidence and stage policy has already been authorized.
    ordered = sorted(
        FIXED_EVIDENCE_CONTRACTS.values(),
        key=lambda contract: (
            len(contract[1].split("+")),
            contract[2],
        ),
        reverse=True,
    )

    for npc, eid, _, _, _, intent in ordered:
        required = set(eid.split("+"))

        if intent == "DEPARTURE_INTERVIEW" and selected != {
            "E14", "E18"
        }:
            continue

        if (
            evidence_dialogue.character_id == npc
            and intent in available
            and selected
            and selected.issubset(required)
        ):
            return intent

    return None


# Initial story claims are restricted to reviewed
# character/card pairs. They never authorize the private card.
INITIAL_CLAIM_CONTRACTS = {
    ("C01", "K-C01-04", "MEETING"),
    ("C04", "K-C04-02", "CCTV_FAILURE"),
    ("C05", "K-C05-04", "FIELD_RECORD"),
}

# Manifest 응답 계약에 사용할 수 있는 인텐트의 명시적 allowlist.
# 감사 관련 신규 콘텐츠를 별도 인텐트로 추가해 자동 공개하지 않고,
# 기존 승인된 RELATIONSHIP/ALIBI 계약과 초기 claim 계약만 허용한다.
APPROVED_RESPONSE_INTENTS = frozenset({
    "ALIBI",
    "RELATIONSHIP",
}) | frozenset(
    item[2] for item in INITIAL_CLAIM_CONTRACTS
)


def _manifest_response_intent_bindings(manifest):
    """Return card-scoped intent extensions, never a global allowlist."""
    bindings = manifest.get("approved_response_intent_bindings", {})
    if not isinstance(bindings, dict):
        raise PermissionError("Invalid response intent bindings")

    normalized = {}
    for card_id, value in bindings.items():
        intents = value.get("intents") if isinstance(value, dict) else value
        if (
            not isinstance(card_id, str)
            or not isinstance(intents, list)
            or not intents
            or any(not isinstance(intent, str) or not intent for intent in intents)
            or len(intents) != len(set(intents))
        ):
            raise PermissionError("Invalid response intent binding")
        normalized[card_id] = frozenset(intents)
    return normalized


FIELD_RECORD_PUBLIC_ID = "PUBLIC-K-C05-04-FIELD_RECORD"

_FIELD_RECORD_QUESTIONS = frozenset({
    "그기록과사진을왜너가보관하고있었는데",
    "그기록과사진을왜네가보관하고있었는데",
    "기록과사진을왜보관하고있었나요",
    "그기록과사진을왜보관하고있었나요",
    "왜기록을남겼나요",
    "왜기록을남겼어",
    "왜기록을했나요",
    "왜기록했어",
    "왜현장을기록했나요",
    "현장기록은왜작성했나요",
    "현장기록을왜작성했나요",
    "기록을남긴이유가뭔가요",
    "기록을남긴이유가뭐야",
    "본것을왜기록했나요",
    "평소에도기록을남기나요",
})


def is_field_record_question(question):
    import re

    return (
        isinstance(question, str)
        and history_question_allowed(question)
        and re.sub(r"[\s?!.,。？！]+", "", question)
        in _FIELD_RECORD_QUESTIONS
    )


def approved_question_intent(question):
    if is_field_record_question(question):
        return "FIELD_RECORD"

    from crimescene.chat.npc_question_normalization import (
        initial_claim_intent, is_last_seen_question, is_schedule_knowledge_question,
    )

    if is_last_seen_question(question):
        return "LAST_SEEN"
    if is_schedule_knowledge_question(question):
        return "E01_ACK"

    return {
        ALIBI_ACTIVITY_QUESTION: "ALIBI",
        ALIBI_QUESTION: "ALIBI",
        RELATION_QUESTION: "RELATIONSHIP",
    }.get(normalize_npc_question(question)) or initial_claim_intent(
        question
    )


def load_approved_responses(manifest, dataset_root):
    """Called only after release authorization; source hashes bind review to content."""
    contracts = manifest.get("approved_npc_responses", [])
    if not contracts:
        return load_approved_schedule_response(
            manifest, dataset_root
        )
    if not isinstance(contracts, list) or len(contracts) > 100:
        raise ValueError("Invalid approved speech contracts")
    intent_bindings = _manifest_response_intent_bindings(manifest)
    contract_card_ids = {
        item.get("card_id")
        for item in contracts
        if isinstance(item, dict)
    }
    if not set(intent_bindings).issubset(contract_card_ids):
        raise PermissionError("Unbound response intent binding")
    paths = list(
        (dataset_root.parent / "case001_1120_source").rglob(
            "08_NPC_KNOWLEDGE_CARDS.csv"
        )
    )
    if len(paths) != 1:
        raise ValueError("Speech source unavailable")
    digest = hashlib.sha256(paths[0].read_bytes()).hexdigest()
    with paths[0].open(encoding="utf-8-sig", newline="") as handle:
        rows = {row["card_id"]: row for row in csv.DictReader(handle)}
    results = []
    seen = set()
    for contract in contracts:
        cid = contract["card_id"]
        npc = contract["character_id"]
        intent = contract["intent"]
        speech = contract["text"]
        row = rows.get(cid)
        policy = AccessPolicy.model_validate(contract["policy"])
        chapters = contract["chapters"]
        stage = contract["max_stage"]
        mandatory = contract["mandatory"]
        bound_intents = intent_bindings.get(cid, frozenset())
        intent_allowed = (
            intent in APPROVED_RESPONSE_INTENTS
            or intent in bound_intents
        )
        if (
            row is None
            or row["npc_id"] != npc
            or contract["source_sha256"] != digest
            or contract["text_sha256"] != hashlib.sha256(speech.encode()).hexdigest()
            or (
                not intent_allowed
                or (
                    intent not in {"ALIBI", "RELATIONSHIP"}
                    and (npc, cid, intent) not in INITIAL_CLAIM_CONTRACTS
                    and intent not in bound_intents
                )
            )
            or policy.required_character != npc
            or not isinstance(chapters, list)
            or not chapters
            or not set(chapters) <= {"CH01", "CH02", "CH03", "CH04"}
            or type(stage) is not int
            or stage not in (1, 2, 3)
            or type(mandatory) is not bool
            or not 6 <= len(speech) <= 320
            or not _safe_display(speech)
            or (cid, intent) in seen
        ):
            raise PermissionError("Unbound approved speech")
        if intent in {"MEETING", "CCTV_FAILURE"}:
            if (
                (npc, cid, intent) not in INITIAL_CLAIM_CONTRACTS
                or stage != 1
                or mandatory is not True
                or policy.required_npc_stage not in (None, 1)
                or policy.required_evidence
                or policy.required_presentations
                or policy.required_flags
                or policy.required_ending is not None
                or policy.required_topics
                or policy.required_disclosed_cards
            ):
                raise PermissionError(
                    "Invalid initial story claim contract"
                )

        if intent == "FIELD_RECORD":
            if (
                (npc, cid) != ("C05", "K-C05-04")
                or row["공개조건"] != "처음부터"
                or mandatory is not True
                or stage != 3
                or policy.required_npc_stage not in (None, 1)
                or policy.required_evidence
                or policy.required_presentations
                or policy.required_flags
                or policy.required_ending is not None
                or policy.required_topics
                or policy.required_disclosed_cards
            ):
                raise PermissionError(
                    "Invalid public field record contract"
                )

        seen.add((cid, intent))
        results.append(
            ApprovedResponse(
                f"PUBLIC-{cid}-{intent}",
                cid,
                npc,
                intent,
                speech,
                policy,
                tuple(chapters),
                stage,
                mandatory,
            )
        )
    return tuple(results) + load_approved_schedule_response(
        manifest, dataset_root
    )


def authorized_responses(responses, state, character_id, topics=()):
    if (
        state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or character_id not in state.unlocked_characters
        or state.current_chapter not in state.unlocked_chapters
        or state.outcome not in (None, "ONGOING")
    ):
        return ()
    return tuple(
        response
        for response in responses
        if response.character_id == character_id
        and not (
            response.intent == "MEETING"
            and (
                E01_ACK_FLAG in state.flags
                or "E01" in state.presented.get("C01", ())
            )
        )
        and not (
            response.intent == "CCTV_FAILURE"
            and "E22" in state.presented.get("C04", ())
        )
        and not (
            response.intent == "E20_BEFORE_ACK"
            and E01_ACK_FLAG in state.flags
        )
        and state.current_chapter in response.chapters
        and state.npc_stages.get(character_id, 1) <= response.max_stage
        and PolicyEvaluator({"speech": response.policy}).is_allowed(
            "speech",
            state,
            active_character_id=character_id,
            matched_topics=topics,
        )
    )


def record_e01_acknowledgement(
    state,
    *,
    character_id,
    presented_evidence_id,
    reply,
    responses,
):
    """Persist acknowledgement only from an authorized grounded turn."""

    if (
        character_id != "C01"
        or presented_evidence_id != "E01"
        or E01_ACK_FLAG in state.flags
        or not reply.grounded
        or "PUBLIC-TRG-1120-014-E01" not in reply.source_ids
    ):
        return state

    permitted = authorized_responses(
        responses,
        state,
        character_id,
    )

    if not any(
        response.source_id == "PUBLIC-TRG-1120-014-E01"
        and response.intent == "E01_ACK"
        and response.mandatory
        for response in permitted
    ):
        return state

    return type(state).model_validate({
        **state.model_dump(),
        "flags": [*state.flags, E01_ACK_FLAG],
        "revision": state.revision + 1,
    })


def bind_approved_responses(
    plan, responses, *, question, system_prompt,
    evidence_dialogue=None,
):
    if not history_question_allowed(question):
        return plan

    intent = approved_question_intent(question)

    if evidence_dialogue is not None:
        intent = evidence_response_intent(evidence_dialogue, responses)

        if intent is None:
            return plan

    responses = tuple(
        response
        for response in responses
        if response.intent == intent
    )

    if not responses:
        return plan
    # The independently reviewed public projection replaces the whole source card.
    # The secret fact must never accompany a permitted lie in the model context.
    replaced = {response.card_id for response in responses}
    existing = plan.authorized_context.items if plan.authorized_context else ()
    items = tuple(item for item in existing if item.source_id not in replaced) + tuple(
        AuthorizedMultisourceItem(
            kind="chunk",
            item_id=response.source_id,
            source_id=response.source_id,
            score=1.0,
            methods=("catalog",),
            content=response.text,
            truth_status="character_claim",
        )
        for response in responses
    )
    context = AuthorizedMultisourceContext(items=items, text=_render_context(items))
    payload = (
        json.loads(plan.messages[1]["content"])
        if plan.messages
        else {
            "player_question": question,
        }
    )
    payload["verified_context"] = context.text
    return NPCReplyPlan(
        can_call_llm=True,
        fallback_reply=None,
        messages=(
            plan.messages[0]
            if plan.messages
            else {
                "role": "system",
                "content": system_prompt,
            },
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ),
        source_ids=tuple(item.source_id for item in items),
        authorized_context=context,
    )


def approved_response_fallback(
    plan, responses, question, *, evidence_dialogue=None,
):
    if not history_question_allowed(question):
        return None
    intent = approved_question_intent(question)
    if evidence_dialogue is not None:
        intent = evidence_response_intent(
            evidence_dialogue,
            tuple(
                response
                for response in responses
                if response.source_id in plan.source_ids
            ),
        )

        if intent is None:
            return None

    selected = [
        response
        for response in responses
        if response.intent == intent and response.source_id in plan.source_ids
    ][:3]
    if not selected:
        return None
    candidate = parse_synthesis_candidate(
        json.dumps(
            {
                "segments": [
                    {
                        "text": response.text,
                        "quotes": [
                            {"source_id": response.source_id, "quote": response.text}
                        ],
                    }
                    for response in selected
                ]
            },
            ensure_ascii=False,
        ),
        plan,
    )
    # No model-created text is exempted from semantic verification.
    # Only verbatim speech from the independently approved release is accepted.
    return VerifiedSynthesis(candidate) if candidate is not None else None


def build_approved_question_plan(
    plan: NPCReplyPlan,
    claim_requirements: tuple[tuple[str, str, bool], ...],
    *,
    allow_alibi: bool = True,
) -> NPCReplyPlan:
    """Isolate direct questions using currently authorized claims."""

    from dataclasses import replace
    from crimescene.retriever.npc_output_guard import (
        _is_plan_bound_to_context,
    )

    if not isinstance(plan, NPCReplyPlan):
        raise TypeError("NPCReplyPlan required")

    context = plan.authorized_context

    if (
        not claim_requirements
        or context is None
        or not _is_plan_bound_to_context(plan, context)
    ):
        return plan

    system, user = plan.messages
    original = json.loads(user["content"])

    normalized = normalize_npc_question(
        original["player_question"]
    )

    is_relationship = normalized == RELATION_QUESTION

    is_alibi = allow_alibi and normalized in {
        ALIBI_QUESTION,
        ALIBI_ACTIVITY_QUESTION,
    }

    if not (is_relationship or is_alibi):
        return plan

    required_ids = {
        source_id
        for source_id, _, _ in claim_requirements
    }

    if len(required_ids) != len(claim_requirements):
        return plan

    items = []

    for source_id, speech, mandatory in claim_requirements:
        matches = [
            item
            for item in context.items
            if (
                item.source_id == source_id
                and item.content == speech
                and item.truth_status == "character_claim"
            )
        ]

        if len(matches) != 1:
            return plan

        items.append(matches[0])

    narrowed = AuthorizedMultisourceContext(
        items=tuple(items),
        text=_render_context(items),
    )

    payload = {
        "player_question": original["player_question"],
        "verified_context": narrowed.text,
    }

    if "game_time" in original:
        payload["game_time"] = original["game_time"]

    result = replace(
        plan,
        messages=(
            {
                **system,
                "content": system["content"] + (
                    "\n\n[RELATIONSHIP RETRY]\n"
                    "피해자와의 관계를 먼저 설명한다.\n"
                    "직책과 피해자와의 관계를 혼동하지 않는다.\n"
                    "승인 진술에 명시된 관계만 사용한다.\n"
                    "정확한 관계가 명시되지 않았다면 실제로 "
                    "확인 가능한 역할이나 접점만 설명한다.\n"
                    "친밀도, 감정, 과거 만남을 만들어내지 않는다.\n"
                    "내부 근거나 정책의 존재를 설명하지 않는다.\n"
                    "자연스러운 1인칭으로 답한다."
                    if is_relationship else (
                        "\n\n[ALIBI CLAIM]\n"
                        "승인된 행적 진술만 사용한다.\n"
                        "행동의 주체, 시각과 장소를 변경하지 않는다.\n"
                        "승인된 거짓말의 의미를 유지한다.\n"
                        "다른 인물의 행적을 자신의 행적으로 말하지 않는다.\n"
                        "관계나 직업 설명으로 행적 질문을 대신하지 않는다.\n"
                        "내부 근거나 정책의 존재를 설명하지 않는다.\n"
                        "캐릭터의 기존 말투를 유지한다.\n"
                        "자연스러운 1인칭으로 답한다."
                    )
                ),
            },
            {
                **user,
                "content": json.dumps(
                    payload,
                    ensure_ascii=False,
                ),
            },
        ),
        source_ids=tuple(item.source_id for item in items),
        authorized_context=narrowed,
    )

    if not _is_plan_bound_to_context(result, narrowed):
        raise RuntimeError("Relationship retry binding mismatch")

    return result



def build_relationship_retry_plan(
    plan: NPCReplyPlan,
    claim_requirements: tuple[tuple[str, str, bool], ...],
) -> NPCReplyPlan:
    """Preserve the existing relationship-only API."""
    return build_approved_question_plan(
        plan,
        claim_requirements,
        allow_alibi=False,
    )
