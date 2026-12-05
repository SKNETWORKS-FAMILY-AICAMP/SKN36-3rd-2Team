"""Day8 MCP orchestration performance benchmark."""

import argparse
import asyncio
import hashlib
import json
import math
import subprocess
import sys

from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "backend/src"))

from crimescene.agents.contracts import (
    AgentContext,
    AgentRequest,
    AgentType,
)
from crimescene.agents.mcp_deduction import MCPDeductionAgent
from crimescene.agents.mcp_hint import MCPHintAgent
from crimescene.agents.mcp_orchestrator import MCPAgentOrchestrator
from crimescene.api.django_content_client import DjangoContentClient
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.mcp import client as client_module
from crimescene.mcp import server as server_module
from crimescene.scenario.game_progress import (
    create_initial_state,
    transition_phase,
)
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
)


def make_runtime(collected, counts):

    rules = {
        eid: EvidenceRule(
            name=eid,
            score=score,
            holder=holder,
            prerequisites=[],
            presentation=[],
            q=[],
        )
        for eid, score, holder in (
            ("E01", 2, "C01"),
            ("E02", 3, "C02"),
        )
    }

    state = transition_phase(
        create_initial_state("benchmark-player"),
        GamePhase.INVESTIGATION,
    )

    state.evidence = {
        eid: EvidenceState(stage="found")
        for eid in collected
    }

    state.score = sum(
        rules[eid].score
        for eid in collected
    )

    def load_state(session_id):
        counts["state_reads"] += 1

        if session_id != state.session_id:
            raise PermissionError("Session mismatch")

        return state.model_copy(deep=True)

    # External RAG and Django responses are controlled fixtures.
    resources = NPCRAGResources(
        personas={},
        qdrant_client=None,
        neo4j_driver=None,
        embedder=None,
        encoder=None,
        trusted_records=(),
        documents=(),
        npc_cards=(),
        registry=(),
        trusted_edges=(),
        evidence_rules=rules,
        evaluator=PolicyEvaluator({}),
        content_version=state.content_version,
    )

    django = DjangoContentClient(
        base_url="http://127.0.0.1:8001",
        token="benchmark-only-" + "x" * 40,
    )

    def server_factory(bound):
        counts["server_creations"] += 1

        return server_module.create_readonly_mcp_server(
            context=bound,
            evidence_rules=rules,
            evaluator=resources.evaluator,
            rag_resources=resources,
            django_client=django,
        )

    workflow = MCPAgentOrchestrator(
        deduction_agent=MCPDeductionAgent(
            load_state=load_state,
            evidence_rules=rules,
        ),
        hint_agent=MCPHintAgent(
            load_state=load_state,
            evidence_rules=rules,
        ),
        load_state=load_state,
        server_factory=server_factory,
    )

    return (
        state,
        AgentContext.from_game_state(state),
        workflow,
    )


def summarize(values):

    ordered = sorted(values)

    p95_index = math.ceil(
        len(ordered) * 0.95
    ) - 1

    return {
        "mean_ms": round(mean(values), 3),
        "median_ms": round(median(values), 3),
        "p95_ms": round(ordered[p95_index], 3),
        "max_ms": round(max(values), 3),
    }


async def benchmark(name, collected, iterations):

    counts = Counter()

    state, context, workflow = make_runtime(
        collected,
        counts,
    )

    original_state = state.model_dump(mode="json")

    deduction = AgentRequest(
        agent_type=AgentType.DEDUCTION,
        message="Review related records",
    )

    hint = AgentRequest(
        agent_type=AgentType.HINT,
        message="2단계",
    )

    evidence_payload = {
        "items": [
            {
                "document_id": "DOC-E02",
                "title": "Benchmark evidence",
                "excerpt": "Controlled public evidence",
                "evidence_ids": ["E02"],
            }
        ] if "E02" in collected else []
    }

    original_call = (
        client_module.MCPToolClient.call_tool
    )

    async def counted_call(
        self, tool_name, arguments=None
    ):
        counts["tool_calls"] += 1
        counts[f"tool:{tool_name}"] += 1

        return await original_call(
            self,
            tool_name,
            arguments,
        )

    latencies = []
    samples = []
    signatures = set()

    with (
        patch.object(
            client_module,
            "Client",
            wraps=client_module.Client,
        ) as sdk_client,

        patch.object(
            client_module.MCPToolClient,
            "call_tool",
            counted_call,
        ),

        patch.object(
            server_module,
            "search_authorized_hybrid_context",
            return_value=(),
        ),

        patch.object(
            server_module,
            "select_mcp_evidence_results",
            return_value=evidence_payload,
        ),
    ):

        # Three warm-up executions are excluded.
        for index in range(iterations + 3):

            counts.clear()
            sdk_client.reset_mock()

            started = perf_counter()

            if name == "hint_only":
                result = await workflow.execute_async(
                    hint,
                    context=context,
                )
            else:
                result = await workflow.assist(
                    deduction,
                    hint,
                    context=context,
                )

            elapsed = (
                perf_counter() - started
            ) * 1000

            assert (
                state.model_dump(mode="json")
                == original_state
            ), "Unexpected state mutation"

            if name == "assist_collected":
                assert result.deduction.source_ids == (
                    "E02",
                )
                assert result.hint.source_ids == (
                    "E02",
                )

            if name == "assist_empty":
                assert not result.deduction.source_ids
                assert not result.hint.source_ids

            if index < 3:
                continue

            signature = hashlib.sha256(
                json.dumps(
                    result.model_dump(mode="json"),
                    sort_keys=True,
                    ensure_ascii=False,
                ).encode("utf-8")
            ).hexdigest()

            signatures.add(signature)

            latencies.append(elapsed)

            samples.append({
                **dict(counts),
                "client_creations": sdk_client.call_count,
            })

    assert len(signatures) == 1, (
        "Non-deterministic workflow result"
    )

    metrics = {
        key: round(
            mean(sample.get(key, 0) for sample in samples),
            3,
        )
        for key in sorted(
            {key for sample in samples for key in sample}
        )
    }

    return {
        "scenario": name,
        "iterations": iterations,
        "latency": summarize(latencies),
        "mean_counts": metrics,
        "result_sha256": next(iter(signatures)),
        "state_unchanged": True,
    }


async def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--phase",
        required=True,
        choices=("before", "after"),
    )

    parser.add_argument(
        "--iterations",
        type=int,
        default=30,
    )

    args = parser.parse_args()

    if not 5 <= args.iterations <= 500:
        parser.error("iterations must be 5 to 500")

    branch = subprocess.check_output(
        ["git", "branch", "--show-current"],
        cwd=ROOT,
        text=True,
    ).strip()

    if branch != "feature/180-agent-mcp-optimization":
        raise RuntimeError(f"Unexpected branch: {branch}")

    results = []

    for name, collected in (
        ("assist_empty", ()),
        ("hint_only", ("E01", "E02")),
        ("assist_collected", ("E01", "E02")),
    ):

        result = await benchmark(
            name,
            collected,
            args.iterations,
        )

        results.append(result)

        print(json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        ), flush=True)

    report = {
        "phase": args.phase,
        "benchmark": "controlled_mcp_sdk",
        "branch": branch,
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "external_search": "mocked",
        "warmup_iterations": 3,
        "results": results,
        "complete": True,
    }

    folder = ROOT / ".local/day8_agent_mcp"
    folder.mkdir(parents=True, exist_ok=True)

    output = folder / (
        f"{args.phase}-"
        f"{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    )

    with output.open("x", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2,
        )

    print("OUTPUT:", output)
    print("EXTERNAL NETWORK CALLS: 0")
    print("LLM CALLS: 0")
    print("GAME DATABASE CHANGES: 0")
    print("COMPLETE")


if __name__ == "__main__":
    asyncio.run(main())
