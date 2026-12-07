"""Offline atomic persistence and source-bound recovery (no live LLM calls).

CASE001_RECOVERY_SOURCE_ROOT uses the local original CSV and hashed dataset.
It does not assert that the unavailable production v0.20 manifest approved them.
The independent release-contract test requires that manifest explicitly.
"""

import csv
import hashlib
import json
import os
import sqlite3
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_ch01_public_responses_p0 as approval_fixtures
import test_issue368_public_evidence_retry as evidence_fixtures
from crimescene.chat import npc_chat_runtime as runtime
from crimescene.chat.expanded_personas import build_expanded_personas
from crimescene.chat.npc_approved_responses import (
    approved_response_fallback,
    authorized_responses,
    bind_approved_responses,
    load_approved_responses,
)
from crimescene.chat.npc_evidence_dialogue import EvidenceDialogueContext
from crimescene.chat.npc_evidence_recovery import restore_presented_schedule
from crimescene.chat.npc_generative_storage import pack_verified_display
from crimescene.chat.npc_generative_synthesis import parse_synthesis_candidate
from crimescene.chat.npc_rag_service import NPCChatRAGResult
from crimescene.chat.npc_session import NPCExchange, NPCSessionStore
from crimescene.chat.npc_shared_evidence import build_shared_evidence_items
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    _render_context,
)
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY, NPCReplyPlan
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.document import PlayerDocument
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.trigger.atomic_dialogue import (
    SQLiteCase001Repository,
    _StagedSessionRepository,
)

release = approval_fixtures.release
issue364_schedule_release = approval_fixtures.issue364_schedule_release
setup = evidence_fixtures.setup


QUESTIONS = (
    "평소 어떤 업무를 담당하셨나요?",
    "신기범과 어떤 관계였나요?",
    "사건 당일 밤 어디에 계셨나요?",
    "이 일정표를 설명해 주세요.",
    "이 일정표를 설명해 주세요.",
    "20시 10분에 무엇을 상의했나요?",
    "신고 전 상의와 비공개 면담은 같은 일정인가요?",
    "신기범이 신고하려던 내용은 무엇인가요?",
    "아까 말씀하신 사적인 문제는 무엇인가요?",
    "조금 더 자세히 설명해 주세요.",
    "제가 처음에 무슨 질문을 했나요?",
    "제가 마지막으로 제시한 증거는 무엇인가요?",
)


@pytest.fixture(params=["v0.20.0", "v0.21.0"])
def recovery(setup, issue364_schedule_release, monkeypatch, request):
    _, state, _, document, evaluator = setup
    manifest, root = issue364_schedule_release
    local = os.getenv("CASE001_RECOVERY_SOURCE_ROOT")
    if local:
        from crimescene.trigger.expanded_dialogue import compile_dialogue_index

        base = Path(local)
        source = (
            base / "case001_1120_source/content/case001/09_NPC_DIALOGUE_TRIGGERS.csv"
        )
        rows = list(csv.DictReader(source.open(encoding="utf-8-sig", newline="")))
        metadata = compile_dialogue_index(rows)[13]
        assert metadata["source_id"] == "TRG-1120-014"
        # Test-local source contract only; never publish or modify release approval.
        manifest = {
            "dialogue_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "approved_npc_fixed_responses": {
                metadata["source_id"]: metadata["source_sha256"]
            },
            "approved_presentation_stage_rules": {
                metadata["source_id"]: metadata["source_sha256"]
            },
        }
        root = base / "case001_1120_rag_revision2"
        dataset = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
        raw = (root / "player_documents.jsonl").read_bytes()
        assert (
            hashlib.sha256(raw).hexdigest()
            == dataset["file_hashes"]["player_documents.jsonl"]
        )
        documents = [
            PlayerDocument.model_validate_json(line)
            for line in raw.decode("utf-8-sig").splitlines()
        ]
        original = next(d for d in documents if d.source_evidence_ids == ["E01"])
        # Existing fixture policy represents a published E01 in the local game.
        document = document.model_copy(
            update={
                "body": original.body,
                "title": original.title,
                "content_hash": original.content_hash,
                "search_text": original.search_text,
            }
        )
    else:
        body = "19:40 비공개 면담\n20:10 윤태식 - 신고 전 상의"
        document = document.model_copy(
            update={
                "body": body,
                "content_hash": hashlib.sha256(body.encode()).hexdigest(),
                "search_text": document.title + "\n" + body,
            }
        )
        # Synthetic control fixture needs the same kind of partial-answer claim.
        # Real source mode above loads the unmodified original speech.
    responses = load_approved_responses(manifest, root)
    if not local:
        responses = tuple(
            replace(r, text="면담이 있었던 것은 맞습니다. 내용은 사적인 문제였습니다.")
            if r.intent == "E01_ACK"
            else r
            for r in responses
        )
    state = state.model_copy(
        update={
            "session_id": "RECOVERY-TEST",
            "unlocked_characters": ["C01"],
            "npc_stages": {"C01": 2},
            "revision": 0,
        }
    )
    resources = SimpleNamespace(
        content_version=state.content_version,
        release_version=request.param,
        documents=(document,),
        evaluator=evaluator,
        approved_responses=responses,
        personas=build_expanded_personas(),
        evidence_rules={
            "E01": EvidenceRule(
                name="신기범 일정표",
                score=0,
                holder="C01",
                prerequisites=[],
                presentation=[],
                q=[],
            )
        },
    )
    for flag in ("NPC_LONG_TERM_MEMORY", "GENERATIVE_NPC", "SEMANTIC_DIALOGUE"):
        monkeypatch.setenv("CRIMESCENE_ENABLE_" + flag, "true")
    monkeypatch.setenv("CRIMESCENE_NPC_DISPLAY_SIGNING_KEY", "a" * 64)
    monkeypatch.delenv("CRIMESCENE_GENERATIVE_NPC_TEST_SESSION", raising=False)
    return state, resources


def make_plan(question, state, resources, comparison):
    if comparison is None:
        return NPCReplyPlan(False, FALLBACK_REPLY, (), ())
    items = build_shared_evidence_items(
        state=state,
        character_id="C01",
        comparison=comparison,
        documents=resources.documents,
        evaluator=resources.evaluator,
    )
    context = AuthorizedMultisourceContext(items=items, text=_render_context(items))
    plan = NPCReplyPlan(
        True,
        None,
        (
            {"role": "system", "content": "NPC"},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "player_question": question,
                        "verified_context": context.text,
                    },
                    ensure_ascii=False,
                ),
            },
        ),
        tuple(i.source_id for i in items),
        context,
    )
    return bind_approved_responses(
        plan,
        authorized_responses(resources.approved_responses, state, "C01"),
        question=question,
        system_prompt="NPC",
        evidence_dialogue=comparison,
    )


@pytest.mark.parametrize("mode", ["empty", "rejected", "generated", "provider_failure"])
def test_atomic_twelve_turn_flow(recovery, tmp_path, monkeypatch, mode, caplog):
    state, resources = recovery
    repo = SQLiteCase001Repository(tmp_path / "game.sqlite3", retain_all_exchanges=True)
    repo.save_selection(state.session_id, "C01", state.revision)
    repo.register_state(state)
    seen_contexts = []

    def prepare(question, *, state, session_store, evidence_dialogue=None, **kwargs):
        seen_contexts.append(evidence_dialogue)
        return NPCChatRAGResult(
            "C01",
            session_store.get_history(state, "C01"),
            make_plan(question, state, resources, evidence_dialogue),
        )

    monkeypatch.setattr(runtime, "prepare_npc_chat_rag", prepare)
    monkeypatch.setattr(
        runtime,
        "classify_semantic_route",
        lambda *a, **k: runtime.SemanticRoute.INVESTIGATION,
    )

    # Provider is the only generated-answer boundary replaced; parsing, signatures,
    # permission checks, runtime fallback and SQLite atomic commit are real.
    def provider(payload, **kwargs):
        if kwargs["name"] == "npc_character_verdict":
            return (
                '{"segments":["REJECTED"],"overall":"REJECT"}'
                if mode == "rejected"
                else '{"segments":["SUPPORTED"],"overall":"PASS"}'
            )
        if mode == "provider_failure":
            from crimescene.chat.llm_client import LLMProviderError

            raise LLMProviderError(
                "provider unavailable", status_code=503, code="PROVIDER_TIMEOUT"
            )
        if mode == "empty":
            return '{"text":"","citations":[]}'
        items = json.loads(payload)["verified_context"]
        claim = next(i for i in items if i["truth_status"] == "character_claim")
        public = next(i for i in items if i["truth_status"] == "documented_in_game")
        line = next(
            line for line in public["text"].splitlines() if line.startswith("20:10")
        )
        return json.dumps(
            {
                "text": claim["text"] + f" 일정표에는 {line}라고 적혀 있습니다.",
                "citations": [claim["id"], public["id"]],
            },
            ensure_ascii=False,
        )

    import crimescene.chat.npc_generative_synthesis as synthesis

    monkeypatch.setattr(synthesis, "generate_structured_response", provider)
    answers = []
    presentation = None
    after_presentation = None
    for index, question in enumerate(QUESTIONS):
        before = state
        explicit = index == 4
        if explicit:
            state = state.model_copy(
                update={"presented": {"C01": ["E01"]}, "revision": state.revision + 1}
            )
        comparison = (
            EvidenceDialogueContext(
                session_id=state.session_id,
                character_id="C01",
                evidence_id="E01",
                revision=state.revision,
                first_presentation=True,
            )
            if explicit
            else None
        )
        staged = _StagedSessionRepository(repo)
        store = NPCSessionStore(repository=staged)
        turn = runtime.run_npc_chat(
            question,
            state=state,
            session_store=store,
            resources=resources,
            evidence_just_presented=explicit,
            evidence_dialogue=comparison,
        )
        state = repo.commit_turn(
            expected_state=before,
            updated_state=state,
            turn=turn,
            explicit_evidence_ids=("E01",) if explicit else (),
            evidence_rules=resources.evidence_rules,
        )
        answers.append(turn.display_text)
        if explicit:
            presentation = repo.load_presentation_anchor(
                state.session_id, "C01", current_revision=state.revision
            )
            after_presentation = state.model_dump(exclude={"revision"})
        if 4 <= index <= 9:
            assert turn.reply.grounded
            assert "20:10" in turn.display_text
            assert "1층 행사장" not in turn.display_text
            if mode != "generated":
                assert "19:40" in turn.display_text
                assert "실제 만남" in turn.display_text
        if index > 4:
            assert state.model_dump(exclude={"revision"}) == after_presentation
            assert (
                repo.load_presentation_anchor(
                    state.session_id, "C01", current_revision=state.revision
                )
                == presentation
            )
    assert "업무" in answers[10]
    assert "신기범 일정표" in answers[11]
    assert all(c is None for c in seen_contexts[:4])
    assert all(c.restored_presentation for c in seen_contexts[5:10])
    assert len(repo.load_history(state.session_id, "C01")) == 12
    with sqlite3.connect(tmp_path / "game.sqlite3") as connection:
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert "NPC_EVIDENCE_FOLLOWUP_RESTORED" in caplog.text


@pytest.fixture
def persisted(recovery, tmp_path):
    state, resources = recovery
    state = state.model_copy(update={"presented": {"C01": ["E01"]}, "revision": 1})
    context = EvidenceDialogueContext(state.session_id, "C01", "E01", 1, False)
    plan = make_plan(QUESTIONS[4], state, resources, context)
    # Intentionally persist the OLD claim-only fallback to reproduce the defect.
    base = approved_response_fallback(
        plan, resources.approved_responses, QUESTIONS[4], evidence_dialogue=context
    )
    signed = pack_verified_display(
        base, character_id="C01", binding=(state.session_id, 1, QUESTIONS[4])
    )
    exchange = NPCExchange(
        QUESTIONS[4],
        base.canonical_reply.text,
        base.canonical_reply.source_ids,
        1,
        signed,
    )
    from crimescene.chat.npc_evidence_memory import PresentationAnchor

    anchor = PresentationAnchor(state.session_id, "C01", ("E01",), 2)
    return state.model_copy(update={"revision": 2}), resources, exchange, anchor


@pytest.mark.parametrize("question", QUESTIONS[5:10])
def test_old_fallback_restores_from_explicit_record(persisted, question):
    state, resources, exchange, anchor = persisted
    assert restore_presented_schedule(
        question,
        state=state,
        character_id="C01",
        history=(exchange,),
        anchor=anchor,
        resources=resources,
    )


@pytest.mark.parametrize(
    "change",
    [
        "unpresented",
        "locked",
        "npc",
        "session",
        "future",
        "tampered",
        "new_topic",
        "ambiguous",
        "phase",
        "chapter",
        "stage",
        "outcome",
        "release",
        "policy",
        "comparison",
    ],
)
def test_recovery_boundaries(persisted, change):
    state, resources, exchange, anchor = persisted
    question = QUESTIONS[5]
    npc = "C01"
    if change == "unpresented":
        state = state.model_copy(update={"presented": {}})
    if change == "locked":
        state = state.model_copy(update={"evidence": {}})
    if change == "npc":
        npc = "C02"
    if change == "session":
        state = state.model_copy(update={"session_id": "OTHER"})
    if change == "future":
        anchor = replace(anchor, revision=100)
    if change == "tampered":
        exchange = replace(exchange, display_text=exchange.display_text + "x")
    if change == "new_topic":
        question = "20시 10분에 창고에 갔나요?"
    if change == "ambiguous":
        question = "그건요?"
    if change == "phase":
        from crimescene.scenario.schemas.game_state import GamePhase

        state = state.model_copy(update={"phase": GamePhase.FINISHED})
    if change == "chapter":
        state = state.model_copy(update={"current_chapter": "CH02"})
    if change == "stage":
        state = state.model_copy(update={"npc_stages": {"C01": 3}})
    if change == "outcome":
        state = state.model_copy(update={"outcome": "DONE"})
    if change == "release":
        resources = SimpleNamespace(**{**vars(resources), "release_version": "v0.19.0"})
    if change == "policy":
        resources = SimpleNamespace(
            **{**vars(resources), "evaluator": PolicyEvaluator({})}
        )
    if change == "comparison":
        anchor = replace(anchor, evidence_ids=("E01", "E02"))
    before = state.model_dump()
    assert (
        restore_presented_schedule(
            question,
            state=state,
            character_id=npc,
            history=(exchange,),
            anchor=anchor,
            resources=resources,
        )
        is None
    )
    assert state.model_dump() == before


def test_private_v020_contract():
    path = os.getenv("CASE001_RECOVERY_MANIFEST")
    if not path:
        pytest.skip("Actual v0.20.0 approval manifest not supplied")
    from crimescene.api.expanded_chapter_runtime import RELEASE_MANIFEST_CHECKSUMS

    manifest = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    digest = hashlib.sha256(
        json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    assert digest == RELEASE_MANIFEST_CHECKSUMS["v0.20.0"]
    responses = load_approved_responses(
        manifest,
        Path(os.environ["CASE001_RECOVERY_SOURCE_ROOT"]) / "case001_1120_rag_revision2",
    )
    assert any(r.intent == "E01_ACK" and r.mandatory for r in responses)


def test_existing_presentation_table_migration_and_isolation(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE npc_last_presentations (session_id TEXT NOT NULL, "
            "character_id TEXT NOT NULL, evidence_ids_json TEXT NOT NULL, "
            "state_revision INTEGER NOT NULL, PRIMARY KEY(session_id,character_id))"
        )
        db.execute(
            "INSERT INTO npc_last_presentations VALUES ('A','C01','[\"E01\"]',9)"
        )
    repo = SQLiteCase001Repository(path, retain_all_exchanges=True)
    anchor = repo.load_presentation_anchor("A", "C01", current_revision=9)
    assert anchor.evidence_ids == ("E01",) and anchor.revision == 9
    assert repo.load_presentation_anchor("A", "C01", current_revision=8) is None
    assert repo.load_presentation_anchor("A", "C02", current_revision=9) is None
    assert repo.load_presentation_anchor("B", "C01", current_revision=9) is None
    reopened = SQLiteCase001Repository(path, retain_all_exchanges=True)
    assert reopened.load_presentation_anchor("A", "C01", current_revision=10) == anchor
    with sqlite3.connect(path) as db:
        db.execute("UPDATE npc_last_presentations SET evidence_ids_json = 'invalid'")
    assert repo.load_presentation_anchor("A", "C01", current_revision=10) is None


def test_repeated_explicit_presentation_uses_latest_atomic_revision(
    persisted, tmp_path
):
    state, resources, _, _ = persisted
    repo = SQLiteCase001Repository(
        tmp_path / "repeat.sqlite3", retain_all_exchanges=True
    )
    repo.save_selection(state.session_id, "C01", state.revision)
    repo.register_state(state)
    original = state.model_dump(exclude={"revision"})
    for _ in range(2):
        context = EvidenceDialogueContext(
            state.session_id, "C01", "E01", state.revision, False
        )
        plan = make_plan(QUESTIONS[4], state, resources, context)
        verified = approved_response_fallback(
            plan, resources.approved_responses, QUESTIONS[4], evidence_dialogue=context
        )
        exchange = NPCExchange(
            QUESTIONS[4],
            verified.canonical_reply.text,
            verified.canonical_reply.source_ids,
            state.revision,
            pack_verified_display(
                verified,
                character_id="C01",
                binding=(state.session_id, state.revision, QUESTIONS[4]),
            ),
        )
        turn = runtime.NPCChatTurn(
            "C01", verified.canonical_reply, exchange, verified.display_text
        )
        state = repo.commit_turn(
            expected_state=state,
            updated_state=state,
            turn=turn,
            explicit_evidence_ids=("E01",),
            evidence_rules=resources.evidence_rules,
        )
        anchor = repo.load_presentation_anchor(
            state.session_id, "C01", current_revision=state.revision
        )
        assert anchor.revision == state.revision
        assert state.model_dump(exclude={"revision"}) == original
        assert restore_presented_schedule(
            QUESTIONS[5],
            state=state,
            character_id="C01",
            history=repo.load_history(state.session_id, "C01"),
            anchor=anchor,
            resources=resources,
        )


@pytest.mark.parametrize(
    "change",
    ["history_question", "history_future", "revision_gap", "source", "missing_record"],
)
def test_authenticity_not_just_recent_evidence(persisted, change):
    state, resources, exchange, anchor = persisted
    if change == "history_question":
        exchange = replace(exchange, user_message="평소 어떤 업무를 담당하셨나요?")
    elif change == "history_future":
        exchange = replace(exchange, state_revision=100)
    elif change == "revision_gap":
        state = state.model_copy(update={"revision": 10})
    elif change == "source":
        document = resources.documents[0].model_copy(
            update={"body": "20:10 변조된 일정표"}
        )
        resources = SimpleNamespace(**{**vars(resources), "documents": (document,)})
    elif change == "missing_record":
        anchor = None
    assert (
        restore_presented_schedule(
            QUESTIONS[5],
            state=state,
            character_id="C01",
            history=(exchange,),
            anchor=anchor,
            resources=resources,
        )
        is None
    )


@pytest.mark.parametrize(
    "raw,reason",
    [
        ("PRIVATE_SENTINEL", "INVALID_JSON"),
        ('{"segments":[]}', "NO_RELEVANT_GROUND"),
        ('{"segments":null}', "INVALID_SEGMENTS"),
        ('{"unknown":"PRIVATE_SENTINEL"}', "INVALID_SCHEMA"),
    ],
)
def test_candidate_failure_logs_are_safe(persisted, raw, reason, caplog):
    state, resources, _, _ = persisted
    context = EvidenceDialogueContext(
        state.session_id, "C01", "E01", state.revision, False
    )
    plan = make_plan(QUESTIONS[4], state, resources, context)
    assert parse_synthesis_candidate(raw, plan) is None
    records = [r for r in caplog.records if getattr(r, "npc_stage", None) == "parse"]
    assert records[-1].npc_reason == reason
    assert "PRIVATE_SENTINEL" not in caplog.text
    assert state.session_id not in caplog.text
    assert QUESTIONS[4] not in caplog.text
