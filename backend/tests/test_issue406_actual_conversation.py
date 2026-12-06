"""Actual release: sequential HTTP dialogue and persisted claims."""

from unittest.mock import Mock

import pytest

import test_expanded_ending_http as ending
from test_issue406_actual_release import actual_release

from crimescene.chat import npc_chat_runtime as chat_runtime
from crimescene.chat import npc_generative_synthesis as synthesis
from crimescene.chat import npc_generative_validator as validator

from crimescene.chat.llm_client import LLMProviderError

from crimescene.chat.npc_approved_responses import (
    E01_ACK_FLAG,
    authorized_responses,
    bind_approved_responses,
    load_approved_responses,
)

from crimescene.chat.npc_rag_service import (
    NPCChatRAGResult,
    NPCRAGResources,
)

from crimescene.chat.npc_shared_evidence import (
    build_shared_evidence_items,
)

from crimescene.ingest.expanded_dataset import (
    load_verified_dataset,
)

from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    _render_context,
)

from crimescene.retriever.npc_response_gate import NPCReplyPlan

from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.game_state import GameState

from crimescene.trigger.npc_stage_rules import (
    load_approved_stage_rules,
)

import json


runtime = ending.runtime

E01_SOURCE = "PUBLIC-TRG-1120-014-E01"

E20_BEFORE = "PUBLIC-TRG-1120-015-E20"

E20_AFTER = "PUBLIC-TRG-1120-016-E20"

DRAFT_FLAG = "INTERNAL_DRAFT_NOT_PUBLISHED"


@pytest.mark.parametrize(
    "order",
    [
        ("E01", "E20"),
        ("E20", "E01", "E20"),
    ],
)
@pytest.mark.parametrize(
    "mode",
    ["generated", "rejected", "provider_failure"],
)
def test_actual_e01_acknowledgement_sequence(
    runtime,
    actual_release,
    monkeypatch,
    order,
    mode,
):
    manifest, dataset, index = actual_release

    app, client, repository, sid, evidence_rules = runtime

    responses = load_approved_responses(
        manifest, dataset
    )

    speech = {
        response.source_id: response.text
        for response in responses
    }

    _, documents, _, policies = load_verified_dataset(
        dataset,
        expected_collection="case001_rag_1120_revision2",
    )

    original = next(
        document
        for document in documents
        if document.source_evidence_ids == ["E01"]
    )

    contract = manifest["approved_evidence"]["E01"]

    assert original.doc_id == contract["legacy_document_id"]

    assert original.content_hash == (
        contract["legacy_content_hash"]
    )

    # Match runtime publication only for the approved
    # E01 document. All other draft policies remain closed.
    document = original.model_copy(update={
        "required_flags": [
            flag
            for flag in original.required_flags
            if flag != DRAFT_FLAG
        ],
    })

    policy = policies[document.policy_id]

    published_policy = policy.model_copy(update={
        "required_flags": [
            flag
            for flag in policy.required_flags
            if flag != DRAFT_FLAG
        ],
    })

    evaluator = PolicyEvaluator({
        document.policy_id: published_policy,
    })

    before = repository.load_state(sid)

    current = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH01",
        "unlocked_chapters": ["CH00", "CH01"],
        "unlocked_characters": ["C01"],
        "evidence": {
            eid: {"stage": "found"}
            for eid in ("E01", "E20")
        },
        "score": sum(
            evidence_rules[eid].score
            for eid in ("E01", "E20")
        ),
        "npc_stages": {"C01": 1},
        "presented": {},
        "flags": [],
        "revision": before.revision + 1,
    })

    repository.commit_state(
        expected_state=before,
        updated_state=current,
    )

    resources = Mock(spec=NPCRAGResources)

    resources.content_version = "case001_1120"
    resources.release_version = "v0.21.0"
    resources.npc_cards = []
    resources.evidence_rules = evidence_rules
    resources.approved_responses = responses
    resources.documents = (document,)
    resources.evaluator = evaluator

    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = None

    app.state.presentation_stage_rules = (
        load_approved_stage_rules(
            index,
            manifest["approved_presentation_stage_rules"],
        )
    )

    for name in (
        "GENERATIVE_NPC",
        "NPC_LONG_TERM_MEMORY",
    ):
        monkeypatch.setenv(
            "CRIMESCENE_ENABLE_" + name,
            "true",
        )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE",
        "false",
    )

    monkeypatch.setenv(
        "CRIMESCENE_NPC_DISPLAY_SIGNING_KEY",
        "a" * 64,
    )

    monkeypatch.delenv(
        "CRIMESCENE_GENERATIVE_NPC_TEST_SESSION",
        raising=False,
    )

    contexts = []

    def prepare(
        question,
        *,
        state,
        session_store,
        evidence_dialogue=None,
        **kwargs,
    ):
        contexts.append(evidence_dialogue)

        npc = session_store.get_active_npc(state)

        assert npc == "C01"

        plan = NPCReplyPlan(
            False, "refusal", (), ()
        )

        if evidence_dialogue is not None:
            assert evidence_dialogue.evidence_ids == ("E01",)

            items = build_shared_evidence_items(
                state=state,
                character_id=npc,
                comparison=evidence_dialogue,
                documents=resources.documents,
                evaluator=evaluator,
            )

            assert len(items) == 1

            context = AuthorizedMultisourceContext(
                items=items,
                text=_render_context(items),
            )

            plan = NPCReplyPlan(
                True,
                None,
                (
                    {
                        "role": "system",
                        "content": "NPC",
                    },
                    {
                        "role": "user",
                        "content": json.dumps({
                            "player_question": question,
                            "verified_context": context.text,
                        }, ensure_ascii=False),
                    },
                ),
                tuple(
                    item.source_id
                    for item in items
                ),
                context,
            )

        plan = bind_approved_responses(
            plan,
            authorized_responses(
                responses, state, npc
            ),
            question=question,
            system_prompt="NPC",
            evidence_dialogue=evidence_dialogue,
        )

        return NPCChatRAGResult(
            npc,
            session_store.get_history(state, npc),
            plan,
        )

    def candidate(*args, **kwargs):
        if mode == "provider_failure":
            raise LLMProviderError(
                "Test provider unavailable",
                status_code=503,
            )

        return json.dumps({
            "segments": [{
                "text": speech[E01_SOURCE],
                "quotes": [{
                    "source_id": E01_SOURCE,
                    "quote": speech[E01_SOURCE],
                }],
            }],
        }, ensure_ascii=False)

    def verdict(*args, **kwargs):
        return (
            '{"segments":["SUPPORTED"],"overall":"PASS"}'
            if mode == "generated"
            else '{"segments":["REJECTED"],"overall":"REJECT"}'
        )

    monkeypatch.setattr(
        chat_runtime,
        "prepare_npc_chat_rag",
        prepare,
    )

    monkeypatch.setattr(
        synthesis,
        "generate_response",
        candidate,
    )

    monkeypatch.setattr(
        validator,
        "generate_response",
        verdict,
    )

    def structured_provider(payload, **kwargs):
        if kwargs.get("name") == "npc_character_verdict":
            return verdict()

        return candidate()

    monkeypatch.setattr(
        synthesis,
        "generate_structured_response",
        structured_provider,
    )

    url = f"/api/games/{sid}"

    selected = client.post(
        url + "/characters/C01/select"
    )

    assert selected.status_code == 200, selected.text

    acknowledged = False
    expected_presented = set()
    expected_turns = 0

    def send_chat(question, evidence_id=None):
        nonlocal expected_turns

        payload = {"question": question}

        if evidence_id is not None:
            payload["presentedEvidenceId"] = evidence_id

        response = client.post(
            url + "/chat",
            json=payload,
        )

        assert response.status_code == 200, response.text

        expected_turns += 1

        body = response.json()

        return body.get(
            "display_text",
            body.get("displayText"),
        )

    for eid in order:
        display = send_chat(
            "이 자료를 설명해 주세요.",
            eid,
        )

        expected_presented.add(eid)

        saved = repository.load_state(sid)

        assert saved.npc_stages["C01"] == 2

        assert set(saved.presented["C01"]) == (
            expected_presented
        )

        assert saved.evidence == current.evidence

        assert saved.score == current.score

        assert saved.disclosed_cards == (
            current.disclosed_cards
        )

        if eid == "E20":
            source_id = (
                E20_AFTER
                if acknowledged
                else E20_BEFORE
            )

            assert display == speech[source_id]

            assert (
                E01_ACK_FLAG in saved.flags
            ) is acknowledged

        else:
            acknowledged = True

            assert speech[E01_SOURCE] in display

            assert saved.flags.count(E01_ACK_FLAG) == 1

            history = repository.load_history(
                sid, "C01"
            )

            assert E01_SOURCE in history[-1].source_ids

            anchor = repository.load_presentation_anchor(
                sid,
                "C01",
                current_revision=saved.revision,
            )

            assert anchor is not None
            assert anchor.evidence_ids == ("E01",)

            snapshot = saved.model_dump(
                exclude={"revision"}
            )

            # Restore the E01 presentation immediately,
            # without another explicit evidence presentation.
            followup = send_chat(
                "20시 10분에 무엇을 상의했나요?"
            )

            assert followup

            assert contexts[-1] is not None

            assert contexts[-1].restored_presentation

            assert contexts[-1].comparison_only

            after = repository.load_state(sid)

            assert after.model_dump(
                exclude={"revision"}
            ) == snapshot

            assert after.flags.count(E01_ACK_FLAG) == 1

    final = repository.load_state(sid)

    assert final.flags.count(E01_ACK_FLAG) == 1

    assert set(final.presented["C01"]) == {
        "E01", "E20",
    }

    history = repository.load_history(
        sid, "C01"
    )

    assert len(history) == expected_turns

    assert all(
        "K-C01-05" not in item.source_ids
        for item in history
    )
