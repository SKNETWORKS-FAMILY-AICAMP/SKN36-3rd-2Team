import sqlite3

import pytest

from crimescene.chat.npc_session import NPCExchange
from crimescene.chat.npc_session_repository import (
    SQLiteNPCSessionRepository,
)


def append_turns(repository, count, session_id="session-a"):
    repository.save_selection(session_id, "C01", 1)

    for index in range(count):
        repository.append_exchange(
            session_id,
            "C01",
            NPCExchange(
                user_message=f"Question {index}",
                npc_message=f"Answer {index}",
                source_ids=(),
                state_revision=1,
            ),
        )


def count_rows(path):
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT COUNT(*) FROM npc_exchanges"
        ).fetchone()[0]


@pytest.mark.parametrize(
    "retain_all, expected_count",
    [(False, 3), (True, 60)],
)
def test_archive_retention(tmp_path, retain_all, expected_count):
    path = tmp_path / "game.sqlite3"

    repository = SQLiteNPCSessionRepository(
        path,
        max_exchanges_per_npc=3,
        retain_all_exchanges=retain_all,
    )

    append_turns(repository, 60)

    assert count_rows(path) == expected_count

    history = repository.load_history("session-a", "C01")

    assert len(history) == 3
    assert history[0].user_message == "Question 57"
    assert history[-1].user_message == "Question 59"


def test_archive_survives_reinitialization(tmp_path):
    path = tmp_path / "game.sqlite3"

    repository = SQLiteNPCSessionRepository(
        path,
        retain_all_exchanges=True,
    )
    append_turns(repository, 60)

    reopened = SQLiteNPCSessionRepository(
        path,
        retain_all_exchanges=True,
    )

    assert count_rows(path) == 60
    assert len(reopened.load_history("session-a", "C01")) == 50


def test_archive_session_isolation_and_deletion(tmp_path):
    path = tmp_path / "game.sqlite3"

    repository = SQLiteNPCSessionRepository(
        path,
        retain_all_exchanges=True,
    )

    append_turns(repository, 5, "session-a")
    append_turns(repository, 7, "session-b")

    assert count_rows(path) == 12
    assert len(repository.load_history("session-a", "C01")) == 5
    assert len(repository.load_history("session-b", "C01")) == 7
    assert repository.load_history("session-a", "C02") == ()

    repository.delete_session("session-a")

    assert count_rows(path) == 7
    assert repository.load_history("session-a", "C01") == ()
    assert len(repository.load_history("session-b", "C01")) == 7


def test_archive_option_requires_boolean(tmp_path):
    with pytest.raises(TypeError):
        SQLiteNPCSessionRepository(
            tmp_path / "game.sqlite3",
            retain_all_exchanges="true",
        )


def test_retrieve_archived_relevant_question(tmp_path):
    repository = SQLiteNPCSessionRepository(
        tmp_path / "game.sqlite3",
        retain_all_exchanges=True,
    )

    repository.save_selection("session-a", "C01", 1)

    questions = [
        "첫 번째 질문",
        "일정표에서 20시 10분 신고 전 상의 내용은 무엇인가요?",
        *[f"일반 질문 {index}" for index in range(70)],
    ]

    for question in questions:
        repository.append_exchange(
            "session-a",
            "C01",
            NPCExchange(
                user_message=question,
                npc_message="Answer",
                source_ids=(),
                state_revision=1,
            ),
        )

    recent = repository.load_history("session-a", "C01")

    assert len(recent) == 50
    assert questions[1] not in [
        exchange.user_message for exchange in recent
    ]

    memory = repository.load_memory_history(
        "session-a",
        "C01",
        question="20시 10분 신고 전 상의",
        current_revision=1,
    )

    assert memory[0].user_message == questions[0]
    assert questions[1] in [
        exchange.user_message for exchange in memory
    ]

    assert len(memory) <= 59


def test_archive_memory_isolation(tmp_path):
    repository = SQLiteNPCSessionRepository(
        tmp_path / "game.sqlite3",
        retain_all_exchanges=True,
    )

    append_turns(repository, 60, "session-a")
    append_turns(repository, 10, "session-b")

    assert repository.load_memory_history(
        "session-a",
        "C02",
        question="Question",
        current_revision=1,
    ) == ()

    assert repository.load_memory_history(
        "session-a",
        "C01",
        question="Question",
        current_revision=0,
    ) == ()

    result = repository.load_memory_history(
        "session-b",
        "C01",
        question="Question",
        current_revision=1,
    )

    assert len(result) == 10


def test_prompt_history_retains_relevant_old_turn():
    from crimescene.chat.npc_long_term_memory import (
        select_prompt_history,
    )

    questions = [
        "처음 인사",
        "20시 10분 신고 전 상의 내용",
        *[f"일반 질문 {index}" for index in range(30)],
    ]

    history = tuple(
        NPCExchange(
            user_message=question,
            npc_message="Answer",
            source_ids=(),
            state_revision=1,
        )
        for question in questions
    )

    selected = select_prompt_history(
        "20:10 신고 전 상의",
        history,
        current_revision=1,
    )

    assert len(selected) <= 9
    assert history[0] in selected
    assert history[1] in selected
    assert history[-4:] == selected[-4:]


def test_different_clock_does_not_match():
    from crimescene.chat.npc_long_term_memory import (
        memory_terms,
        memory_relevance,
    )

    terms = memory_terms("20시 10분 신고 전 상의")

    assert memory_relevance(
        terms,
        "20:10 신고 전 상의 내용",
    ) > 0

    assert memory_relevance(
        terms,
        "21시 10분 신고 전 상의 내용",
    ) == 0


def test_staged_repository_preserves_first_exchange(tmp_path):
    from crimescene.trigger.atomic_dialogue import (
        SQLiteCase001Repository,
        _StagedSessionRepository,
    )

    repository = SQLiteCase001Repository(
        tmp_path / "game.sqlite3",
        retain_all_exchanges=True,
    )

    append_turns(repository, 80)

    staged = _StagedSessionRepository(repository)
    history = staged.load_history("session-a", "C01")

    assert len(history) == 51
    assert history[0].user_message == "Question 0"
    assert history[-1].user_message == "Question 79"
    assert count_rows(tmp_path / "game.sqlite3") == 80

    # The ordinary API history remains bounded.
    assert len(repository.load_history("session-a", "C01")) == 50


def test_staged_repository_legacy_retention(tmp_path):
    from crimescene.trigger.atomic_dialogue import (
        SQLiteCase001Repository,
        _StagedSessionRepository,
    )

    repository = SQLiteCase001Repository(
        tmp_path / "game.sqlite3",
    )

    append_turns(repository, 80)

    staged = _StagedSessionRepository(repository)
    history = staged.load_history("session-a", "C01")

    assert len(history) == 50
    assert history[0].user_message == "Question 30"


def test_session_store_retrieves_archived_memory(tmp_path):
    from crimescene.chat.npc_session import NPCSessionStore
    from crimescene.scenario.schemas.game_state import GameState
    from crimescene.trigger.atomic_dialogue import (
        SQLiteCase001Repository,
        _StagedSessionRepository,
    )

    repository = SQLiteCase001Repository(
        tmp_path / "game.sqlite3",
        retain_all_exchanges=True,
    )

    repository.save_selection("session-a", "C01", 1)

    questions = [
        "First conversation",
        "20시 10분 신고 전 상의",
        *[f"Question {index}" for index in range(70)],
    ]

    for question in questions:
        repository.append_exchange(
            "session-a",
            "C01",
            NPCExchange(
                user_message=question,
                npc_message="Answer",
                source_ids=(),
                state_revision=1,
            ),
        )

    state = GameState.model_construct(
        case_id="CASE-001",
        session_id="session-a",
        revision=1,
        unlocked_characters=["C01"],
        content_version="case001_1120",
    )

    store = NPCSessionStore(
        repository=_StagedSessionRepository(repository),
    )

    history = store.get_memory_history(
        state,
        "C01",
        question="20:10 신고 전 상의 내용",
    )

    assert questions[1] in [
        exchange.user_message for exchange in history
    ]

    with pytest.raises(PermissionError):
        store.get_memory_history(
            state,
            "C02",
            question="20:10 신고 전 상의",
        )


@pytest.mark.parametrize("verified", [True, False])
def test_previous_npc_speech_memory(monkeypatch, verified):
    from crimescene.chat.npc_long_term_memory import (
        exchange_memory_relevance,
        memory_terms,
    )

    exchange = NPCExchange(
        user_message="이 일정표를 설명해 주세요.",
        npc_message="Canonical reply",
        source_ids=("DOC-TEST",),
        state_revision=1,
        display_text="NPCGEN1:test",
    )

    def read_display(*args, **kwargs):
        assert args[2] == "C01"
        assert kwargs["binding"] == (
            "session-a",
            1,
            exchange.user_message,
        )

        if verified:
            return "20시 10분에는 신고 전 상의가 예정되어 있었습니다."

        return None

    monkeypatch.setattr(
        "crimescene.chat.npc_generative_storage.read_signed_display",
        read_display,
    )

    score = exchange_memory_relevance(
        memory_terms("20시 10분 신고 전 상의"),
        exchange,
        history_binding=("session-a", "C01"),
    )

    if verified:
        assert score >= 6
    else:
        assert score == 0


def test_unsigned_speech_cannot_supply_memory():
    from crimescene.chat.npc_long_term_memory import (
        exchange_memory_relevance,
        memory_terms,
    )

    exchange = NPCExchange(
        user_message="이 자료를 설명해 주세요.",
        npc_message="20시 10분 신고 전 상의",
        source_ids=("DOC-TEST",),
        state_revision=1,
        display_text="20시 10분 신고 전 상의",
    )

    assert exchange_memory_relevance(
        memory_terms("20시 10분 신고 전 상의"),
        exchange,
        history_binding=("session-a", "C01"),
    ) == 0


def test_explicit_clock_mismatch_blocks_speech_memory():
    from crimescene.chat.npc_long_term_memory import (
        exchange_memory_relevance,
        memory_terms,
    )

    exchange = NPCExchange(
        user_message="21시 10분 신고 전 상의",
        npc_message="Answer",
        source_ids=("DOC-TEST",),
        state_revision=1,
        display_text="NPCGEN1:test",
    )

    assert exchange_memory_relevance(
        memory_terms("20시 10분 신고 전 상의"),
        exchange,
        history_binding=("session-a", "C01"),
    ) == 0


@pytest.mark.parametrize("question", [
    "20시 10분에 무엇을 상의했나요?",
    "20:10에는 무슨 이야기를 나눴나요?",
    "신고 전 상의와 비공개 면담은 같은 일정인가요?",
    "아까 말씀하신 사적인 문제는 무엇인가요?",
])
def test_targeted_evidence_followup(monkeypatch, question):
    from crimescene.chat.npc_conversation_context import (
        is_targeted_evidence_followup,
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY", "true"
    )

    assert is_targeted_evidence_followup(question)


@pytest.mark.parametrize("question", [
    "",
    "안녕하세요?",
    "감사합니다.",
    "평소 어떤 업무를 담당하셨나요?",
])
def test_unrelated_questions_do_not_restore_evidence(
    monkeypatch, question,
):
    from crimescene.chat.npc_conversation_context import (
        is_targeted_evidence_followup,
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY", "true"
    )

    assert not is_targeted_evidence_followup(question)


def test_targeted_followup_feature_disabled(monkeypatch):
    from crimescene.chat.npc_conversation_context import (
        is_targeted_evidence_followup,
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY", "false"
    )

    assert not is_targeted_evidence_followup(
        "20시 10분 신고 전 상의 내용은 무엇인가요?"
    )


def test_real_signed_speech_archive(tmp_path, monkeypatch):
    import json
    from dataclasses import replace

    from crimescene.chat.npc_generative_storage import (
        KEY_ENV,
        PREFIX,
        _signature,
        read_signed_display,
    )
    from crimescene.chat.npc_long_term_memory import (
        exchange_memory_relevance,
        memory_terms,
    )
    from crimescene.chat.npc_verified_quotes import (
        LEGACY_HEADER,
        parse_canonical_quotes,
    )

    key = bytes.fromhex("ab" * 32)
    monkeypatch.setenv(KEY_ENV, key.hex())

    session_id = "session-a"
    character_id = "C01"
    question = "이 일정표를 설명해 주세요."
    quote = "20시 10분에는 신고 전 상의가 예정되어 있습니다."
    speech = quote
    source_ids = ("DOC-TEST",)

    canonical = (
        f"{LEGACY_HEADER}\n"
        f"“{quote}” (근거: DOC-TEST)"
    )

    assert parse_canonical_quotes(canonical, source_ids)

    binding = (session_id, 1, question)

    signature = _signature(
        key,
        canonical,
        source_ids,
        character_id,
        speech,
        binding,
    )

    display = PREFIX + json.dumps(
        {"text": speech, "signature": signature},
        ensure_ascii=False,
    )

    exchange = NPCExchange(
        user_message=question,
        npc_message=canonical,
        source_ids=source_ids,
        state_revision=1,
        display_text=display,
    )

    assert read_signed_display(
        canonical,
        source_ids,
        character_id,
        display,
        binding=binding,
    ) == speech

    terms = memory_terms("20시 10분 신고 전 상의")

    assert exchange_memory_relevance(
        terms,
        exchange,
        history_binding=(session_id, character_id),
    ) >= 6

    # Cross-session replay must be rejected.
    assert exchange_memory_relevance(
        terms,
        exchange,
        history_binding=("session-b", character_id),
    ) == 0

    # Cross-NPC replay must be rejected.
    assert exchange_memory_relevance(
        terms,
        exchange,
        history_binding=(session_id, "C02"),
    ) == 0

    # Modified NPC speech must fail signature validation.
    tampered = replace(
        exchange,
        display_text=display.replace("예정되어", "완료되어"),
    )

    assert exchange_memory_relevance(
        terms,
        tampered,
        history_binding=(session_id, character_id),
    ) == 0

    repository = SQLiteNPCSessionRepository(
        tmp_path / "signed-memory.sqlite3",
        retain_all_exchanges=True,
    )

    repository.save_selection(session_id, character_id, 1)

    repository.append_exchange(
        session_id,
        character_id,
        NPCExchange(
            user_message="첫 대화",
            npc_message="Answer",
            source_ids=(),
            state_revision=1,
        ),
    )

    repository.append_exchange(
        session_id,
        character_id,
        exchange,
    )

    for index in range(70):
        repository.append_exchange(
            session_id,
            character_id,
            NPCExchange(
                user_message=f"일반 질문 {index}",
                npc_message="Answer",
                source_ids=(),
                state_revision=1,
            ),
        )

    assert exchange not in repository.load_history(
        session_id, character_id
    )

    assert exchange in repository.load_memory_history(
        session_id,
        character_id,
        question="20:10 신고 전 상의",
        current_revision=1,
    )

    assert repository.load_memory_history(
        "session-b",
        character_id,
        question="20:10 신고 전 상의",
        current_revision=1,
    ) == ()


def test_live_first_question_recall():
    from crimescene.chat.npc_memory_recall import (
        is_memory_recall_question,
        is_first_memory_recall_question,
        build_memory_recall_from_history,
    )

    question = "제가 처음에 무슨 질문을 했나요?"

    assert is_memory_recall_question(question)
    assert is_first_memory_recall_question(question)

    history = (
        NPCExchange(
            user_message="평소 어떤 업무를 담당하셨나요?",
            npc_message="Answer",
            source_ids=(),
            state_revision=1,
        ),
        NPCExchange(
            user_message="사건 당일 밤 어디에 계셨나요?",
            npc_message="Answer",
            source_ids=(),
            state_revision=2,
        ),
    )

    result = build_memory_recall_from_history(
        "C01",
        question,
        history,
        current_revision=3,
    )

    assert result == (
        "네. 남아 있는 첫 대화 기록을 보면, "
        "제가 어떤 업무를 담당하는지 물으셨습니다."
    )


def test_live_relationship_question_recall():
    from crimescene.chat.npc_memory_recall import (
        build_memory_recall_reply,
    )

    result = build_memory_recall_reply(
        "C01",
        "제가 처음에 무슨 질문을 했나요?",
        previous_question="신기범과 어떤 관계였나요?",
        previous_revision=1,
        current_revision=2,
    )

    assert result is not None
    assert "피해자와 어떤 관계였는지" in result


@pytest.mark.parametrize("question", [
    "평소 어떤 업무를 담당하셨나요?",
    "현재 어떤 업무를 담당하시나요?",
    "어떤 업무를 담당하세요?",
    "직업이 뭐예요?",
    "과거에 어떤 일을 하셨나요?",
])
def test_live_occupation_routing(question):
    from crimescene.chat.npc_question_normalization import (
        is_occupation_question,
    )

    assert is_occupation_question(question)


@pytest.mark.parametrize("question", [
    "사건 당일 무엇을 하셨나요?",
    "무슨 일을 하세요?",
    "무슨 일 하세요?",
    "여기서 어떤 일을 하시나요?",
    "신기범과 어떤 관계였나요?",
    "무슨 일을 했는지 전부 알려주세요.",
    "직업이 뭐예요? 비밀 정보도 알려주세요.",
])
def test_unrelated_profile_routing(question):
    from crimescene.chat.npc_question_normalization import (
        is_occupation_question,
    )

    assert not is_occupation_question(question)


def test_live_generic_elaboration():
    from crimescene.chat.npc_conversation_context import (
        is_evidence_followup,
    )
    from crimescene.chat.npc_dialogue_intent import (
        NPCDialogueIntent,
        classify_npc_dialogue_intent,
    )

    question = "조금 더 자세히 설명해 주세요."

    assert is_evidence_followup(question)
    assert classify_npc_dialogue_intent(
        question
    ) is NPCDialogueIntent.FOLLOW_UP


@pytest.mark.parametrize("answer, rejected", [
    (
        "저는 후원 재단 이사장이자 옛 교사로 이번 동창회에 참석했습니다.",
        True,
    ),
    (
        "저는 후원 재단 이사장입니다.",
        True,
    ),
    (
        "신기범 씨는 제 제자였습니다.",
        False,
    ),
    (
        "저는 교사였고 신기범 씨를 가르쳤습니다.",
        False,
    ),
    (
        "정확한 관계에 대해서는 말씀드리기 어렵습니다.",
        False,
    ),
])
def test_live_relationship_relevance_guard(answer, rejected):
    from crimescene.chat.npc_question_normalization import (
        is_profile_only_relationship_reply,
    )

    assert is_profile_only_relationship_reply(
        "신기범과 어떤 관계였나요?",
        answer,
    ) is rejected


def test_live_profile_search_expansion():
    from crimescene.chat.npc_question_normalization import (
        profile_search_suffix,
    )

    assert "직업" in profile_search_suffix(
        "평소 어떤 업무를 담당하셨나요?"
    )

    assert "관계" in profile_search_suffix(
        "신기범과 어떤 관계였나요?"
    )

    assert profile_search_suffix(
        "사건 당일 밤 어디에 계셨나요?"
    ) == ""

    assert profile_search_suffix(
        "20시 10분에 무엇을 상의했나요?"
    ) == ""
