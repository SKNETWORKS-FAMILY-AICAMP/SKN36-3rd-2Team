"""Separately published speech; never grant access to its underlying secret card."""

import csv
import hashlib
import json
from dataclasses import dataclass

from crimescene.chat.npc_generative_synthesis import parse_synthesis_candidate
from crimescene.chat.npc_generative_validator import VerifiedSynthesis, _safe_display
from crimescene.chat.npc_input_security import history_question_allowed
from crimescene.chat.npc_question_normalization import (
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


def load_approved_responses(manifest, dataset_root):
    """Called only after release authorization; source hashes bind review to content."""
    contracts = manifest.get("approved_npc_responses", [])
    if not contracts:
        return ()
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
    return tuple(results)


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


def bind_approved_responses(plan, responses, *, question, system_prompt):
    if not history_question_allowed(question):
        return plan

    intent = {
        ALIBI_QUESTION: "ALIBI",
        RELATION_QUESTION: "RELATIONSHIP",
    }.get(normalize_npc_question(question))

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


def approved_response_fallback(plan, responses, question):
    if not history_question_allowed(question):
        return None
    intent = {ALIBI_QUESTION: "ALIBI", RELATION_QUESTION: "RELATIONSHIP"}.get(
        normalize_npc_question(question)
    )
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
