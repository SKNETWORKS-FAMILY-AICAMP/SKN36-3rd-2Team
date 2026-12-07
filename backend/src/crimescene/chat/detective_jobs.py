"""Bounded, process-local detective inference jobs."""

import sqlite3
from copy import deepcopy
from dataclasses import dataclass, field
from threading import Lock, Thread
from time import monotonic
from uuid import uuid4

from crimescene.chat import detective_ollama
from crimescene.chat.detective_memory import (
    HypothesisError,
    InvestigationMemory,
)


from crimescene.chat.detective_persistence import (
    PersistenceConflict,
)


MAX_SESSIONS = 128
MAX_TURNS = 12
TTL_SECONDS = 21600


@dataclass
class Conversation:
    scope: tuple
    memory_scope: tuple
    memory: InvestigationMemory = field(
        default_factory=InvestigationMemory
    )
    turns: list[dict] = field(default_factory=list)
    job: dict | None = None
    touched: float = field(default_factory=monotonic)
    storage_token: str | None = None


class DetectiveJobStore:
    def __init__(self, storage=None):
        self._storage = storage
        self._lock = Lock()
        self._sessions: dict[str, Conversation] = {}
        self._running = False

    def _storage_call(self, method, *args):
        try:
            return method(*args)

        except PersistenceConflict:
            raise detective_ollama.DetectiveChatError(
                "수사 상태가 변경되었습니다. 다시 시도해 주세요.",
                409,
            ) from None

        except (sqlite3.Error, ValueError, TypeError):
            raise detective_ollama.DetectiveChatError(
                "수사 기억을 저장하거나 불러오지 못했습니다.",
                503,
            ) from None

    def _save_memory(
        self, item, state, memory, turns
    ):
        if self._storage is None:
            return item.storage_token

        return self._storage_call(
            self._storage.save,
            state,
            item.storage_token,
            memory,
            turns,
        )

    def _purge(self):
        now = monotonic()

        for sid, item in list(self._sessions.items()):
            running = (
                item.job
                and item.job["status"] == "running"
            )

            if not running and now - item.touched > TTL_SECONDS:
                del self._sessions[sid]

    def _current(
        self,
        session_id: str,
        scope: tuple,
        memory_scope: tuple,
        *,
        create: bool,
        expected_state=None,
    ) -> Conversation | None:
        item = self._sessions.get(session_id)

        if self._storage is not None:
            if (
                expected_state is None
                or expected_state.session_id != session_id
                or self._storage.scopes(expected_state)
                != (scope, memory_scope)
            ):
                raise detective_ollama.DetectiveChatError(
                    "수사 기억의 접근 범위가 일치하지 않습니다.",
                    409,
                )

            snapshot = self._storage_call(
                self._storage.load,
                expected_state,
            )

            if (
                item is not None
                and item.scope == scope
                and item.memory_scope == memory_scope
                and item.storage_token == snapshot.token
            ):
                return item

            if (
                not create
                and item is None
                and snapshot.token is None
            ):
                return None

            restored = Conversation(
                scope=scope,
                memory_scope=memory_scope,
                memory=snapshot.memory,
                turns=snapshot.turns,
                storage_token=snapshot.token,
            )

            # A read-only lookup must not grow the cache.
            if create or item is not None:
                self._sessions[session_id] = restored

            return restored

        if item is None and not create:
            return None

        if item is not None:
            if (
                item.scope == scope
                and item.memory_scope == memory_scope
            ):
                return item

        memory = InvestigationMemory()

        if (
            item is not None
            and item.memory_scope == memory_scope
        ):
            # Preserve player-authored memory only.
            memory = deepcopy(item.memory)

        item = Conversation(
            scope=scope,
            memory_scope=memory_scope,
            memory=memory,
        )

        self._sessions[session_id] = item

        return item

    def read(
        self,
        session_id: str,
        scope: tuple,
        *,
        memory_scope: tuple | None = None,
        expected_state=None,
    ) -> dict:
        with self._lock:
            self._purge()

            item = self._current(
                session_id,
                scope,
                memory_scope if memory_scope is not None else scope,
                create=False,
                expected_state=expected_state,
            )

            if item is None:
                return {
                    "turns": [],
                    "job": None,
                    "hypotheses": [],
                }

            item.touched = monotonic()

            return deepcopy({
                "turns": item.turns,
                "job": item.job,
                "hypotheses": item.memory.hypotheses,
            })

    def start(
        self,
        *,
        session_id: str,
        scope: tuple,
        question: str,
        context: dict,
        validate,
        memory_scope: tuple | None = None,
        expected_state=None,
    ) -> dict:
        with self._lock:
            self._purge()

            if self._running:
                raise detective_ollama.DetectiveChatError(
                    "동료 형사가 다른 요청을 처리 중입니다.",
                    429,
                )

            if session_id not in self._sessions:
                if len(self._sessions) >= MAX_SESSIONS:
                    oldest = min(
                        self._sessions,
                        key=lambda sid: self._sessions[sid].touched,
                    )
                    del self._sessions[oldest]

            item = self._current(
                session_id,
                scope,
                memory_scope if memory_scope is not None else scope,
                create=True,
                expected_state=expected_state,
            )

            assert item is not None

            try:
                candidate_memory = deepcopy(item.memory)

                command_reply = candidate_memory.apply_command(
                    question,
                    context,
                )
            except HypothesisError as exc:
                raise detective_ollama.DetectiveChatError(
                    str(exc), 422
                ) from None

            if command_reply is not None:
                candidate_turns = (
                    item.turns + [{
                        "question": question,
                        "answer": command_reply,
                        "evidenceIds": [],
                        "model": detective_ollama.MODEL,
                    }]
                )[-MAX_TURNS:]

                token = self._save_memory(
                    item,
                    expected_state,
                    candidate_memory,
                    candidate_turns,
                )

                item.memory = candidate_memory
                item.turns = candidate_turns
                item.storage_token = token

                item.job = {
                    "id": str(uuid4()),
                    "question": question,
                    "status": "succeeded",
                }

                item.touched = monotonic()

                return deepcopy(item.job)

            try:
                history = item.memory.build_history(question)
            except HypothesisError as exc:
                raise detective_ollama.DetectiveChatError(
                    str(exc), 422
                ) from None

            context = {
                **context,
                "playerHypotheses": (
                    []
                    if context.get("transcriptsExcluded")
                    else deepcopy(item.memory.hypotheses)
                ),
            }

            job_id = str(uuid4())

            item.job = {
                "id": job_id,
                "question": question,
                "status": "running",
            }

            item.touched = monotonic()
            self._running = True

            if self._storage is None:
                item.memory.remember_question(question)

            initial = deepcopy(item.job)

        def run():
            result = None
            error = None

            try:
                validate()

                result = detective_ollama.generate_reply(
                    context,
                    question,
                    history=history,
                )

                validate()

            except detective_ollama.DetectiveChatError as exc:
                error = str(exc)

            except Exception:
                # Do not disclose exception details or private content.
                error = "동료 형사 요청을 완료하지 못했습니다."

            finally:
                with self._lock:
                    try:
                        current = self._sessions.get(
                            session_id
                        )

                        if (
                            current is None
                            or current.job is None
                            or current.job["id"] != job_id
                        ):
                            return

                        if error is not None or result is None:
                            current.job["status"] = "failed"
                            current.job["error"] = (
                                error or "응답 생성 실패"
                            )
                        else:
                            candidate_memory = deepcopy(
                                current.memory
                            )

                            if self._storage is not None:
                                candidate_memory.remember_question(
                                    question
                                )

                            candidate_turns = (
                                current.turns + [{
                                    "question": question,
                                    "answer": result["answer"],
                                    "evidenceIds": result["evidenceIds"],
                                    "model": result["model"],
                                }]
                            )[-MAX_TURNS:]

                            try:
                                token = self._save_memory(
                                    current,
                                    expected_state,
                                    candidate_memory,
                                    candidate_turns,
                                )

                            except detective_ollama.DetectiveChatError as exc:
                                current.job["status"] = "failed"
                                current.job["error"] = str(exc)

                            else:
                                current.memory = candidate_memory
                                current.turns = candidate_turns
                                current.storage_token = token
                                current.job["status"] = "succeeded"

                        current.touched = monotonic()

                    finally:
                        self._running = False

        try:
            Thread(
                target=run,
                name="detective-inference",
                daemon=True,
            ).start()

        except Exception:
            with self._lock:
                self._running = False
                item.job["status"] = "failed"
                item.job["error"] = "추론 작업 시작 실패"

            raise detective_ollama.DetectiveChatError(
                "동료 형사를 시작할 수 없습니다.", 503
            ) from None

        return initial
