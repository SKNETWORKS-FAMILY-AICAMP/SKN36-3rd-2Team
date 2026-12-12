"""CASE-001: NPC 대화와 GameState를 하나의 SQLite 트랜잭션으로 저장한다."""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path

from crimescene.chat.npc_chat_runtime import NPCChatTurn
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.chat.npc_session import (
    MAX_MESSAGE_LENGTH,
    MAX_REPLY_LENGTH,
    NPCExchange,
    NPCSessionStore,
)
from crimescene.chat.npc_session_repository import SQLiteNPCSessionRepository
from crimescene.chat.npc_evidence_memory import (
    build_last_evidence_reply,
    is_last_evidence_question,
)
from crimescene.chat.npc_memory_recall import (
    build_memory_recall_reply,
    is_first_memory_recall_question,
    is_memory_recall_question,
)
from crimescene.chat.npc_pressure_dialogue import (
    is_approved_pressure_reply,
)
from crimescene.chat.npc_social_dialogue import is_approved_social_reply
from crimescene.chat.npc_semantic_router import (
    is_approved_semantic_social_reply,
    semantic_state_allowed,
)
from crimescene.chat.npc_semantic_memory import (
    semantic_memory_kind,
    build_semantic_memory_reply,
)
from crimescene.retriever.npc_output_guard import NPCGroundedReply
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
from crimescene.scenario.acquisition_policy import AcquisitionPolicy
from crimescene.scenario.loaders.unlock_graph_loader import Case001UnlockRules
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.game_state import GamePhase, GameState
from crimescene.trigger.case001_dialogue import (
    Case001DialogueResult,
    run_case001_npc_dialogue,
)
from crimescene.trigger.dialogue_lock import exclusive_per_session
from crimescene.trigger.expanded_dialogue import (
    ReviewedDialogueBinding,
    apply_reviewed_dialogue,
)
from crimescene.trigger.npc_stage_rules import PresentationStageRule
from crimescene.trigger.npc_trigger import NPCTriggerRule


class SQLiteCase001Repository(SQLiteNPCSessionRepository):
    """NPC 대화와 게임 진행 상태를 같은 SQLite 파일에서 관리한다."""

    def select_character_atomic(
        self,
        *,
        expected_state: GameState,
        character_id: str,
    ) -> GameState:
        """게임 상태와 현재 NPC 선택을 한 SQLite 트랜잭션으로 갱신합니다."""

        if not isinstance(expected_state, GameState):
            raise TypeError("GameState가 필요합니다.")
        if expected_state.case_id != "CASE-001":
            raise ValueError("지원하지 않는 사건입니다.")
        if not isinstance(character_id, str):
            raise TypeError("NPC ID는 문자열이어야 합니다.")
        self._validate_character(character_id)
        if expected_state.phase != GamePhase.INVESTIGATION:
            raise PermissionError("조사 단계에서만 NPC를 선택할 수 있습니다.")
        if expected_state.outcome not in (None, "ONGOING"):
            raise PermissionError("종료된 게임입니다.")
        if character_id not in expected_state.unlocked_characters:
            raise PermissionError("해금되지 않은 NPC입니다.")

        self._validate_session_id(expected_state.session_id)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            stored = db.execute(
                """
                SELECT revision, state_json
                FROM game_states
                WHERE session_id = ?
                """,
                (expected_state.session_id,),
            ).fetchone()
            selection = db.execute(
                """
                SELECT active_character_id, revision
                FROM npc_sessions
                WHERE session_id = ?
                """,
                (expected_state.session_id,),
            ).fetchone()

            if (
                stored is None
                or stored["revision"] != expected_state.revision
                or GameState.model_validate_json(stored["state_json"]) != expected_state
            ):
                raise ValueError("오래되었거나 변경된 GameState입니다.")

            if (
                selection is None
                or selection["revision"] != expected_state.revision
                or selection["active_character_id"]
                not in expected_state.unlocked_characters
            ):
                raise ValueError("NPC 선택 상태가 일치하지 않습니다.")

            # 중복 선택은 게임 상태나 revision을 바꾸지 않습니다.
            if selection["active_character_id"] == character_id:
                return expected_state

            updated = GameState.model_validate(
                {
                    **expected_state.model_dump(mode="python"),
                    "revision": expected_state.revision + 1,
                }
            )

            db.execute(
                """
                UPDATE game_states
                SET revision = ?, state_json = ?
                WHERE session_id = ?
                """,
                (updated.revision, updated.model_dump_json(), updated.session_id),
            )
            db.execute(
                """
                UPDATE npc_sessions
                SET active_character_id = ?, revision = ?
                WHERE session_id = ?
                """,
                (character_id, updated.revision, updated.session_id),
            )

        return updated

    def commit_state(
        self,
        *,
        expected_state: GameState,
        updated_state: GameState,
        expected_active_character_id: str | None = None,
    ) -> GameState:
        """일반 게임 상태 변경을 revision 검사 후 원자적으로 저장합니다."""

        if not isinstance(expected_state, GameState):
            raise TypeError("expected_state는 GameState여야 합니다.")

        if not isinstance(updated_state, GameState):
            raise TypeError("updated_state는 GameState여야 합니다.")

        if (
            expected_state.case_id != "CASE-001"
            or updated_state.case_id != expected_state.case_id
            or updated_state.session_id != expected_state.session_id
            or updated_state.content_version != expected_state.content_version
        ):
            raise ValueError("사건 또는 세션 정보가 일치하지 않습니다.")

        if updated_state.revision != expected_state.revision + 1:
            raise ValueError("revision은 정확히 1 증가해야 합니다.")

        # model_copy(update=...)로 생성된 객체도 저장 전에 다시 검증합니다.
        updated_state = GameState.model_validate(
            updated_state.model_dump(mode="python")
        )

        self._validate_session_id(expected_state.session_id)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            row = db.execute(
                """
                SELECT revision, state_json
                FROM game_states
                WHERE session_id = ?
                """,
                (expected_state.session_id,),
            ).fetchone()

            selection = db.execute(
                """
                SELECT active_character_id, revision
                FROM npc_sessions
                WHERE session_id = ?
                """,
                (expected_state.session_id,),
            ).fetchone()

            # 저장된 상태와 요청의 기준 상태가 정확히 일치해야 합니다.
            if (
                row is None
                or row["revision"] != expected_state.revision
                or GameState.model_validate_json(row["state_json"]) != expected_state
            ):
                raise ValueError("오래되었거나 변경된 GameState입니다.")

            if (
                selection is None
                or selection["revision"] != expected_state.revision
                or selection["active_character_id"]
                not in updated_state.unlocked_characters
            ):
                raise ValueError("NPC 세션 상태가 일치하지 않습니다.")

            # GameState와 NPC 세션 revision을 하나의 트랜잭션으로 갱신합니다.
            if (
                expected_active_character_id is not None
                and selection["active_character_id"]
                != expected_active_character_id
            ):
                raise ValueError("Active NPC changed")

            db.execute(
                """
                UPDATE game_states
                SET revision = ?, state_json = ?
                WHERE session_id = ?
                """,
                (
                    updated_state.revision,
                    updated_state.model_dump_json(),
                    updated_state.session_id,
                ),
            )

            db.execute(
                """
                UPDATE npc_sessions
                SET revision = ?
                WHERE session_id = ?
                """,
                (
                    updated_state.revision,
                    updated_state.session_id,
                ),
            )

            self._record_timeline_discoveries(
                db, expected_state, updated_state
            )

        return updated_state

    def __init__(
        self,
        db_path: Path,
        *,
        max_exchanges_per_npc: int = 50,
        retain_all_exchanges: bool = False,
    ) -> None:
        super().__init__(
            db_path,
            max_exchanges_per_npc=max_exchanges_per_npc,
            retain_all_exchanges=retain_all_exchanges,
        )

        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS game_states (
                    session_id TEXT PRIMARY KEY,
                    revision INTEGER NOT NULL CHECK (revision >= 0),
                    state_json TEXT NOT NULL,
                    FOREIGN KEY (session_id)
                        REFERENCES npc_sessions(session_id)
                        ON DELETE CASCADE
                )
                """
            )

        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS timeline_discoveries (
                    session_id TEXT NOT NULL,
                    evidence_id TEXT NOT NULL,
                    chapter TEXT NOT NULL,
                    discovered_revision INTEGER NOT NULL,
                    discovery_order INTEGER NOT NULL,
                    PRIMARY KEY (session_id, evidence_id),
                    UNIQUE (session_id, discovery_order),
                    FOREIGN KEY (session_id)
                        REFERENCES game_states(session_id)
                        ON DELETE CASCADE
                )
            """)

    def detective_memory_storage(self):
        from crimescene.chat.detective_persistence import (
            SQLiteDetectiveMemory,
        )

        return SQLiteDetectiveMemory(self._connect)

    def _record_timeline_discoveries(self, db, before, after):
        if after.content_version != "case001_1120":
            return

        acquired = sorted(
            eid for eid, item in after.evidence.items()
            if item.stage in {"found", "resolved"}
            and eid not in before.evidence
            and eid not in {"E07", "E26", "E27", "E29", "E30"}
        )

        if not acquired:
            return

        order = db.execute(
            """SELECT COALESCE(MAX(discovery_order), 0)
               FROM timeline_discoveries
               WHERE session_id = ?""",
            (after.session_id,),
        ).fetchone()[0]

        for eid in acquired:
            # Preserve the first discovery even after evidence reacquisition.
            existing = db.execute(
                '''SELECT 1
                   FROM timeline_discoveries
                   WHERE session_id = ? AND evidence_id = ?''',
                (after.session_id, eid),
            ).fetchone()

            if existing is not None:
                continue

            order += 1

            db.execute(
                """INSERT INTO timeline_discoveries (
                       session_id, evidence_id, chapter,
                       discovered_revision, discovery_order
                   ) VALUES (?, ?, ?, ?, ?)""",
                (
                    after.session_id,
                    eid,
                    after.current_chapter,
                    after.revision,
                    order,
                ),
            )

    def load_timeline_discoveries(self, session_id):
        self._validate_session_id(session_id)

        with self._connect() as db:
            rows = db.execute(
                """SELECT evidence_id, chapter,
                          discovered_revision, discovery_order
                   FROM timeline_discoveries
                   WHERE session_id = ?
                   ORDER BY discovery_order""",
                (session_id,),
            ).fetchall()

        return tuple(dict(row) for row in rows)

    def register_state(self, state: GameState) -> None:
        """NPC 선택 완료 후 초기 GameState를 등록한다. 재등록은 멱등 처리한다."""

        if not isinstance(state, GameState):
            raise TypeError("GameState가 필요합니다.")

        self._validate_session_id(state.session_id)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            selection = db.execute(
                """
                SELECT revision
                FROM npc_sessions
                WHERE session_id = ?
                """,
                (state.session_id,),
            ).fetchone()

            if selection is None or selection["revision"] != state.revision:
                raise ValueError("NPC 세션과 GameState revision이 일치하지 않습니다.")

            row = db.execute(
                """
                SELECT state_json
                FROM game_states
                WHERE session_id = ?
                """,
                (state.session_id,),
            ).fetchone()

            if row is not None:
                if GameState.model_validate_json(row["state_json"]) != state:
                    raise ValueError("이미 다른 GameState가 등록됐습니다.")
                return

            db.execute(
                """
                INSERT INTO game_states (
                    session_id,
                    revision,
                    state_json
                )
                VALUES (?, ?, ?)
                """,
                (
                    state.session_id,
                    state.revision,
                    state.model_dump_json(),
                ),
            )

    def load_state(self, session_id: str) -> GameState:
        """DB의 서버 관리 GameState를 읽는다."""

        self._validate_session_id(session_id)

        with self._connect() as db:
            row = db.execute(
                """
                SELECT revision, state_json
                FROM game_states
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

        if row is None:
            raise ValueError("등록되지 않은 게임 상태입니다.")

        state = GameState.model_validate_json(row["state_json"])

        if state.session_id != session_id or state.revision != row["revision"]:
            raise ValueError("게임 상태 저장 데이터가 손상됐습니다.")

        return state

    def commit_turn(
        self,
        *,
        expected_state: GameState,
        updated_state: GameState,
        turn: NPCChatTurn,
        explicit_evidence_ids: tuple[str, ...] = (),
        evidence_rules=None,
        comparison_history_ids: tuple[str, ...] = (),
    ) -> GameState:
        """낙관적 버전 검사 후 GameState와 검증된 대화를 함께 커밋한다."""

        if not isinstance(expected_state, GameState):
            raise TypeError("expected_state는 GameState여야 합니다.")

        if not isinstance(updated_state, GameState):
            raise TypeError("updated_state는 GameState여야 합니다.")

        if not isinstance(turn, NPCChatTurn):
            raise TypeError("NPCChatTurn이 필요합니다.")

        if (
            expected_state.case_id != "CASE-001"
            or updated_state.case_id != expected_state.case_id
            or updated_state.session_id != expected_state.session_id
            or updated_state.content_version != expected_state.content_version
            or updated_state.revision < expected_state.revision
        ):
            raise ValueError("게임 상태의 사건·세션·revision이 잘못됐습니다.")

        self._validate_session_id(expected_state.session_id)
        self._validate_character(turn.character_id)

        reply = turn.reply
        exchange = turn.exchange

        if explicit_evidence_ids and comparison_history_ids:
            raise ValueError("Ambiguous presentation metadata")

        submitted_ids = (
            explicit_evidence_ids or comparison_history_ids
        )

        if (
            not isinstance(submitted_ids, tuple)
            or len(submitted_ids) > 2
            or any(
                not isinstance(eid, str)
                or eid not in expected_state.evidence
                or expected_state.evidence[eid].stage
                    not in {"found", "resolved"}
                for eid in submitted_ids
            )
            or len(submitted_ids) != len(set(submitted_ids))
        ):
            raise ValueError("Invalid presentation metadata")

        if not isinstance(reply, NPCGroundedReply):
            raise TypeError("NPCGroundedReply가 필요합니다.")

        if not isinstance(exchange, NPCExchange):
            raise TypeError("NPCExchange가 필요합니다.")

        if (
            exchange.npc_message != reply.text.strip()
            or exchange.source_ids != reply.source_ids
            or not (
                expected_state.revision
                <= exchange.state_revision
                <= updated_state.revision
            )
        ):
            raise ValueError("NPC 응답과 대화 기록이 일치하지 않습니다.")

        if (
            not isinstance(exchange.user_message, str)
            or not 1 <= len(exchange.user_message.strip()) <= MAX_MESSAGE_LENGTH
            or not 1 <= len(exchange.npc_message) <= MAX_REPLY_LENGTH
        ):
            raise ValueError("대화 길이가 올바르지 않습니다.")

        if not isinstance(exchange.source_ids, tuple):
            raise TypeError("대화 출처 형식이 올바르지 않습니다.")

        if any(
            not isinstance(source_id, str) or not source_id.strip()
            for source_id in exchange.source_ids
        ):
            raise TypeError("대화 출처 형식이 올바르지 않습니다.")

        if len(set(exchange.source_ids)) != len(exchange.source_ids):
            raise ValueError("중복된 출처 ID입니다.")

        if reply.grounded and not reply.source_ids:
            raise ValueError("검증된 응답에는 출처가 필요합니다.")

        if exchange.display_text is not None:
            from crimescene.chat.npc_history_display import (
                is_valid_stored_display,
                render_stored_npc_message,
            )

            display_binding = (
                expected_state.session_id,
                exchange.state_revision,
                exchange.user_message,
            )

            if (
                expected_state.content_version != "case001_1120"
                or not isinstance(exchange.display_text, str)
                or len(exchange.display_text) > MAX_REPLY_LENGTH
                or render_stored_npc_message(
                    exchange.npc_message,
                    exchange.source_ids,
                    character_id=turn.character_id,
                    stored_display=exchange.display_text,
                    binding=display_binding,
                ) != turn.display_text
                or not is_valid_stored_display(
                    exchange.npc_message,
                    exchange.source_ids,
                    turn.character_id,
                    exchange.display_text,
                    binding=display_binding,
                )
            ):
                raise ValueError("검증되지 않은 화면 응답입니다.")

        evidence_recall = False
        memory_recall = False
        memory_kind = None

        if not reply.grounded:
            is_safe_social = is_approved_social_reply(
                turn.character_id,
                exchange.user_message,
                reply.text,
            )

            evidence_recall = (
                not reply.source_ids
                and reply.text != FALLBACK_REPLY
                and is_last_evidence_question(exchange.user_message)
            )

            if evidence_recall and turn.display_text != reply.text:
                raise ValueError("Evidence memory display mismatch")

            memory_recall = (
                not reply.source_ids
                and reply.text != FALLBACK_REPLY
                and expected_state.case_id == "CASE-001"
                and expected_state.content_version == "case001_1120"
                and is_memory_recall_question(exchange.user_message)
            )

            memory_kind = (
                semantic_memory_kind(reply.text)
                if (
                    not reply.source_ids
                    and semantic_state_allowed(expected_state)
                )
                else None
            )

            if (
                memory_kind is not None
                and turn.display_text != reply.text
            ):
                raise ValueError("Memory display mismatch")

            is_safe_semantic = is_approved_semantic_social_reply(
                turn.character_id,
                reply.text,
                state=expected_state,
            )

            if (
                is_safe_semantic
                and turn.display_text != reply.text
            ):
                raise ValueError("Semantic display mismatch")

            is_safe_pressure = is_approved_pressure_reply(
                turn.character_id,
                exchange.user_message,
                reply.text,
                state=expected_state,
            )

            if is_safe_pressure:
                if turn.display_text != reply.text:
                    raise ValueError(
                        "Pressure display mismatch"
                    )

            if reply.source_ids or (
                reply.text != FALLBACK_REPLY
                and not is_safe_social
                and not is_safe_semantic
                and memory_kind is None
                and not memory_recall
                and not evidence_recall
                and not is_safe_pressure
            ):
                raise ValueError("검증되지 않은 NPC 응답은 저장할 수 없습니다.")

        # 일반 대화도 revision을 증가시켜 경쟁 요청을 차단한다.
        committed_state = updated_state.model_copy(
            update={
                "revision": max(
                    updated_state.revision,
                    expected_state.revision + 1,
                )
            }
        )

        # GameState, NPC 기록, 세션 revision은 모두 하나의 트랜잭션이다.
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            row = db.execute(
                """
                SELECT revision, state_json
                FROM game_states
                WHERE session_id = ?
                """,
                (expected_state.session_id,),
            ).fetchone()

            selection = db.execute(
                """
                SELECT active_character_id, revision
                FROM npc_sessions
                WHERE session_id = ?
                """,
                (expected_state.session_id,),
            ).fetchone()

            # 최신 상태가 아니면 쓰기를 중단한다.
            if (
                row is None
                or row["revision"] != expected_state.revision
                or GameState.model_validate_json(row["state_json"]) != expected_state
            ):
                raise ValueError("오래되었거나 변조된 GameState입니다.")

            if (
                selection is None
                or selection["active_character_id"] != turn.character_id
                or selection["revision"] != expected_state.revision
            ):
                raise ValueError("NPC 선택 상태 또는 revision이 변경됐습니다.")

            # 의미 기반 기억도 동일한 트랜잭션에서 검증한다.
            if memory_kind is not None:

                order = "ASC" if memory_kind == "first" else "DESC"

                previous_memory = db.execute(
                    f"""
                    SELECT
                        user_message,
                        npc_message,
                        source_ids_json,
                        state_revision
                    FROM npc_exchanges
                    WHERE session_id = ?
                      AND character_id = ?
                    ORDER BY id {order}
                    LIMIT 1
                    """,
                    (
                        expected_state.session_id,
                        turn.character_id,
                    ),
                ).fetchone()

                expected_memory = build_semantic_memory_reply(
                    turn.character_id,
                    kind=memory_kind,
                    previous_question=(
                        previous_memory["user_message"]
                        if previous_memory is not None
                        else None
                    ),
                    previous_revision=(
                        previous_memory["state_revision"]
                        if previous_memory is not None
                        else None
                    ),
                    previous_answer=(
                        previous_memory["npc_message"]
                        if previous_memory is not None
                        else None
                    ),
                    previous_source_ids=(
                        json.loads(previous_memory["source_ids_json"])
                        if previous_memory is not None
                        else ()
                    ),
                    current_revision=expected_state.revision,
                )

                if (
                    expected_memory is None
                    or reply.text != expected_memory
                ):
                    raise ValueError(
                        "검증되지 않은 의미 기반 기억 응답"
                    )

            if evidence_recall:
                ids, names = self._read_last_presentation_record(
                    db,
                    expected_state.session_id,
                    turn.character_id,
                    expected_state.revision,
                )

                expected = build_last_evidence_reply(
                    expected_state,
                    turn.character_id,
                    exchange.user_message,
                    ids,
                    names,
                )

                if expected is None or reply.text != expected:
                    raise ValueError("검증되지 않은 증거 기억 응답")

            # 동일 트랜잭션에서 저장된 기억을 재검증한다.
            if memory_recall:
                order = (
                    "ASC"
                    if is_first_memory_recall_question(
                        exchange.user_message
                    )
                    else "DESC"
                )

                # 정렬 방향은 서버가 결정한 고정 상수만 사용한다.
                previous = db.execute(
                    f'''
                    SELECT user_message, state_revision
                    FROM npc_exchanges
                    WHERE session_id = ?
                      AND character_id = ?
                    ORDER BY id {order}
                    LIMIT 1
                    ''',
                    (
                        expected_state.session_id,
                        turn.character_id,
                    ),
                ).fetchone()

                expected_reply = build_memory_recall_reply(
                    turn.character_id,
                    exchange.user_message,
                    previous_question=(
                        previous["user_message"]
                        if previous is not None else None
                    ),
                    previous_revision=(
                        previous["state_revision"]
                        if previous is not None else None
                    ),
                    current_revision=expected_state.revision,
                )

                if (
                    expected_reply is None
                    or reply.text != expected_reply
                ):
                    raise ValueError(
                        "검증되지 않은 기억 응답입니다."
                    )

            # 1. 게임 상태 저장
            db.execute(
                """
                UPDATE game_states
                SET revision = ?, state_json = ?
                WHERE session_id = ?
                """,
                (
                    committed_state.revision,
                    committed_state.model_dump_json(),
                    expected_state.session_id,
                ),
            )

            self._record_timeline_discoveries(
                db, expected_state, committed_state
            )

            # 2. 검증된 NPC 대화 저장
            db.execute(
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
                    expected_state.session_id,
                    turn.character_id,
                    exchange.user_message,
                    exchange.npc_message,
                    json.dumps(
                        exchange.source_ids,
                        ensure_ascii=False,
                    ),
                    exchange.state_revision,
                    exchange.display_text,
                    json.dumps(submitted_ids),
                ),
            )

            # Record only evidence explicitly submitted by the player.
            if explicit_evidence_ids:
                from crimescene.chat.npc_evidence_memory import (
                    authorized_presentation_ids,
                    presentation_names,
                )

                remembered_ids = authorized_presentation_ids(
                    committed_state,
                    turn.character_id,
                    explicit_evidence_ids,
                )

                if remembered_ids:
                    db.execute(
                        """
                        INSERT INTO npc_last_presentations (
                            session_id,
                            character_id,
                            evidence_ids_json,
                            evidence_names_json,
                            state_revision
                        )
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(session_id, character_id)
                        DO UPDATE SET
                            evidence_ids_json = excluded.evidence_ids_json,
                            evidence_names_json = excluded.evidence_names_json,
                            state_revision = excluded.state_revision
                        """,
                        (
                            expected_state.session_id,
                            turn.character_id,
                            json.dumps(remembered_ids),
                            json.dumps(
                                presentation_names(
                                    remembered_ids, evidence_rules
                                ),
                                ensure_ascii=False,
                            ),
                            committed_state.revision,
                        ),
                    )

            # 3. NPC별 대화 기록 개수 제한
            if not self._retain_all_exchanges:
                db.execute(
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
                        expected_state.session_id,
                        turn.character_id,
                        expected_state.session_id,
                        turn.character_id,
                        self._limit,
                    ),
                )

            # 4. NPC 세션 revision 동기화
            db.execute(
                """
                UPDATE npc_sessions
                SET revision = ?
                WHERE session_id = ?
                """,
                (
                    committed_state.revision,
                    expected_state.session_id,
                ),
            )

        return committed_state


class _StagedSessionRepository:
    """NPCSessionStore 검증을 재사용하되 실제 DB 쓰기는 지연한다."""

    def __init__(
        self,
        source: SQLiteCase001Repository,
    ) -> None:
        self._source = source
        self.pending: NPCExchange | None = None

    def save_selection(
        self,
        session_id: str,
        character_id: str,
        revision: int,
    ) -> None:
        raise RuntimeError("대화 처리 중 NPC 선택 변경은 허용하지 않습니다.")

    def load_selection(
        self,
        session_id: str,
    ) -> tuple[str, int] | None:
        return self._source.load_selection(session_id)

    def append_exchange(
        self,
        session_id: str,
        character_id: str,
        exchange: NPCExchange,
    ) -> None:
        if self.pending is not None:
            raise RuntimeError("하나의 트랜잭션에는 대화 한 건만 허용합니다.")

        selection = self.load_selection(session_id)

        if selection is None or selection[0] != character_id:
            raise PermissionError("현재 선택된 NPC가 아닙니다.")

        self.pending = exchange

    def load_history(
        self,
        session_id: str,
        character_id: str,
    ) -> tuple[NPCExchange, ...]:
        if self._source.retains_all_exchanges:
            selection = self._source.load_selection(session_id)

            if selection is None:
                return ()

            return self._source.load_memory_history(
                session_id,
                character_id,
                question="",
                current_revision=selection[1],
            )

        return self._source.load_history(
            session_id,
            character_id,
        )

    def load_memory_history(
        self,
        session_id: str,
        character_id: str,
        *,
        question: str,
        current_revision: int,
    ) -> tuple[NPCExchange, ...]:
        return self._source.load_memory_history(
            session_id,
            character_id,
            question=question,
            current_revision=current_revision,
        )

    def load_presentation_anchor(self, session_id, character_id, *, current_revision):
        return self._source.load_presentation_anchor(
            session_id, character_id, current_revision=current_revision,
        )

    def load_last_presentation_record(
        self,
        session_id: str,
        character_id: str,
        *,
        current_revision: int,
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        return self._source.load_last_presentation_record(
            session_id,
            character_id,
            current_revision=current_revision,
        )

    def load_last_presentation(
        self,
        session_id: str,
        character_id: str,
        *,
        current_revision: int,
    ) -> tuple[str, ...]:
        return self._source.load_last_presentation(
            session_id,
            character_id,
            current_revision=current_revision,
        )

    def delete_session(
        self,
        session_id: str,
    ) -> None:
        raise RuntimeError("대화 처리 중 세션 삭제는 허용하지 않습니다.")


@exclusive_per_session
def run_case001_npc_dialogue_atomic(
    question: str,
    *,
    session_id: str,
    repository: SQLiteCase001Repository,
    resources: NPCRAGResources,
    policies: dict[str, AccessPolicy],
    trigger_rules: tuple[NPCTriggerRule, ...],
    presented_evidence_id: str | None = None,
    presented_evidence_ids: tuple[str, ...] = (),
    comparison_evidence_ids: tuple[str, ...] = (),
    player_question: str | None = None,
    expected_revision: int | None = None,
    expected_character_id: str | None = None,
    contact_route_approved: bool = False,
    flag_config: Case001UnlockRules | None = None,
    stage_events: Callable[[GameState], GameState] | None = None,
    npc_acquisition: Callable[..., GameState] | None = None,
    reviewed_dialogue_bindings: tuple[ReviewedDialogueBinding, ...] = (),
    presentation_stage_rules: tuple[PresentationStageRule, ...] = (),
    approved_acquisition_routes: Mapping[str, AcquisitionPolicy] | None = None,
) -> Case001DialogueResult:
    """DB에서 신뢰 상태를 읽고 NPC 대화와 GameState를 원자적으로 저장한다."""

    if not isinstance(repository, SQLiteCase001Repository):
        raise TypeError("SQLiteCase001Repository가 필요합니다.")

    # 서버 DB에 저장된 최신 상태만 사용한다.
    state = repository.load_state(session_id)

    if comparison_evidence_ids and (
        presented_evidence_id is not None
        or presented_evidence_ids
        or contact_route_approved
    ):
        raise PermissionError("Ambiguous comparison request")

    # 기존 #23 대화 검증은 유지하면서 DB 쓰기만 지연한다.
    if presented_evidence_ids or comparison_evidence_ids:
        if (
            expected_revision is None
            or expected_character_id is None
            or state.revision != expected_revision
            or repository.load_selection(session_id) != (
                expected_character_id,
                expected_revision,
            )
        ):
            raise ValueError("Game state changed")

    staged = _StagedSessionRepository(repository)

    store = NPCSessionStore(repository=staged)

    # 기존 #24 테스트의 모킹 함수와 호환성을 유지합니다.
    flag_options = {"flag_config": flag_config} if flag_config is not None else {}

    if presentation_stage_rules:
        flag_options["presentation_stage_rules"] = (
            presentation_stage_rules
        )

    if approved_acquisition_routes is not None:
        flag_options["approved_acquisition_routes"] = approved_acquisition_routes

    if presented_evidence_ids:
        flag_options.update({
            "presented_evidence_ids": presented_evidence_ids,
            "expected_character_id": expected_character_id,
        })

        if contact_route_approved:
            flag_options["contact_route_approved"] = True

    if comparison_evidence_ids:
        flag_options.update({
            "comparison_evidence_ids": comparison_evidence_ids,
            "expected_character_id": expected_character_id,
        })

    if player_question is not None:
        flag_options["player_question"] = player_question

    result = run_case001_npc_dialogue(
        question,
        state=state,
        session_store=store,
        resources=resources,
        policies=policies,
        trigger_rules=trigger_rules,
        presented_evidence_id=presented_evidence_id,
        **flag_options,
    )

    if staged.pending is None or staged.pending != result.turn.exchange:
        raise RuntimeError("검증된 NPC 대화가 임시 저장되지 않았습니다.")

    # Read-only comparison must not grant evidence or progression.
    if comparison_evidence_ids:
        if result.state != state:
            raise RuntimeError("Comparison changed game state")

        if result.presentation_created or result.trigger_ids:
            raise RuntimeError("Comparison created progression events")

        committed = repository.commit_turn(
            expected_state=state,
            updated_state=state,
            turn=result.turn,
            comparison_history_ids=comparison_evidence_ids,
            **({
                "evidence_rules": getattr(resources, "evidence_rules", None),
                "explicit_evidence_ids": (
                    tuple(presented_evidence_ids)
                    or (presented_evidence_id,)
                )
            } if presented_evidence_ids or presented_evidence_id else {}),
        )

        return replace(result, state=committed)

    # 검증된 NPC 대화 결과를 기준으로 이벤트 큐를 평가합니다.
    updated = result.state

    if reviewed_dialogue_bindings:
        updated = apply_reviewed_dialogue(
            updated,
            active_character_id=result.turn.character_id,
            trigger_ids=result.trigger_ids,
            source_ids=result.turn.reply.source_ids,
            grounded=result.turn.reply.grounded,
            presented_evidence_id=presented_evidence_id,
            bindings=reviewed_dialogue_bindings,
            **(
                {"presented_evidence_ids": presented_evidence_ids}
                if presented_evidence_ids else {}
            ),
        )

    if npc_acquisition is not None:
        from crimescene.scenario.evidence_collection import (
            annotate_dialogue_acquisition,
        )

        previously_collected = frozenset(updated.evidence)

        updated = npc_acquisition(updated, result.turn)

        # 승인된 NPC 획득 처리에서 새로 생성된 증거만 기록한다.
        updated = annotate_dialogue_acquisition(
            updated,
            previously_collected=previously_collected,
            character_id=result.turn.character_id,
            presented_evidence_ids=(
                presented_evidence_ids
                or ((presented_evidence_id,) if presented_evidence_id else ())
            ),
        )

    if presented_evidence_ids and contact_route_approved is True:
        from crimescene.scenario.e30_contact import (
            record_contact_request,
        )

        updated = record_contact_request(
            updated,
            active_character_id=result.turn.character_id,
            presented_evidence_ids=presented_evidence_ids,
        )

    # Apply NPC unlocks only to an actual progression update.
    # Read-only comparisons return before reaching this block.
    if updated.revision > state.revision:
        from crimescene.scenario.expanded_npc_unlock import (
            apply_staged_npc_unlock,
        )

        updated = apply_staged_npc_unlock(updated)

    if stage_events is not None:
        updated = stage_events(updated)

    # 대화 기록, GameState, 이벤트 큐를 함께 저장합니다.
    committed = repository.commit_turn(
        expected_state=state,
        updated_state=updated,
        turn=result.turn,
        **({
            "evidence_rules": getattr(resources, "evidence_rules", None),
            "explicit_evidence_ids": (
                tuple(presented_evidence_ids)
                or (presented_evidence_id,)
            )
        } if presented_evidence_ids or presented_evidence_id else {}),
    )

    return replace(
        result,
        state=committed,
        collected_evidence_ids=tuple(
            sorted(
                eid
                for eid, item in committed.evidence.items()
                if item.stage in {"found", "resolved"}
                and eid not in state.evidence
            )
        ),
        unlocked_npc_ids=tuple(
            sorted(
                set(committed.unlocked_characters)
                - set(state.unlocked_characters)
            )
        ),
    )
