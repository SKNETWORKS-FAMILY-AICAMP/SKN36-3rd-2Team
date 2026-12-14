"""HTTP admission overload and recovery regression."""

import asyncio
import importlib

from threading import Event

import httpx
import pytest

import crimescene.trigger.atomic_dialogue as atomic

from crimescene.api.npc_admission import NPCAdmissionGate
from crimescene.chat.npc_chat_runtime import NPCChatTurn
from crimescene.retriever.npc_output_guard import NPCGroundedReply
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
from crimescene.trigger.case001_dialogue import Case001DialogueResult

from test_npc_agent_integration import make_app

app_module = importlib.import_module("crimescene.api.app")


def make_dialogue(question, *, state, session_store, **kwargs):
    reply = NPCGroundedReply(
        text=FALLBACK_REPLY,
        source_ids=(),
        grounded=False,
    )

    exchange = session_store.append_verified_exchange(
        state,
        "C01",
        user_message=question,
        reply=reply,
    )

    return Case001DialogueResult(
        turn=NPCChatTurn(
            character_id="C01",
            reply=reply,
            exchange=exchange,
            display_text=FALLBACK_REPLY,
        ),
        state=state,
        presentation_created=False,
        trigger_ids=(),
        disclosed_card_ids=(),
    )


async def wait_until(predicate, timeout=3):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout

    while loop.time() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.005)

    pytest.fail("Synchronization timeout")


async def start_player(client):
    response = await client.post("/api/games")
    assert response.status_code == 201

    sid = response.json()["sessionId"]

    response = await client.post(
        f"/api/games/{sid}/prologue/complete"
    )
    assert response.status_code == 200

    return sid, response.json()["revision"]


async def chat(client, sid, question="Test dialogue"):
    return await client.post(
        f"/api/games/{sid}/chat",
        json={"question": question},
    )


def test_http_overload_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_NPC_ADMISSION_ENABLED", "true"
    )

    # 작은 한도로 포화 상태를 재현합니다.
    gate = NPCAdmissionGate(
        max_active=1,
        max_waiting=1,
        wait_seconds=2.0,
    )

    monkeypatch.setattr(
        app_module,
        "NPCAdmissionGate",
        lambda: gate,
    )

    entered = Event()
    release = Event()

    def delayed_dialogue(question, **kwargs):
        if question == "Hold active slot":
            entered.set()

            if not release.wait(timeout=10):
                raise RuntimeError("Test release timeout")

        return make_dialogue(question, **kwargs)

    monkeypatch.setattr(
        atomic,
        "run_case001_npc_dialogue",
        delayed_dialogue,
    )

    app, repo, _ = make_app(tmp_path)

    async def scenario():
        clients = [
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://case001.test",
                trust_env=False,
            )
            for _ in range(4)
        ]

        first_task = None
        waiting_task = None

        try:
            players = [
                await start_player(client)
                for client in clients[:3]
            ]

            (sid_a, rev_a), (sid_b, rev_b), (sid_c, rev_c) = players

            first_task = asyncio.create_task(
                chat(clients[0], sid_a, "Hold active slot")
            )

            await wait_until(entered.is_set)

            waiting_task = asyncio.create_task(
                chat(clients[1], sid_b)
            )

            await wait_until(
                lambda: gate.snapshot() == (1, 1)
            )

            duplicate = await chat(clients[0], sid_a)
            assert duplicate.status_code == 409

            duplicate_waiting = await chat(clients[1], sid_b)
            assert duplicate_waiting.status_code == 409

            full = await chat(clients[2], sid_c)
            assert full.status_code == 503
            assert full.json()["detail"] == "NPC_ADMISSION_QUEUE_FULL"

            unauthorized = await chat(clients[3], sid_a)
            assert unauthorized.status_code == 404

            timed_out = await asyncio.wait_for(
                waiting_task, timeout=5
            )

            assert timed_out.status_code == 503
            assert timed_out.json()["detail"] == "NPC_ADMISSION_TIMEOUT"

            assert repo.load_state(sid_b).revision == rev_b
            assert repo.load_state(sid_c).revision == rev_c

            assert repo.load_history(sid_b, "C01") == ()
            assert repo.load_history(sid_c, "C01") == ()

            assert gate.snapshot() == (1, 0)

            release.set()

            first = await asyncio.wait_for(
                first_task, timeout=5
            )

            assert first.status_code == 200
            assert repo.load_state(sid_a).revision == rev_a + 1

            assert gate.snapshot() == (0, 0)

            # 과부하 해소 후 재요청이 정상 처리되어야 합니다.
            recovered = await chat(clients[1], sid_b)

            assert recovered.status_code == 200
            assert repo.load_state(sid_b).revision == rev_b + 1
            assert len(repo.load_history(sid_b, "C01")) == 1

            assert gate.snapshot() == (0, 0)

        finally:
            release.set()

            tasks = [
                task for task in (first_task, waiting_task)
                if task is not None
            ]

            if tasks:
                await asyncio.gather(
                    *tasks, return_exceptions=True
                )

            for client in clients:
                await client.aclose()

    asyncio.run(scenario())


def test_disabled_feature_preserves_existing_chat(
    tmp_path, monkeypatch
):
    monkeypatch.delenv(
        "CRIMESCENE_NPC_ADMISSION_ENABLED",
        raising=False,
    )

    def forbidden_gate():
        pytest.fail("Disabled admission gate instantiated")

    monkeypatch.setattr(
        app_module,
        "NPCAdmissionGate",
        forbidden_gate,
    )

    monkeypatch.setattr(
        atomic,
        "run_case001_npc_dialogue",
        make_dialogue,
    )

    app, repo, _ = make_app(tmp_path)

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://case001.test",
            trust_env=False,
        ) as client:
            sid, revision = await start_player(client)

            response = await chat(client, sid)

            assert response.status_code == 200
            assert repo.load_state(sid).revision == revision + 1
            assert len(repo.load_history(sid, "C01")) == 1

    asyncio.run(scenario())
