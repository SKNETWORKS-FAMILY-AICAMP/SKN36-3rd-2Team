"""Transactional persistence for player-scoped detective memory."""

from dataclasses import asdict, dataclass
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from crimescene.chat.detective_memory import InvestigationMemory
from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)


MAX_PAYLOAD_BYTES = 262144


class PersistenceConflict(ValueError):
    """Game state or stored memory changed concurrently."""


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )


Question = Annotated[
    str, Field(min_length=1, max_length=300)
]


class StoredHypothesis(StrictModel):
    id: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=120)
    status: Literal["unverified"]


class StoredMemory(StrictModel):
    questions: list[Question] = Field(max_length=12)
    hypotheses: list[StoredHypothesis] = Field(max_length=8)
    next_id: int = Field(ge=1)


class StoredTurn(StrictModel):
    question: Question
    answer: str = Field(min_length=1, max_length=16000)
    evidenceIds: list[str] = Field(max_length=30)
    model: str = Field(min_length=1, max_length=128)


class StoredPayload(StrictModel):
    memory: StoredMemory
    turns: list[StoredTurn] = Field(max_length=12)


@dataclass
class Snapshot:
    token: str | None
    memory: InvestigationMemory
    turns: list[dict]


def encode_snapshot(memory, turns) -> str:
    payload = StoredPayload.model_validate({
        "memory": asdict(memory),
        "turns": turns,
    })

    ids = [item.id for item in payload.memory.hypotheses]

    if (
        len(ids) != len(set(ids))
        or any(i >= payload.memory.next_id for i in ids)
    ):
        raise ValueError("Invalid hypothesis sequence")

    raw = payload.model_dump_json()

    if len(raw.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        raise ValueError("Memory payload too large")

    return raw


def decode_snapshot(raw: str, token: str) -> Snapshot:
    if len(raw.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        raise ValueError("Memory payload too large")

    payload = StoredPayload.model_validate_json(raw)

    memory = InvestigationMemory(
        **payload.memory.model_dump()
    )

    turns = [
        item.model_dump()
        for item in payload.turns
    ]

    # Reuse validation for hypothesis ID integrity.
    encode_snapshot(memory, turns)

    return Snapshot(token, memory, turns)


class SQLiteDetectiveMemory:
    def __init__(self, connect):
        self._connect = connect

        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS detective_memory_snapshots (
                    session_id TEXT PRIMARY KEY,
                    chapter TEXT NOT NULL,
                    content_version TEXT NOT NULL,
                    protected INTEGER NOT NULL
                        CHECK (protected IN (0, 1)),
                    version_token TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    FOREIGN KEY (session_id)
                        REFERENCES game_states(session_id)
                        ON DELETE CASCADE
                )
            """)

    @staticmethod
    def scopes(state):
        protected = any(
            eid in {"E26", "E30"}
            and item.stage in {"found", "resolved"}
            for eid, item in state.evidence.items()
        )

        return (
            (state.current_chapter, protected),
            (state.content_version, protected),
        )

    @staticmethod
    def _validate_state(db, state):
        if not isinstance(state, GameState):
            raise TypeError("Expected GameState")

        if state.phase != GamePhase.INVESTIGATION:
            raise PersistenceConflict(
                "Investigation unavailable"
            )

        row = db.execute(
            """
            SELECT revision, state_json
            FROM game_states
            WHERE session_id = ?
            """,
            (state.session_id,),
        ).fetchone()

        if (
            row is None
            or row["revision"] != state.revision
            or GameState.model_validate_json(
                row["state_json"]
            ) != state
        ):
            raise PersistenceConflict(
                "Game state changed"
            )

    @staticmethod
    def _read_row(db, session_id):
        return db.execute(
            """
            SELECT chapter, content_version, protected,
                   version_token, payload_json
            FROM detective_memory_snapshots
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()

    def _write(self, db, state, memory, turns):
        raw = encode_snapshot(memory, turns)

        scope, memory_scope = self.scopes(state)
        token = uuid4().hex

        db.execute(
            """
            INSERT INTO detective_memory_snapshots (
                session_id,
                chapter,
                content_version,
                protected,
                version_token,
                payload_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id)
            DO UPDATE SET
                chapter = excluded.chapter,
                content_version = excluded.content_version,
                protected = excluded.protected,
                version_token = excluded.version_token,
                payload_json = excluded.payload_json
            """,
            (
                state.session_id,
                scope[0],
                memory_scope[0],
                int(scope[1]),
                token,
                raw,
            ),
        )

        return token

    def load(self, state) -> Snapshot:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._validate_state(db, state)

            row = self._read_row(
                db, state.session_id
            )

            if row is None:
                return Snapshot(
                    None, InvestigationMemory(), []
                )

            scope, memory_scope = self.scopes(state)

            stored_scope = (
                row["chapter"],
                bool(row["protected"]),
            )

            stored_memory_scope = (
                row["content_version"],
                bool(row["protected"]),
            )

            if stored_memory_scope != memory_scope:
                # Never restore memory across a protection
                # or content-version boundary.
                memory = InvestigationMemory()
                turns = []

            else:
                snapshot = decode_snapshot(
                    row["payload_json"],
                    row["version_token"],
                )

                if stored_scope == scope:
                    return snapshot

                # Preserve player memory across chapters,
                # but reset previously displayed responses.
                memory = snapshot.memory
                turns = []

            token = self._write(
                db, state, memory, turns
            )

            return Snapshot(token, memory, turns)

    def save(
        self,
        state,
        expected_token,
        memory,
        turns,
    ) -> str:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._validate_state(db, state)

            row = self._read_row(
                db, state.session_id
            )

            current_token = (
                row["version_token"]
                if row is not None else None
            )

            if current_token != expected_token:
                raise PersistenceConflict(
                    "Memory version changed"
                )

            if row is not None:
                scope, memory_scope = self.scopes(state)

                if (
                    row["chapter"] != scope[0]
                    or row["content_version"] != memory_scope[0]
                    or bool(row["protected"]) != scope[1]
                ):
                    raise PersistenceConflict(
                        "Memory scope changed"
                    )

            return self._write(
                db, state, memory, turns
            )
