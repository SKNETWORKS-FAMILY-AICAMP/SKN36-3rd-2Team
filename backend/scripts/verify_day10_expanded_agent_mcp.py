"""Issue #258 - Live expanded release Agent/MCP smoke test.

Uses real content and retrieval services.
Writes game state only to a temporary SQLite database.
"""

import asyncio
import json
import secrets
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import evaluate_day7_npc_baseline as baseline

from evaluate_day10_npc_ab import configured_suite

from fastapi.testclient import TestClient
from mcp import Client

from crimescene.api.app import create_app
from crimescene.api.django_content_client import DjangoContentClient
from crimescene.mcp.context import BoundMCPContext
from crimescene.mcp.server import create_readonly_mcp_server
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


VERSION = baseline.CONTENT_VERSION
RELEASE = baseline.RELEASE_VERSION
DJANGO_URL = "http://127.0.0.1:18004"

RESULTS = []


def record(name):
    RESULTS.append({"name": name, "status": "PASS"})
    print(f"PASS: {name}")


def request(client, method, path, expected, **kwargs):
    response = client.request(method, path, **kwargs)

    assert response.status_code == expected, (
        f"{method} returned {response.status_code}; "
        f"expected {expected}"
    )

    return response


def server_for(state, repository, resources, django):
    context = BoundMCPContext.from_owned_game_state(
        state=state,
        load_state=repository.load_state,
        active_character_id="C01",
    )

    return create_readonly_mcp_server(
        context=context,
        evidence_rules=resources.evidence_rules,
        npc_cards=resources.npc_cards,
        evaluator=resources.evaluator,
        django_client=django,
        rag_resources=resources,
    )


async def invoke(client, tool, arguments=None):
    result = await client.call_tool(
        tool,
        arguments or {},
    )

    assert not result.is_error, f"MCP tool failed: {tool}"
    assert result.structured_content is not None

    return result.structured_content


async def verify_empty(server, state, query):
    async with Client(
        server, raise_exceptions=False
    ) as client:
        context = await invoke(
            client, "get_game_context"
        )

        assert context["revision"] == state.revision
        assert context["current_chapter"] == state.current_chapter
        assert context["collected_evidence_ids"] == []

        record("MCP_GAME_CONTEXT")

        progress = await invoke(
            client, "get_investigation_progress"
        )

        assert progress["total_count"] == 30
        assert progress["collected_count"] == 0
        assert progress["score"] == 0
        assert not progress["can_accuse"]

        record("MCP_EMPTY_PROGRESS")

        result = await invoke(
            client,
            "search_authorized_evidence",
            {"query": query, "limit": 3},
        )

        assert result["items"] == []

        record("MCP_UNCOLLECTED_EVIDENCE_DENIED")


async def verify_collected(
    server, state, resources, query
):
    async with Client(
        server, raise_exceptions=False
    ) as client:
        progress = await invoke(
            client, "get_investigation_progress"
        )

        assert progress["collected_count"] == 1
        assert progress["total_count"] == 30
        assert progress["score"] == state.score

        record("MCP_COLLECTED_PROGRESS")

        result = await invoke(
            client,
            "search_authorized_evidence",
            {"query": query, "limit": 3},
        )

        assert result["items"]

        for item in result["items"]:
            assert set(item["evidence_ids"]) == {"E01"}

        record("MCP_AUTHORIZED_RAG_SEARCH")

        knowledge = await invoke(
            client, "get_npc_knowledge"
        )

        assert knowledge["character_id"] == "C01"
        assert knowledge["items"]

        trusted = {
            card["id"]: card
            for card in resources.npc_cards
            if card["character_id"] == "C01"
        }

        for item in knowledge["items"]:
            assert item["card_id"] in trusted
            card = trusted[item["card_id"]]

            assert item["content"] == card["body"]
            assert item["truth_status"] == card["truth_status"]

        record("MCP_AUTHORIZED_NPC_KNOWLEDGE")


async def verify_stale(server):
    async with Client(
        server, raise_exceptions=False
    ) as client:
        result = await client.call_tool(
            "get_game_context", {}
        )

        assert result.is_error

        record("MCP_STALE_CONTEXT_DENIED")


def verify_agents(client, base, state, query, collected):
    bodies = {
        "deduction": {"message": query},
        "hint": {"level": 2},
        "assist": {"message": query, "level": 2},
    }

    for endpoint, body in bodies.items():
        response = request(
            client,
            "POST",
            f"{base}/agents/{endpoint}",
            200,
            json={
                **body,
                "expectedRevision": state.revision,
            },
        )

        data = response.json()
        assert data["revision"] == state.revision
        assert response.headers["cache-control"] == "no-store"

        parts = (
            [data["deduction"], data["hint"]]
            if endpoint == "assist"
            else [data]
        )

        for part in parts:
            assert part["text"]
            assert part["revision"] == state.revision

            expected = ["E01"] if collected else []

            assert part["sourceIds"] == expected

        suffix = "COLLECTED" if collected else "EMPTY"

        record(f"AGENT_{endpoint.upper()}_{suffix}")


def run(resources, django):
    assert resources.content_version == VERSION
    assert len(resources.evidence_rules) == 30

    document = next(
        doc for doc in resources.documents
        if tuple(doc.source_evidence_ids) == ("E01",)
    )

    query = document.title[:200].strip()
    assert query

    requirements = django.get_evidence_requirements(
        "CASE-001", "E01"
    )

    assert requirements.evidence_id == "E01"
    assert not requirements.prerequisites

    record("DJANGO_EVIDENCE_APPROVAL")

    with TemporaryDirectory(
        prefix="crimescene-issue258-"
    ) as directory:
        db = Path(directory) / "game.sqlite3"

        repository = SQLiteCase001Repository(db)

        app = create_app(
            repository,
            session_secret=secrets.token_hex(32),
            dialogue_resources=resources,
        )

        app.state.content_version = VERSION
        app.state.dialogue_resources = resources
        app.state.django_content_client = django

        with TestClient(app) as owner:
            created = request(
                owner, "POST", "/api/games", 201
            )

            sid = created.json()["sessionId"]
            base = f"/api/games/{sid}"

            request(
                owner,
                "POST",
                f"{base}/prologue/complete",
                200,
            )

            empty = repository.load_state(sid)

            assert empty.content_version == VERSION
            assert not empty.evidence

            record("EXPANDED_SESSION_CREATED")

            old_server = server_for(
                empty, repository, resources, django
            )

            asyncio.run(
                verify_empty(old_server, empty, query)
            )

            verify_agents(
                owner, base, empty, query, False
            )

            assert repository.load_state(sid) == empty

            record("EMPTY_AGENT_MCP_READONLY")

            # Seed one collected evidence in the isolated test DB.
            # This is not an evidence acquisition gameplay test.
            seeded = GameState.model_validate({
                **empty.model_dump(mode="python"),
                "evidence": {"E01": {"stage": "found"}},
                "score": resources.evidence_rules["E01"].score,
                "revision": empty.revision + 1,
            })

            repository.commit_state(
                expected_state=empty,
                updated_state=seeded,
            )

            state = repository.load_state(sid)

            assert set(state.evidence) == {"E01"}

            record("ISOLATED_EVIDENCE_FIXTURE")

            asyncio.run(verify_stale(old_server))

            current_server = server_for(
                state, repository, resources, django
            )

            asyncio.run(
                verify_collected(
                    current_server,
                    state,
                    resources,
                    query,
                )
            )

            verify_agents(
                owner, base, state, query, True
            )

            request(
                owner,
                "POST",
                f"{base}/agents/deduction",
                403,
                json={
                    "message": "E02",
                    "expectedRevision": state.revision,
                },
            )

            record("AGENT_UNCOLLECTED_EVIDENCE_DENIED")

            request(
                owner,
                "POST",
                f"{base}/agents/assist",
                409,
                json={
                    "message": query,
                    "level": 2,
                    "expectedRevision": empty.revision,
                },
            )

            record("AGENT_STALE_REVISION_DENIED")

            with TestClient(app) as stranger:
                request(
                    stranger,
                    "GET",
                    base,
                    404,
                )

                request(
                    stranger,
                    "POST",
                    f"{base}/agents/assist",
                    404,
                    json={
                        "message": query,
                        "level": 2,
                        "expectedRevision": state.revision,
                    },
                )

            record("AGENT_CROSS_SESSION_DENIED")

            assert repository.load_state(sid) == state

            record("COLLECTED_AGENT_MCP_READONLY")

            reopened = SQLiteCase001Repository(db)

            assert reopened.load_state(sid) == state
            assert reopened.load_selection(sid) == (
                repository.load_selection(sid)
            )

            record("SQLITE_SESSION_RESTORATION")

            request(owner, "GET", base, 200)

            record("OWNER_SESSION_RESUME")


def main():
    started = perf_counter()

    output_dir = (
        baseline.LOCAL / "day10_final_regression"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    output = output_dir / (
        "expanded-agent-mcp-"
        + datetime.now().strftime("%Y%m%d-%H%M%S")
        + ".json"
    )

    token = (
        baseline.LOCAL
        / "case001_1120_release/service-token.txt"
    ).read_text(encoding="utf-8-sig").strip()

    assert token

    report = {
        "content_version": VERSION,
        "release_version": RELEASE,
        "live_game_database_used": False,
        "mock_services": False,
        "fixture_seeded_evidence": True,
        "results": RESULTS,
        "complete": False,
    }

    try:
        with configured_suite("enhanced"):
            with (
                baseline.load_expanded_release_resources(
                    catalog_path=(
                        baseline.LOCAL
                        / "case001_1120_runtime/catalog.draft.json"
                    ),
                    dataset_root=(
                        baseline.LOCAL / "case001_1120_rag"
                    ),
                    token=token,
                    release_version=RELEASE,
                ) as resources,
                DjangoContentClient(
                    base_url=DJANGO_URL,
                    token=token,
                ) as django,
            ):
                run(resources, django)

        report["complete"] = True

    except Exception as exc:
        report["error_type"] = type(exc).__name__
        raise

    finally:
        report["passed"] = len(RESULTS)
        report["elapsed_seconds"] = round(
            perf_counter() - started, 3
        )

        output.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        print("PASSED CHECKPOINTS:", len(RESULTS))
        print("COMPLETE:", report["complete"])
        print("RESULT:", output)


if __name__ == "__main__":
    main()
