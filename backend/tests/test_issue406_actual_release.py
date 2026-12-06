"""Offline integration tests against the exact private release.

Private source files are never committed.
Provider responses are mocked; no external API calls.
"""

import csv
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_ch01_public_responses_p0 as public
import test_expanded_ending_http as ending

from test_issue406_fixed_evidence_http import (
    test_fixed_speech_http_transaction,
)

from crimescene.chat import npc_chat_runtime as runtime_module
from crimescene.chat.llm_client import LLMProviderError
from crimescene.chat.npc_approved_responses import (
    authorized_responses,
    bind_approved_responses,
    load_approved_responses,
)
from crimescene.chat.npc_rag_service import NPCChatRAGResult
from crimescene.retriever.npc_response_gate import NPCReplyPlan
from crimescene.trigger.expanded_dialogue import compile_dialogue_index


runtime = ending.runtime
environment = public.environment
generative_environment = public.generative_environment


@pytest.fixture(scope="module")
def actual_release():
    if os.getenv("CASE001_TEST_ISSUE406_ACTUAL") != "1":
        pytest.skip("Private release verification not requested")

    local = Path(__file__).resolve().parents[2] / ".local"

    manifest_path = (
        local
        / "issue406-v0.21.0-candidate"
        / "manifest.json"
    )

    dataset = local / "case001_1120_rag_revision2"

    source = (
        local
        / "case001_1120_source"
        / "content/case001/09_NPC_DIALOGUE_TRIGGERS.csv"
    )

    assert manifest_path.is_file()
    assert source.is_file()
    assert dataset.is_dir()

    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8-sig")
    )

    digest = hashlib.sha256(
        json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    assert digest == (
        "f93e2da4518cfc428a1ca89ab135dcec9"
        "c2f4fea0553684eb83ca8dc40df8573"
    )

    assert hashlib.sha256(
        source.read_bytes()
    ).hexdigest() == manifest["dialogue_source_sha256"]

    with source.open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        rows = list(csv.DictReader(handle))

    index = compile_dialogue_index(rows)

    assert len(index) == 166

    responses = load_approved_responses(
        manifest, dataset
    )

    assert len(responses) == 33

    return manifest, dataset, index


# Reuse the existing HTTP test cases with real contracts
# instead of the synthetic fixture data.

@pytest.fixture
def fixed_release(actual_release):
    return actual_release


@pytest.fixture
def combined_release(actual_release):
    return actual_release


@pytest.fixture
def schedule_release(actual_release):
    return actual_release


INITIAL_CASES = [
    (
        "C01",
        "MEETING",
        "신기범을 만났어요?",
        "PUBLIC-K-C01-04-MEETING",
    ),
    (
        "C02",
        "ALIBI",
        "그날 밤 어디에 있었어요?",
        "PUBLIC-K-C02-05-ALIBI",
    ),
    (
        "C04",
        "CCTV_FAILURE",
        "CCTV가 왜 꺼졌어요?",
        "PUBLIC-K-C04-02-CCTV_FAILURE",
    ),
]


@pytest.mark.parametrize(
    "npc,intent,question,source_id",
    INITIAL_CASES,
)
@pytest.mark.parametrize(
    "mode",
    ["generated", "rejected", "provider_failure"],
)
def test_actual_initial_claim_runtime(
    actual_release,
    generative_environment,
    monkeypatch,
    npc,
    intent,
    question,
    source_id,
    mode,
):
    manifest, dataset, _ = actual_release

    _, store, prepare, generator, verifier, _ = (
        generative_environment
    )

    current = public.state(npc)
    store.select_npc(current, npc)

    responses = load_approved_responses(
        manifest, dataset
    )

    permitted = authorized_responses(
        responses, current, npc
    )

    selected = tuple(
        response
        for response in permitted
        if response.intent == intent
    )

    assert len(selected) == 1

    response = selected[0]

    assert response.source_id == source_id
    assert response.mandatory

    plan = bind_approved_responses(
        NPCReplyPlan(False, "refusal", (), ()),
        permitted,
        question=question,
        system_prompt="NPC",
    )

    assert plan.source_ids == (source_id,)
    assert response.text in plan.authorized_context.text
    assert response.card_id not in plan.source_ids

    prepare.return_value = NPCChatRAGResult(
        npc, (), plan
    )

    # Isolate the actual generation/validation/fallback path.
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE",
        "false",
    )

    monkeypatch.delenv(
        "CRIMESCENE_GENERATIVE_NPC_TEST_SESSION",
        raising=False,
    )

    if mode == "provider_failure":
        generator.side_effect = LLMProviderError(
            "Test provider unavailable",
            status_code=503,
        )

    else:
        generator.return_value = json.dumps({
            "segments": [{
                "text": response.text,
                "quotes": [{
                    "source_id": response.source_id,
                    "quote": response.text,
                }],
            }],
        }, ensure_ascii=False)

        verifier.return_value = (
            '{"segments":["SUPPORTED"],"overall":"PASS"}'
            if mode == "generated"
            else '{"segments":["REJECTED"],"overall":"REJECT"}'
        )

    turn = runtime_module.run_npc_chat(
        question,
        state=current,
        session_store=store,
        resources=SimpleNamespace(
            approved_responses=responses,
        ),
    )

    assert turn.reply.grounded
    assert turn.reply.source_ids == (source_id,)
    assert turn.display_text == response.text

    assert generator.call_count >= 1
    assert turn.exchange.display_text.startswith(
        "NPCGEN1:"
    )

    history = store.get_history(current, npc)

    assert len(history) == 1
    assert history[0].source_ids == (source_id,)
    assert response.card_id not in history[0].source_ids
