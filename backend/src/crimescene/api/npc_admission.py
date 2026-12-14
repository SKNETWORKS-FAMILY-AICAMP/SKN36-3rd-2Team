"""Bounded, process-local NPC dialogue admission control."""

from contextlib import contextmanager
from threading import Condition


class AdmissionRejected(RuntimeError):
    def __init__(self, code: str, status_code: int):
        super().__init__(code)
        self.code = code
        self.status_code = status_code


class NPCAdmissionGate:
    """Limit active and waiting dialogue requests."""

    def __init__(
        self,
        max_active: int = 8,
        max_waiting: int = 8,
        wait_seconds: float = 5.0,
    ):
        if type(max_active) is not int or max_active < 1:
            raise ValueError("Invalid active limit")

        if type(max_waiting) is not int or max_waiting < 0:
            raise ValueError("Invalid waiting limit")

        if not 0 <= wait_seconds <= 30:
            raise ValueError("Invalid waiting timeout")

        self.max_active = max_active
        self.max_waiting = max_waiting
        self.wait_seconds = wait_seconds

        self._condition = Condition()
        self._active = 0
        self._sessions: set[str] = set()

    def snapshot(self) -> tuple[int, int]:
        """Return active and waiting counts without session IDs."""
        with self._condition:
            return (
                self._active,
                len(self._sessions) - self._active,
            )

    @contextmanager
    def slot(self, session_id: str):

        if not isinstance(session_id, str) or not session_id:
            raise ValueError("Invalid session")

        with self._condition:

            if session_id in self._sessions:
                raise AdmissionRejected(
                    "NPC_DIALOGUE_ALREADY_ACTIVE",
                    409,
                )

            capacity = self.max_active + self.max_waiting

            if len(self._sessions) >= capacity:
                raise AdmissionRejected(
                    "NPC_ADMISSION_QUEUE_FULL",
                    503,
                )

            self._sessions.add(session_id)

            try:
                acquired = self._condition.wait_for(
                    lambda: self._active < self.max_active,
                    timeout=self.wait_seconds,
                )

                if not acquired:
                    raise AdmissionRejected(
                        "NPC_ADMISSION_TIMEOUT",
                        503,
                    )

            except BaseException:
                self._sessions.remove(session_id)
                self._condition.notify_all()
                raise

            self._active += 1

        try:
            yield

        finally:
            with self._condition:
                self._active -= 1
                self._sessions.remove(session_id)
                self._condition.notify_all()
