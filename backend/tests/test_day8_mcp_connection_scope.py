"""Issue #180: MCP connection reuse and isolation."""

import asyncio

from unittest.mock import patch

import pytest

from crimescene.mcp import client as client_module

from crimescene.mcp.client import (
    MCPToolPermissionError,
    MCPToolValidationError,
    MCPToolExecutionError,
)

from test_mcp_client import (
    make_client,
    make_state,
)

from test_mcp_agent_orchestrator import (
    make_runtime,
    hint_request,
    deduction_request,
    mock_search,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_scope_reuses_one_sdk_client():

    client = make_client(make_state())

    with patch.object(
        client_module,
        "Client",
        wraps=client_module.Client,
    ) as sdk:

        async with client.connection_scope():

            first = await client.call_tool(
                "get_game_context"
            )

            second = await client.call_tool(
                "get_game_context"
            )

            progress = await client.call_tool(
                "get_investigation_progress"
            )

        assert first == second
        assert progress["collected_count"] == 0
        assert sdk.call_count == 1


@pytest.mark.anyio
async def test_scope_preserves_tool_permissions():

    client = make_client(
        make_state(),
        allowed_tools={"get_game_context"},
    )

    async with client.connection_scope():

        with pytest.raises(MCPToolPermissionError):

            await client.call_tool(
                "search_authorized_evidence",
                {"query": "evidence", "limit": 3},
            )

        result = await client.call_tool(
            "get_game_context"
        )

        assert result["phase"] == "INVESTIGATION"


@pytest.mark.anyio
async def test_scope_preserves_argument_validation():

    client = make_client(make_state())

    async with client.connection_scope():

        with pytest.raises(MCPToolValidationError):

            await client.call_tool(
                "get_game_context",
                {"session_id": "other-player"},
            )

        await client.call_tool("get_game_context")


@pytest.mark.anyio
async def test_scope_rejects_another_task():

    client = make_client(make_state())

    async with client.connection_scope():

        task = asyncio.create_task(
            client.call_tool("get_game_context")
        )

        with pytest.raises(MCPToolPermissionError):
            await task

        await client.call_tool("get_game_context")


@pytest.mark.anyio
async def test_scope_rejects_nested_connection():

    client = make_client(make_state())

    async with client.connection_scope():

        with pytest.raises(MCPToolExecutionError):

            async with client.connection_scope():
                pytest.fail("Nested scope was accepted")

        await client.call_tool("get_game_context")


@pytest.mark.anyio
async def test_scope_cleanup_after_failure():

    client = make_client(make_state())

    with patch.object(
        client_module,
        "Client",
        wraps=client_module.Client,
    ) as sdk:

        with pytest.raises(ValueError, match="test failure"):

            async with client.connection_scope():

                await client.call_tool(
                    "get_game_context"
                )

                raise ValueError("test failure")

        # 실패한 연결이 다음 실행에 재사용되지 않는다.
        async with client.connection_scope():

            await client.call_tool(
                "get_game_context"
            )

        assert sdk.call_count == 2


@pytest.mark.anyio
async def test_scope_rejects_stale_revision():

    state = make_state()

    client = make_client(state)

    async with client.connection_scope():

        await client.call_tool("get_game_context")

        state.revision += 1

        with pytest.raises(MCPToolExecutionError):

            await client.call_tool(
                "get_game_context"
            )


@pytest.mark.anyio
async def test_hint_uses_single_connection():

    state, context, workflow, *_ = make_runtime()

    original = state.model_dump(mode="json")

    with patch.object(
        client_module,
        "Client",
        wraps=client_module.Client,
    ) as sdk:

        result = await workflow.execute_async(
            hint_request(2),
            context=context,
        )

        assert result.level == 2
        assert sdk.call_count == 1

    assert state.model_dump(mode="json") == original


@pytest.mark.anyio
async def test_collaboration_uses_two_connections(
    monkeypatch,
):

    state, context, workflow, *_ = make_runtime()

    search = mock_search(monkeypatch)

    original = state.model_dump(mode="json")

    with patch.object(
        client_module,
        "Client",
        wraps=client_module.Client,
    ) as sdk:

        result = await workflow.assist(
            deduction_request(),
            hint_request(2),
            context=context,
        )

        assert sdk.call_count == 2
        assert result.deduction.source_ids == ("E02",)
        assert result.hint.source_ids == ("E02",)

    search.assert_awaited_once()

    assert state.model_dump(mode="json") == original
