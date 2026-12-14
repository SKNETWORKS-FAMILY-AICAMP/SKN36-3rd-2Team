from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

import pytest

from crimescene.api.npc_admission import (
    AdmissionRejected,
    NPCAdmissionGate,
)


def wait_for_snapshot(gate, expected):
    deadline = monotonic() + 3

    while monotonic() < deadline:
        if gate.snapshot() == expected:
            return
        sleep(0.005)

    pytest.fail(f"Unexpected snapshot: {gate.snapshot()}")


def test_slot_released_after_success():
    gate = NPCAdmissionGate()

    with gate.slot("test-a"):
        assert gate.snapshot() == (1, 0)

    assert gate.snapshot() == (0, 0)


def test_slot_released_after_exception():
    gate = NPCAdmissionGate()

    with pytest.raises(RuntimeError):
        with gate.slot("test-a"):
            raise RuntimeError("Synthetic failure")

    assert gate.snapshot() == (0, 0)

    with gate.slot("test-a"):
        assert gate.snapshot() == (1, 0)


def test_duplicate_session_rejected():
    gate = NPCAdmissionGate()

    with gate.slot("test-a"):
        with pytest.raises(AdmissionRejected) as caught:
            with gate.slot("test-a"):
                pytest.fail("Duplicate entered")

    assert caught.value.status_code == 409
    assert gate.snapshot() == (0, 0)


def test_queue_timeout_releases_reservation():
    gate = NPCAdmissionGate(
        max_active=1,
        max_waiting=1,
        wait_seconds=0.05,
    )

    with gate.slot("test-a"):
        with pytest.raises(AdmissionRejected) as caught:
            with gate.slot("test-b"):
                pytest.fail("Timeout request entered")

        assert caught.value.code == "NPC_ADMISSION_TIMEOUT"
        assert gate.snapshot() == (1, 0)

    assert gate.snapshot() == (0, 0)


def test_waiting_request_resumes():
    gate = NPCAdmissionGate(
        max_active=1,
        max_waiting=1,
        wait_seconds=5,
    )

    entered = Event()

    def worker():
        with gate.slot("test-b"):
            entered.set()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with gate.slot("test-a"):
            future = pool.submit(worker)

            wait_for_snapshot(gate, (1, 1))

            assert not entered.is_set()

        future.result(timeout=3)

    assert entered.is_set()
    assert gate.snapshot() == (0, 0)


def test_queue_full_and_duplicate_waiting_session():
    gate = NPCAdmissionGate(
        max_active=1,
        max_waiting=1,
        wait_seconds=5,
    )

    def worker():
        with gate.slot("test-b"):
            return True

    with ThreadPoolExecutor(max_workers=1) as pool:
        with gate.slot("test-a"):
            future = pool.submit(worker)

            wait_for_snapshot(gate, (1, 1))

            with pytest.raises(AdmissionRejected) as caught:
                with gate.slot("test-c"):
                    pytest.fail("Queue overflow")

            assert caught.value.code == "NPC_ADMISSION_QUEUE_FULL"
            assert caught.value.status_code == 503

            with pytest.raises(AdmissionRejected) as duplicate:
                with gate.slot("test-b"):
                    pytest.fail("Duplicate waiting request")

            assert duplicate.value.status_code == 409

        assert future.result(timeout=3)

    assert gate.snapshot() == (0, 0)


@pytest.mark.parametrize(
    "active,waiting,timeout",
    [(0, 8, 5), (8, -1, 5), (8, 8, -1)],
)
def test_invalid_configuration(active, waiting, timeout):
    with pytest.raises(ValueError):
        NPCAdmissionGate(active, waiting, timeout)
