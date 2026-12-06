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



def load_approved_schedule_response(manifest, dataset_root):
    """Load only the separately approved C01 E01 fixed speech."""
    approvals = manifest.get(
        "approved_npc_fixed_responses", {}
    )

    if not approvals:
        return ()

    source_id = "TRG-1120-014"

    if (
        not isinstance(approvals, dict)
        or set(approvals) != {source_id}
    ):
        raise PermissionError("Unsupported fixed response approval")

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

    matches = [
        (row, metadata)
        for row, metadata in zip(rows, index)
        if metadata["source_id"] == source_id
    ]

    if len(matches) != 1:
        raise ValueError("Fixed response source mismatch")

    row, metadata = matches[0]
    digest = metadata["source_sha256"]

    stage_approvals = manifest.get(
        "approved_presentation_stage_rules", {}
    )

    if (
        approvals[source_id] != digest
        or stage_approvals.get(source_id) != digest
        or metadata["character_id"] != "C01"
        or metadata["stage"] != 2
        or metadata["next_stage"] != 2
        or metadata["trigger_type"] != "evidence"
        or metadata["source_evidence_ids"] != "E01"
        or metadata["condition_key"] != "always"
        or metadata["output_mode"] != "fixed"
        or row["tag"] != "CLAIM"
    ):
        raise PermissionError("Fixed response approval mismatch")

    speech = row["response_text"].strip()

    if not 6 <= len(speech) <= 320 or not _safe_display(speech):
        raise PermissionError("Unsafe fixed response")

    return (
        ApprovedResponse(
            source_id="PUBLIC-TRG-1120-014-E01",
            card_id="K-C01-04",
            character_id="C01",
            intent="E01_ACK",
            text=speech,
            policy=AccessPolicy(
                required_character="C01",
                required_evidence=["E01"],
                required_presentations=["C01:E01"],
                required_npc_stage=2,
                required_flags=[],
                required_ending=None,
                required_topics=[],
                required_disclosed_cards=[],
            ),
            chapters=("CH01",),
            max_stage=2,
            mandatory=True,
        ),
    )


def is_schedule_ack_context(evidence_dialogue):
    return (
        evidence_dialogue is not None
        and evidence_dialogue.character_id == "C01"
        and evidence_dialogue.evidence_ids == ("E01",)
        and (not evidence_dialogue.comparison_only or evidence_dialogue.restored_presentation)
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
        if (
            row is None
            or row["npc_id"] != npc
            or contract["source_sha256"] != digest
            or contract["text_sha256"] != hashlib.sha256(speech.encode()).hexdigest()
            or intent not in {"ALIBI", "RELATIONSHIP"}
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
        and state.current_chapter in response.chapters
        and state.npc_stages.get(character_id, 1) <= response.max_stage
        and PolicyEvaluator({"speech": response.policy}).is_allowed(
            "speech",
            state,
            active_character_id=character_id,
            matched_topics=topics,
        )
    )


def bind_approved_responses(
    plan, responses, *, question, system_prompt,
    evidence_dialogue=None,
):
    if not history_question_allowed(question):
        return plan

    intent = {
        ALIBI_ACTIVITY_QUESTION: "ALIBI",
        ALIBI_QUESTION: "ALIBI",
        RELATION_QUESTION: "RELATIONSHIP",
    }.get(normalize_npc_question(question))

    if is_schedule_ack_context(evidence_dialogue):
        intent = "E01_ACK"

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
    intent = {
        ALIBI_ACTIVITY_QUESTION: "ALIBI",
        ALIBI_QUESTION: "ALIBI",
        RELATION_QUESTION: "RELATIONSHIP",
    }.get(
        normalize_npc_question(question)
    )
    if is_schedule_ack_context(evidence_dialogue):
        intent = "E01_ACK"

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


def build_relationship_retry_plan(
    plan: NPCReplyPlan,
    claim_requirements: tuple[tuple[str, str, bool], ...],
) -> NPCReplyPlan:
    """Retry a direct relationship question with existing approved claims."""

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

    if normalize_npc_question(
        original["player_question"]
    ) != RELATION_QUESTION:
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
