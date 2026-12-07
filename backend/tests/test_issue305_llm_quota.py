import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from crimescene.chat.llm_quota import (
    QuotaError,
    reserve_openai_call,
)


MESSAGES = [
    {"role": "system", "content": "System"},
    {"role": "user", "content": "Question"},
]


@pytest.fixture
def quota_db(tmp_path, monkeypatch):
    path = tmp_path / "quota.sqlite3"

    monkeypatch.setenv("CRIMESCENE_OPENAI_QUOTA_DB", str(path))
    monkeypatch.setenv("CRIMESCENE_OPENAI_DAILY_CALLS", "3")
    monkeypatch.setenv("CRIMESCENE_OPENAI_TOTAL_CALLS", "5")
    monkeypatch.setenv("CRIMESCENE_OPENAI_MAX_INPUT_BYTES", "1024")

    return path


def count(path):
    with sqlite3.connect(path) as conn:
        return conn.execute(
            "SELECT COALESCE(SUM(calls), 0) FROM daily_usage"
        ).fetchone()[0]


def test_daily_limit(quota_db):
    for _ in range(3):
        reserve_openai_call(MESSAGES)

    with pytest.raises(QuotaError) as caught:
        reserve_openai_call(MESSAGES)

    assert count(quota_db) == 3

    assert caught.value.code == "LOCAL_DAILY_QUOTA_EXCEEDED"


def test_total_limit(quota_db):
    reserve_openai_call(MESSAGES)

    with sqlite3.connect(quota_db) as conn:
        conn.execute(
            "INSERT INTO daily_usage VALUES (?, ?)",
            ("2000-01-01", 4),
        )

    with pytest.raises(QuotaError) as caught:
        reserve_openai_call(MESSAGES)

    assert count(quota_db) == 5

    assert caught.value.code == "LOCAL_TOTAL_QUOTA_EXCEEDED"


def test_input_limit(quota_db):
    with pytest.raises(QuotaError) as caught:
        reserve_openai_call([
            {"role": "user", "content": "a" * 2048},
        ])

    assert not quota_db.exists()

    assert caught.value.code == "INPUT_SIZE_EXCEEDED"


def test_concurrent_limit(quota_db):
    def reserve(_):
        try:
            reserve_openai_call(MESSAGES)
            return True
        except QuotaError:
            return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(reserve, range(20)))

    assert sum(results) == 3
    assert count(quota_db) == 3


def test_invalid_configuration(quota_db, monkeypatch):
    monkeypatch.setenv("CRIMESCENE_OPENAI_DAILY_CALLS", "invalid")

    with pytest.raises(QuotaError) as caught:
        reserve_openai_call(MESSAGES)

    assert caught.value.code == "LOCAL_QUOTA_UNAVAILABLE"


def test_missing_configuration(quota_db, monkeypatch):
    monkeypatch.delenv("CRIMESCENE_OPENAI_TOTAL_CALLS")

    with pytest.raises(QuotaError) as caught:
        reserve_openai_call(MESSAGES)

    assert caught.value.code == "LOCAL_QUOTA_UNAVAILABLE"


def test_unavailable_database(quota_db, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_QUOTA_DB",
        str(quota_db.parent / "missing" / "quota.sqlite3"),
    )

    with pytest.raises(QuotaError) as caught:
        reserve_openai_call(MESSAGES)

    assert caught.value.code == "LOCAL_QUOTA_UNAVAILABLE"


def test_persisted_usage(quota_db):
    reserve_openai_call(MESSAGES)
    reserve_openai_call(MESSAGES)

    assert count(quota_db) == 2


def test_unconfigured_development(monkeypatch):
    for key in (
        "CRIMESCENE_OPENAI_QUOTA_DB",
        "CRIMESCENE_OPENAI_DAILY_CALLS",
        "CRIMESCENE_OPENAI_TOTAL_CALLS",
        "CRIMESCENE_OPENAI_MAX_INPUT_BYTES",
    ):
        monkeypatch.delenv(key, raising=False)

    reserve_openai_call(MESSAGES)


from crimescene.chat.llm_quota import bind_quota_session


def test_session_quota_isolation(quota_db, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION", "2"
    )

    with bind_quota_session("session-a"):
        reserve_openai_call(MESSAGES)
        reserve_openai_call(MESSAGES)

        with pytest.raises(QuotaError) as caught:
            reserve_openai_call(MESSAGES)

        assert caught.value.code == "LOCAL_SESSION_QUOTA_EXCEEDED"

    assert count(quota_db) == 2

    with bind_quota_session("session-b"):
        reserve_openai_call(MESSAGES)

    assert count(quota_db) == 3

    with sqlite3.connect(quota_db) as conn:
        rows = conn.execute(
            "SELECT session_key, calls FROM session_usage"
        ).fetchall()

    assert sorted(calls for _, calls in rows) == [1, 2]
    assert all(len(key) == 64 for key, _ in rows)
    assert all(key not in {"session-a", "session-b"} for key, _ in rows)


def test_session_quota_concurrent(quota_db, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION", "2"
    )

    def reserve(_):
        with bind_quota_session("same-session"):
            try:
                reserve_openai_call(MESSAGES)
                return True
            except QuotaError as exc:
                assert exc.code == "LOCAL_SESSION_QUOTA_EXCEEDED"
                return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(reserve, range(20)))

    assert sum(results) == 2
    assert count(quota_db) == 2


@pytest.mark.parametrize("value", ["invalid", "0", "6"])
def test_invalid_session_quota(quota_db, monkeypatch, value):
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION", value
    )

    with bind_quota_session("session-a"):
        with pytest.raises(QuotaError) as caught:
            reserve_openai_call(MESSAGES)

    assert caught.value.code == "LOCAL_QUOTA_UNAVAILABLE"
    assert not quota_db.exists()


def test_missing_scoped_session_rejected(quota_db, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION", "2"
    )

    with bind_quota_session(None):
        with pytest.raises(QuotaError) as caught:
            reserve_openai_call(MESSAGES)

    assert caught.value.code == "LOCAL_SESSION_QUOTA_UNAVAILABLE"
    assert not quota_db.exists()


def test_session_quota_persists(quota_db, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION", "1"
    )

    with bind_quota_session("session-a"):
        reserve_openai_call(MESSAGES)

    with bind_quota_session("session-a"):
        with pytest.raises(QuotaError) as caught:
            reserve_openai_call(MESSAGES)

    assert caught.value.code == "LOCAL_SESSION_QUOTA_EXCEEDED"
    assert count(quota_db) == 1


def test_session_quota_disabled(quota_db, monkeypatch):
    monkeypatch.delenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION",
        raising=False,
    )

    with bind_quota_session("session-a"):
        reserve_openai_call(MESSAGES)

    with sqlite3.connect(quota_db) as conn:
        table = conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE name = 'session_usage'"
        ).fetchone()

    assert table is None
