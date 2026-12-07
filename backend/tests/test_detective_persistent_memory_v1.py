import pytest

from crimescene.chat import detective_jobs as jobs
from crimescene.chat import detective_ollama as service
from crimescene.chat.detective_memory import InvestigationMemory
from crimescene.chat.detective_persistence import PersistenceConflict
from crimescene.scenario.game_progress import create_initial_state
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
)
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


def register(repo, sid):
    state = create_initial_state(sid).model_copy(
        update={"phase": GamePhase.INVESTIGATION}
    )

    repo.save_selection(
        sid,
        state.unlocked_characters[0],
        state.revision,
    )

    repo.register_state(state)
    return state


@pytest.fixture
def setup(tmp_path):
    repo = SQLiteCase001Repository(
        tmp_path / "game.sqlite3"
    )

    state = register(repo, "session-a")
    storage = repo.detective_memory_storage()

    return repo, state, storage


def read(store, state, storage):
    scope, memory_scope = storage.scopes(state)

    return store.read(
        state.session_id,
        scope,
        memory_scope=memory_scope,
        expected_state=state,
    )


def start(store, state, storage, question):
    scope, memory_scope = storage.scopes(state)

    return store.start(
        session_id=state.session_id,
        scope=scope,
        memory_scope=memory_scope,
        expected_state=state,
        question=question,
        context={"evidence": []},
        validate=lambda: None,
    )


class ImmediateThread:
    def __init__(self, target, **kwargs):
        self.target = target

    def start(self):
        self.target()


def test_hypothesis_survives_restart(setup):
    repo, state, storage = setup

    first = jobs.DetectiveJobStore(storage=storage)

    start(
        first, state, storage,
        "가설: 두 일정이 관련되어 있다.",
    )

    # Reopen the SQLite file with a new repository.
    reopened = SQLiteCase001Repository(repo._path)
    restored_storage = reopened.detective_memory_storage()

    second = jobs.DetectiveJobStore(
        storage=restored_storage
    )

    result = read(
        second, state, restored_storage
    )

    assert result["hypotheses"][0]["id"] == 1
    assert len(result["turns"]) == 1
    assert result["job"] is None


def test_hypothesis_revision_survives_restart(setup):
    _, state, storage = setup

    first = jobs.DetectiveJobStore(storage=storage)

    start(first, state, storage, "가설: 첫 번째 가설")
    start(first, state, storage, "가설 수정 1: 수정한 가설")

    second = jobs.DetectiveJobStore(storage=storage)

    assert read(
        second, state, storage
    )["hypotheses"][0]["text"] == "수정한 가설"

    start(second, state, storage, "가설 철회 1")

    third = jobs.DetectiveJobStore(storage=storage)

    assert read(
        third, state, storage
    )["hypotheses"] == []

    start(third, state, storage, "가설: 새로운 가설")

    assert read(
        third, state, storage
    )["hypotheses"][0]["id"] == 2


def test_completed_turn_survives_restart(
    setup, monkeypatch
):
    _, state, storage = setup

    monkeypatch.setattr(jobs, "Thread", ImmediateThread)

    monkeypatch.setattr(
        service,
        "generate_reply",
        lambda *args, **kwargs: {
            "answer": "검증이 필요합니다.",
            "evidenceIds": [],
            "model": service.MODEL,
        },
    )

    first = jobs.DetectiveJobStore(storage=storage)

    start(first, state, storage, "기록을 분석해 줘.")

    second = jobs.DetectiveJobStore(storage=storage)

    result = read(second, state, storage)

    assert result["turns"][0]["answer"] == "검증이 필요합니다."
    assert result["job"] is None

    assert storage.load(state).memory.questions == [
        "기록을 분석해 줘."
    ]


def test_generated_answer_not_used_as_fact(
    setup, monkeypatch
):
    _, state, storage = setup

    monkeypatch.setattr(jobs, "Thread", ImmediateThread)

    histories = []

    def generate(context, question, *, history):
        histories.append(history)

        return {
            "answer": "AI_ANSWER_SENTINEL",
            "evidenceIds": [],
            "model": service.MODEL,
        }

    monkeypatch.setattr(
        service, "generate_reply", generate
    )

    first = jobs.DetectiveJobStore(storage=storage)

    start(first, state, storage, "첫 질문")

    second = jobs.DetectiveJobStore(storage=storage)

    start(second, state, storage, "두 번째 질문")

    assert histories[1] == [
        {"question": "첫 질문"}
    ]

    assert "AI_ANSWER_SENTINEL" not in str(histories[1])


def test_failed_turn_not_persisted(setup, monkeypatch):
    _, state, storage = setup

    monkeypatch.setattr(jobs, "Thread", ImmediateThread)

    def fail(*args, **kwargs):
        raise service.DetectiveChatError("실패", 503)

    monkeypatch.setattr(
        service, "generate_reply", fail
    )

    store = jobs.DetectiveJobStore(storage=storage)

    start(store, state, storage, "실패하는 질문")

    assert read(
        store, state, storage
    )["job"]["status"] == "failed"

    snapshot = storage.load(state)

    assert snapshot.token is None
    assert snapshot.turns == []
    assert snapshot.memory.questions == []


def test_chapter_change_preserves_hypotheses(setup):
    repo, state, storage = setup

    first = jobs.DetectiveJobStore(storage=storage)

    start(first, state, storage, "가설: 관련 가능성")

    updated = state.model_copy(update={
        "current_chapter": "CH01",
        "unlocked_chapters": ["CH00", "CH01"],
        "revision": state.revision + 1,
    })

    repo.commit_state(
        expected_state=state,
        updated_state=updated,
    )

    second = jobs.DetectiveJobStore(storage=storage)

    result = read(second, updated, storage)

    assert len(result["hypotheses"]) == 1
    assert result["turns"] == []
    assert result["job"] is None


def test_protected_scope_resets_memory(setup):
    repo, state, storage = setup

    first = jobs.DetectiveJobStore(storage=storage)

    start(first, state, storage, "가설: OLD_MEMORY")

    updated = state.model_copy(update={
        "evidence": {
            "E26": EvidenceState(stage="found"),
        },
        "revision": state.revision + 1,
    })

    repo.commit_state(
        expected_state=state,
        updated_state=updated,
    )

    second = jobs.DetectiveJobStore(storage=storage)

    result = read(second, updated, storage)

    assert result["hypotheses"] == []
    assert result["turns"] == []
    assert "OLD_MEMORY" not in str(result)
    assert storage.load(updated).memory.questions == []


def test_stale_game_revision_rejected(setup):
    repo, state, storage = setup

    updated = state.model_copy(update={
        "revision": state.revision + 1
    })

    repo.commit_state(
        expected_state=state,
        updated_state=updated,
    )

    with pytest.raises(PersistenceConflict):
        storage.save(
            state,
            None,
            InvestigationMemory(),
            [],
        )


def test_stale_memory_token_rejected(setup):
    _, state, storage = setup

    first = storage.load(state)
    second = storage.load(state)

    token = storage.save(
        state,
        first.token,
        first.memory,
        [],
    )

    with pytest.raises(PersistenceConflict):
        storage.save(
            state,
            second.token,
            second.memory,
            [],
        )

    assert storage.load(state).token == token


def test_session_isolation(setup):
    repo, state, storage = setup

    other = register(repo, "session-b")

    first = jobs.DetectiveJobStore(storage=storage)

    start(first, state, storage, "가설: PRIVATE_A")

    second = jobs.DetectiveJobStore(storage=storage)

    result = read(second, other, storage)

    assert result["hypotheses"] == []
    assert result["turns"] == []
    assert "PRIVATE_A" not in str(result)


def test_game_delete_cascades(setup):
    repo, state, storage = setup

    storage.save(
        state, None, InvestigationMemory(), []
    )

    with repo._connect() as db:
        db.execute(
            "DELETE FROM game_states WHERE session_id = ?",
            (state.session_id,),
        )

        row = db.execute(
            """
            SELECT COUNT(*) FROM detective_memory_snapshots
            WHERE session_id = ?
            """,
            (state.session_id,),
        ).fetchone()

        assert row[0] == 0


def test_empty_read_does_not_create_snapshot(setup):
    repo, state, storage = setup

    store = jobs.DetectiveJobStore(storage=storage)

    assert read(
        store, state, storage
    )["turns"] == []

    with repo._connect() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM detective_memory_snapshots"
        ).fetchone()[0]

        assert count == 0



def owned_client(repo, session_id):
    import hashlib
    import hmac

    from fastapi.testclient import TestClient
    from crimescene.api.app import create_app

    secret = "detective-persistence-test-secret-12345"

    app = create_app(
        repo,
        session_secret=secret,
    )

    client = TestClient(app)

    token = hmac.new(
        secret.encode("utf-8"),
        session_id.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    client.cookies.set(
        "case001_owner",
        token,
    )

    return client


def enable_persistence(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_PERSISTENCE_ENABLED", "1"
    )


def test_http_restart_and_session_isolation(
    setup, monkeypatch
):
    repo, state, _ = setup

    enable_persistence(monkeypatch)

    other = register(repo, "session-b")

    prefix = f"/api/games/{state.session_id}/detective"

    with owned_client(repo, state.session_id) as client:
        response = client.post(
            prefix + "/jobs",
            json={"question": "가설: PRIVATE_A"},
        )

        assert response.status_code == 202

        result = client.get(prefix + "/conversation")

        assert result.status_code == 200
        assert result.json()["hypotheses"][0]["text"] == (
            "PRIVATE_A"
        )

    # New application and repository instances.
    reopened = SQLiteCase001Repository(repo._path)

    with owned_client(reopened, state.session_id) as client:
        result = client.get(prefix + "/conversation")

        assert result.status_code == 200
        assert result.json()["hypotheses"][0]["text"] == (
            "PRIVATE_A"
        )

        assert result.json()["job"] is None

        unauthorized = client.get(
            f"/api/games/{other.session_id}"
            "/detective/conversation"
        )

        assert unauthorized.status_code == 404

    with owned_client(reopened, other.session_id) as client:
        result = client.get(
            f"/api/games/{other.session_id}"
            "/detective/conversation"
        )

        assert result.status_code == 200
        assert result.json()["hypotheses"] == []
        assert result.json()["turns"] == []

        unauthorized = client.get(
            prefix + "/conversation"
        )

        assert unauthorized.status_code == 404
        assert "PRIVATE_A" not in unauthorized.text


def test_http_completed_turn_restored(
    setup, monkeypatch
):
    repo, state, _ = setup

    enable_persistence(monkeypatch)

    monkeypatch.setattr(
        jobs, "Thread", ImmediateThread
    )

    monkeypatch.setattr(
        service,
        "generate_reply",
        lambda *args, **kwargs: {
            "answer": "추가 근거가 필요합니다.",
            "evidenceIds": [],
            "model": service.MODEL,
        },
    )

    prefix = f"/api/games/{state.session_id}/detective"

    with owned_client(repo, state.session_id) as client:
        response = client.post(
            prefix + "/jobs",
            json={"question": "현재 증거를 분석해 줘."},
        )

        assert response.status_code == 202

        result = client.get(prefix + "/conversation")

        assert result.status_code == 200
        assert result.json()["job"]["status"] == "succeeded"

    reopened = SQLiteCase001Repository(repo._path)

    with owned_client(reopened, state.session_id) as client:
        result = client.get(prefix + "/conversation")

        assert result.status_code == 200

        turns = result.json()["turns"]

        assert len(turns) == 1
        assert turns[0]["answer"] == "추가 근거가 필요합니다."
        assert result.json()["job"] is None


def test_job_revision_change_before_commit(
    setup, monkeypatch
):
    repo, state, storage = setup

    monkeypatch.setattr(
        jobs, "Thread", ImmediateThread
    )

    updated = state.model_copy(update={
        "revision": state.revision + 1
    })

    def generate(*args, **kwargs):
        repo.commit_state(
            expected_state=state,
            updated_state=updated,
        )

        return {
            "answer": "STALE_ANSWER_SENTINEL",
            "evidenceIds": [],
            "model": service.MODEL,
        }

    monkeypatch.setattr(
        service, "generate_reply", generate
    )

    store = jobs.DetectiveJobStore(
        storage=storage
    )

    start(
        store,
        state,
        storage,
        "이전 상태를 분석해 줘.",
    )

    snapshot = storage.load(updated)

    assert snapshot.turns == []
    assert snapshot.memory.questions == []

    result = read(store, updated, storage)

    assert result["job"]["status"] == "failed"
    assert "STALE_ANSWER_SENTINEL" not in str(result)
