"""Issue #23 - SQLite 기반 NPC 대화 기록 영구 저장소.

이 모듈은 내부 데이터 저장 계층이다.
NPC 접근 권한 및 LLM 응답 검증은 기존 서비스 계층에서 수행한다.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from crimescene.chat.npc_persona import EXPECTED_CHARACTER_IDS
from crimescene.chat.npc_session import (
    MAX_MESSAGE_LENGTH,
    MAX_REPLY_LENGTH,
    NPCExchange,
)


class SQLiteNPCSessionRepository:
    """게임 세션과 NPC별 대화 기록을 SQLite에 저장한다."""

    def __init__(
        self,
        db_path: Path,
        *,
        max_exchanges_per_npc: int = 50,
        retain_all_exchanges: bool = False,
    ) -> None:
        if not isinstance(db_path, Path):
            raise TypeError("DB 경로는 Path 객체여야 합니다.")

        if isinstance(max_exchanges_per_npc, bool) or not isinstance(
            max_exchanges_per_npc, int
        ):
            raise TypeError("대화 기록 제한은 정수여야 합니다.")

        if max_exchanges_per_npc < 1:
            raise ValueError("대화 기록 제한은 1 이상이어야 합니다.")

        self._path = db_path
        if type(retain_all_exchanges) is not bool:
            raise TypeError("retain_all_exchanges must be bool")

        self._limit = max_exchanges_per_npc
        self._retain_all_exchanges = retain_all_exchanges

        db_path.parent.mkdir(parents=True, exist_ok=True)

        self._initialize()

    @property
    def retains_all_exchanges(self) -> bool:
        return self._retain_all_exchanges

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """연결을 생성하고 트랜잭션을 관리한다."""

        connection = sqlite3.connect(
            self._path,
            timeout=5,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")

        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        """필요한 테이블과 호환성 컬럼을 생성한다."""

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS npc_sessions (
                    session_id TEXT PRIMARY KEY,
                    active_character_id TEXT NOT NULL,
                    revision INTEGER NOT NULL CHECK (revision >= 0)
                )
                """
            )

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS npc_exchanges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    character_id TEXT NOT NULL,
                    user_message TEXT NOT NULL,
                    npc_message TEXT NOT NULL,
                    source_ids_json TEXT NOT NULL,
                    state_revision INTEGER NOT NULL,
                    display_text TEXT,
                    presented_evidence_ids_json TEXT
                        NOT NULL DEFAULT '[]',
                    FOREIGN KEY (session_id)
                        REFERENCES npc_sessions(session_id)
                        ON DELETE CASCADE
                )
                """
            )

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(npc_exchanges)"
                )
            }

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS npc_last_presentations (
                    session_id TEXT NOT NULL,
                    character_id TEXT NOT NULL,
                    evidence_ids_json TEXT NOT NULL,
                    state_revision INTEGER NOT NULL,
                    PRIMARY KEY (session_id, character_id),
                    FOREIGN KEY (session_id)
                        REFERENCES npc_sessions(session_id)
                        ON DELETE CASCADE
                )
                """
            )

            presentation_columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(npc_last_presentations)"
                )
            }

            if "evidence_names_json" not in presentation_columns:
                connection.execute(
                    "ALTER TABLE npc_last_presentations "
                    "ADD COLUMN evidence_names_json TEXT "
                    "NOT NULL DEFAULT '[]'"
                )

            # Preserve existing rows and support repeated initialization.
            if "presented_evidence_ids_json" not in columns:
                connection.execute(
                    "ALTER TABLE npc_exchanges "
                    "ADD COLUMN presented_evidence_ids_json TEXT "
                    "NOT NULL DEFAULT '[]'"
                )

            if "display_text" not in columns:
                connection.execute(
                    "ALTER TABLE npc_exchanges "
                    "ADD COLUMN display_text TEXT"
                )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_npc_exchanges_history
                ON npc_exchanges(session_id, character_id, id)
                """
            )

    @staticmethod
    def _validate_session_id(session_id: str) -> None:
        if not isinstance(session_id, str):
            raise TypeError("세션 ID는 문자열이어야 합니다.")

        if not session_id.strip() or len(session_id) > 128:
            raise ValueError("유효하지 않은 세션 ID입니다.")

    @staticmethod
    def _validate_character(character_id: str) -> None:
        if not isinstance(character_id, str):
            raise TypeError("NPC ID는 문자열이어야 합니다.")

        if character_id not in EXPECTED_CHARACTER_IDS:
            raise ValueError("유효하지 않은 NPC ID입니다.")

    @staticmethod
    def _validate_revision(revision: int) -> None:
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise TypeError("revision은 정수여야 합니다.")

        if revision < 0:
            raise ValueError("revision은 0 이상이어야 합니다.")

    def save_selection(
        self,
        session_id: str,
        character_id: str,
        revision: int,
    ) -> None:
        """현재 NPC 선택 상태를 영구 저장한다."""

        self._validate_session_id(session_id)
        self._validate_character(character_id)
        self._validate_revision(revision)

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            current = connection.execute(
                """
                SELECT revision
                FROM npc_sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

            if current is not None and revision < current["revision"]:
                raise ValueError("오래된 GameState revision입니다.")

            connection.execute(
                """
                INSERT INTO npc_sessions (
                    session_id,
                    active_character_id,
                    revision
                )
                VALUES (?, ?, ?)
                ON CONFLICT(session_id)
                DO UPDATE SET
                    active_character_id = excluded.active_character_id,
                    revision = excluded.revision
                """,
                (session_id, character_id, revision),
            )

    def load_selection(
        self,
        session_id: str,
    ) -> tuple[str, int] | None:
        """저장된 NPC 선택 상태와 revision을 조회한다."""

        self._validate_session_id(session_id)

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT active_character_id, revision
                FROM npc_sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

        if row is None:
            return None

        character_id = row["active_character_id"]
        revision = row["revision"]

        self._validate_character(character_id)
        self._validate_revision(revision)

        return character_id, revision

    def append_exchange(
        self,
        session_id: str,
        character_id: str,
        exchange: NPCExchange,
    ) -> None:
        """기존 서비스에서 검증한 대화 기록을 추가한다."""

        self._validate_session_id(session_id)
        self._validate_character(character_id)

        if not isinstance(exchange, NPCExchange):
            raise TypeError("NPCExchange 객체가 필요합니다.")

        self._validate_revision(exchange.state_revision)

        if exchange.display_text is not None:
            from crimescene.chat.npc_history_display import (
                is_valid_stored_display,
            )

            if (
                not isinstance(exchange.display_text, str)
                or len(exchange.display_text) > MAX_REPLY_LENGTH
                or not is_valid_stored_display(
                    exchange.npc_message,
                    exchange.source_ids,
                    character_id,
                    exchange.display_text,
                    binding=(
                        session_id,
                        exchange.state_revision,
                        exchange.user_message,
                    ),
                )
            ):
                raise ValueError("검증되지 않은 화면 응답입니다.")

        if (
            not exchange.user_message.strip()
            or len(exchange.user_message) > MAX_MESSAGE_LENGTH
        ):
            raise ValueError("플레이어 메시지가 올바르지 않습니다.")

        if (
            not exchange.npc_message.strip()
            or len(exchange.npc_message) > MAX_REPLY_LENGTH
        ):
            raise ValueError("NPC 메시지가 올바르지 않습니다.")

        if not isinstance(exchange.source_ids, tuple):
            raise TypeError("출처 목록은 튜플이어야 합니다.")

        if any(
            not isinstance(source_id, str) or not source_id.strip()
            for source_id in exchange.source_ids
        ):
            raise ValueError("출처 ID가 올바르지 않습니다.")

        if len(exchange.source_ids) != len(set(exchange.source_ids)):
            raise ValueError("중복된 출처 ID입니다.")

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            current = connection.execute(
                """
                SELECT active_character_id, revision
                FROM npc_sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

            if current is None:
                raise ValueError("등록되지 않은 게임 세션입니다.")

            if current["active_character_id"] != character_id:
                raise PermissionError("현재 선택된 NPC가 아닙니다.")

            if exchange.state_revision < current["revision"]:
                raise ValueError("오래된 GameState revision입니다.")

            connection.execute(
                """
                INSERT INTO npc_exchanges (
                    session_id,
                    character_id,
                    user_message,
                    npc_message,
                    source_ids_json,
                    state_revision,
                    display_text,
                    presented_evidence_ids_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    character_id,
                    exchange.user_message,
                    exchange.npc_message,
                    json.dumps(
                        exchange.source_ids,
                        ensure_ascii=False,
                    ),
                    exchange.state_revision,
                    exchange.display_text,
                    json.dumps(
                        exchange.presented_evidence_ids,
                    ),
                ),
            )

            # NPC별 최신 N개 기록만 유지한다.
            if not self._retain_all_exchanges:
                connection.execute(
                    """
                    DELETE FROM npc_exchanges
                    WHERE session_id = ?
                      AND character_id = ?
                      AND id NOT IN (
                          SELECT id
                          FROM npc_exchanges
                          WHERE session_id = ?
                            AND character_id = ?
                          ORDER BY id DESC
                          LIMIT ?
                      )
                    """,
                    (
                        session_id,
                        character_id,
                        session_id,
                        character_id,
                        self._limit,
                    ),
                )

            connection.execute(
                """
                UPDATE npc_sessions
                SET revision = ?
                WHERE session_id = ?
                """,
                (exchange.state_revision, session_id),
            )

    def load_history(
        self,
        session_id: str,
        character_id: str,
    ) -> tuple[NPCExchange, ...]:
        """해당 게임 세션과 NPC의 기록만 조회한다."""

        self._validate_session_id(session_id)
        self._validate_character(character_id)

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    user_message,
                    npc_message,
                    source_ids_json,
                    state_revision,
                    display_text,
                    presented_evidence_ids_json
                FROM npc_exchanges
                WHERE session_id = ?
                  AND character_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, character_id, self._limit),
            ).fetchall()

        return self._decode_history(reversed(rows))

    def load_memory_history(
        self,
        session_id: str,
        character_id: str,
        *,
        question: str,
        current_revision: int,
    ) -> tuple[NPCExchange, ...]:
        """Retrieve bounded context from the full conversation archive."""

        import heapq

        from crimescene.chat.npc_long_term_memory import (
            memory_terms,
            exchange_memory_relevance,
        )

        self._validate_session_id(session_id)
        self._validate_character(character_id)
        self._validate_revision(current_revision)

        if not isinstance(question, str):
            raise TypeError("Question must be a string")

        query_terms = memory_terms(question)

        columns = (
            "id, user_message, npc_message, source_ids_json, "
            "state_revision, display_text, "
            "presented_evidence_ids_json"
        )

        with self._connect() as connection:
            # All reads use the same SQLite snapshot.
            connection.execute("BEGIN")

            recent = connection.execute(
                f"""
                SELECT {columns}
                FROM npc_exchanges
                WHERE session_id = ?
                  AND character_id = ?
                  AND state_revision <= ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (
                    session_id,
                    character_id,
                    current_revision,
                    self._limit,
                ),
            ).fetchall()

            if not recent:
                return ()

            selected = {row["id"]: row for row in recent}

            if not query_terms:
                oldest = connection.execute(
                    f"""
                    SELECT {columns}
                    FROM npc_exchanges
                    WHERE session_id = ?
                      AND character_id = ?
                      AND state_revision <= ?
                    ORDER BY id ASC
                    LIMIT 1
                    """,
                    (
                        session_id,
                        character_id,
                        current_revision,
                    ),
                ).fetchone()

                if oldest is not None:
                    selected[oldest["id"]] = oldest

                return self._decode_history(
                    selected[row_id]
                    for row_id in sorted(selected)
                )

            candidates = []
            oldest_id = None

            # Scan only historical questions for the same NPC/session.
            cursor = connection.execute(
                f"""
                SELECT {columns}
                FROM npc_exchanges
                WHERE session_id = ?
                  AND character_id = ?
                  AND state_revision <= ?
                  AND id < ?
                ORDER BY id ASC
                """,
                (
                    session_id,
                    character_id,
                    current_revision,
                    recent[-1]["id"],
                ),
            )

            for row in cursor:
                if oldest_id is None:
                    oldest_id = row["id"]

                exchange = self._decode_history((row,))[0]

                score = exchange_memory_relevance(
                    query_terms,
                    exchange,
                    history_binding=(session_id, character_id),
                )

                if score < 2:
                    continue

                candidate = (score, row["id"])

                if len(candidates) < 8:
                    heapq.heappush(candidates, candidate)
                elif candidate > candidates[0]:
                    heapq.heapreplace(candidates, candidate)

            extra_ids = {
                row_id for _, row_id in candidates
            }

            if oldest_id is not None:
                extra_ids.add(oldest_id)

            if extra_ids:
                placeholders = ",".join("?" for _ in extra_ids)

                rows = connection.execute(
                    f"""
                    SELECT {columns}
                    FROM npc_exchanges
                    WHERE session_id = ?
                      AND character_id = ?
                      AND state_revision <= ?
                      AND id IN ({placeholders})
                    """,
                    (
                        session_id,
                        character_id,
                        current_revision,
                        *sorted(extra_ids),
                    ),
                ).fetchall()

                selected.update(
                    (row["id"], row) for row in rows
                )

            return self._decode_history(
                selected[row_id]
                for row_id in sorted(selected)
            )

    @staticmethod
    def _read_last_presentation_record(
        connection,
        session_id: str,
        character_id: str,
        current_revision: int,
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        row = connection.execute(
            """
            SELECT evidence_ids_json, evidence_names_json
            FROM npc_last_presentations
            WHERE session_id = ?
              AND character_id = ?
              AND state_revision <= ?
            """,
            (session_id, character_id, current_revision),
        ).fetchone()

        if row is None:
            return (), ()

        values = json.loads(row["evidence_ids_json"])

        if (
            not isinstance(values, list)
            or not 1 <= len(values) <= 2
            or any(
                not isinstance(value, str)
                or not value.strip()
                for value in values
            )
            or len(values) != len(set(values))
        ):
            raise ValueError("Invalid evidence presentation memory")

        names = json.loads(row["evidence_names_json"])

        if (
            not isinstance(names, list)
            or len(names) != len(values)
            or any(
                not isinstance(name, str)
                or not 1 <= len(name) <= 120
                or not name.isprintable()
                for name in names
            )
        ):
            names = []

        return tuple(values), tuple(names)

    def load_presentation_anchor(self, session_id, character_id, *, current_revision):
        """Read explicit presentation provenance without changing game state."""
        from crimescene.chat.npc_evidence_memory import PresentationAnchor

        self._validate_revision(current_revision)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT evidence_ids_json, state_revision FROM npc_last_presentations "
                "WHERE session_id = ? AND character_id = ? AND state_revision <= ?",
                (session_id, character_id, current_revision),
            ).fetchone()
        if row is None:
            return None
        try:
            ids = json.loads(row["evidence_ids_json"])
        except (TypeError, ValueError):
            return None
        if not isinstance(ids, list):
            return None
        return PresentationAnchor(session_id, character_id, tuple(ids), row["state_revision"])

    def load_last_presentation_record(
        self,
        session_id: str,
        character_id: str,
        *,
        current_revision: int,
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        self._validate_revision(current_revision)

        with self._connect() as connection:
            return self._read_last_presentation_record(
                connection,
                session_id,
                character_id,
                current_revision,
            )

    def load_last_presentation(
        self,
        session_id: str,
        character_id: str,
        *,
        current_revision: int,
    ) -> tuple[str, ...]:
        self._validate_revision(current_revision)

        with self._connect() as connection:
            return self._read_last_presentation_record(
                connection,
                session_id,
                character_id,
                current_revision,
            )[0]

    def _decode_history(self, rows) -> tuple[NPCExchange, ...]:
        history = []

        for row in rows:
            source_ids = json.loads(row["source_ids_json"])

            presented_ids = json.loads(
                row["presented_evidence_ids_json"]
            )

            if (
                not isinstance(presented_ids, list)
                or len(presented_ids) > 2
                or any(
                    not isinstance(eid, str)
                    or eid not in {
                        f"E{i:02d}" for i in range(1, 31)
                    }
                    for eid in presented_ids
                )
                or len(presented_ids) != len(set(presented_ids))
            ):
                raise ValueError(
                    "Invalid stored presentation metadata"
                )

            if (
                not isinstance(source_ids, list)
                or any(
                    not isinstance(source_id, str) or not source_id.strip()
                    for source_id in source_ids
                )
                or len(source_ids) != len(set(source_ids))
            ):
                raise ValueError("저장된 출처 데이터가 올바르지 않습니다.")

            if not isinstance(row["user_message"], str):
                raise TypeError("저장된 플레이어 메시지가 올바르지 않습니다.")

            if not isinstance(row["npc_message"], str):
                raise TypeError("저장된 NPC 메시지가 올바르지 않습니다.")

            self._validate_revision(row["state_revision"])

            history.append(
                NPCExchange(
                    user_message=row["user_message"],
                    npc_message=row["npc_message"],
                    source_ids=tuple(source_ids),
                    state_revision=row["state_revision"],
                    display_text=row["display_text"],
                    presented_evidence_ids=tuple(presented_ids),
                )
            )

        return tuple(history)

    def delete_session(self, session_id: str) -> None:
        """게임 세션과 해당 세션의 모든 대화 기록을 삭제한다."""

        self._validate_session_id(session_id)

        with self._connect() as connection:
            connection.execute(
                """
                DELETE FROM npc_sessions
                WHERE session_id = ?
                """,
                (session_id,),
            )
