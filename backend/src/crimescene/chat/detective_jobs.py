"""Bounded, process-local detective inference jobs."""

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


class DetectiveJobStore:
    def __init__(self):
        self._lock = Lock()
        self._sessions: dict[str, Conversation] = {}
        self._running = False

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
    ) -> Conversation | None:
        item = self._sessions.get(session_id)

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
    ) -> dict:
        with self._lock:
            self._purge()

            item = self._current(
                session_id,
                scope,
                memory_scope if memory_scope is not None else scope,
                create=False,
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
            )

            assert item is not None

            try:
                command_reply = item.memory.apply_command(
                    question,
                    context,
                )
            except HypothesisError as exc:
                raise detective_ollama.DetectiveChatError(
                    str(exc), 422
                ) from None

            if command_reply is not None:
                item.job = {
                    "id": str(uuid4()),
                    "question": question,
                    "status": "succeeded",
                }

                item.turns.append({
                    "question": question,
                    "answer": command_reply,
                    "evidenceIds": [],
                    "model": detective_ollama.MODEL,
                })

                item.turns = item.turns[-MAX_TURNS:]
                item.touched = monotonic()

                return deepcopy(item.job)

            try:
                history = item.memory.build_history(question)
            except HypothesisError as exc:
                raise detective_ollama.DetectiveChatError(
                    str(exc), 422
                ) from None

            job_id = str(uuid4())

            item.job = {
                "id": job_id,
                "question": question,
                "status": "running",
            }

            item.touched = monotonic()
            self._running = True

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
                            current.turns.append({
                                "question": question,
                                "answer": result["answer"],
                                "evidenceIds": result["evidenceIds"],
                                "model": result["model"],
                            })

                            current.turns = (
                                current.turns[-MAX_TURNS:]
                            )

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
