"""Issue #180: Remove duplicated agent computation."""

from unittest.mock import patch

import pytest

from test_mcp_agent_orchestrator import (
    make_runtime,
    deduction_request,
    hint_request,
    mock_search,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_empty_collaboration_computes_once():

    state, context, workflow, deduction, hint, _ = (
        make_runtime(collected=())
    )

    original = state.model_dump(mode="json")

    with (
        patch.object(
            deduction,
            "_build_result",
            wraps=deduction._build_result,
        ) as deduction_build,

        patch.object(
            hint,
            "_build_result",
            wraps=hint._build_result,
        ) as hint_build,
    ):

        result = await workflow.assist(
            deduction_request(),
            hint_request(2),
            context=context,
        )

        assert not result.deduction.source_ids
        assert not result.hint.source_ids

        assert deduction_build.call_count == 1
        assert hint_build.call_count == 1

    assert state.model_dump(mode="json") == original


@pytest.mark.anyio
@pytest.mark.parametrize("level", [1, 2, 3])
async def test_hint_computes_once(level):

    state, context, workflow, _, hint, _ = (
        make_runtime()
    )

    original = state.model_dump(mode="json")

    with patch.object(
        hint,
        "_build_result",
        wraps=hint._build_result,
    ) as build:

        result = await workflow.execute_async(
            hint_request(level),
            context=context,
        )

        assert result.level == level
        assert build.call_count == 1

    assert state.model_dump(mode="json") == original


@pytest.mark.anyio
async def test_collected_collaboration_computes_once(
    monkeypatch,
):

    state, context, workflow, deduction, hint, _ = (
        make_runtime()
    )

    search = mock_search(monkeypatch)

    original = state.model_dump(mode="json")

    with (
        patch.object(
            deduction,
            "_build_result",
            wraps=deduction._build_result,
        ) as deduction_build,

        patch.object(
            hint,
            "_build_result",
            wraps=hint._build_result,
        ) as hint_build,
    ):

        result = await workflow.assist(
            deduction_request(),
            hint_request(2),
            context=context,
        )

        assert result.deduction.source_ids == ("E02",)
        assert result.hint.source_ids == ("E02",)

        assert deduction_build.call_count == 1
        assert hint_build.call_count == 1

    search.assert_awaited_once()

    assert state.model_dump(mode="json") == original


@pytest.mark.anyio
async def test_stale_context_blocks_computation():

    state, context, workflow, deduction, hint, _ = (
        make_runtime()
    )

    state.revision += 1

    with (
        patch.object(
            deduction,
            "_build_result",
            wraps=deduction._build_result,
        ) as deduction_build,

        patch.object(
            hint,
            "_build_result",
            wraps=hint._build_result,
        ) as hint_build,
    ):

        with pytest.raises(RuntimeError):

            await workflow.assist(
                deduction_request(),
                hint_request(2),
                context=context,
            )

        deduction_build.assert_not_called()
        hint_build.assert_not_called()
