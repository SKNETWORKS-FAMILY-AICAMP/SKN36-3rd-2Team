"""Player-visible external detective MCP tools.

Python 3.13 / MCP SDK 2.x.
No LLM calls or game-state mutations.
"""

from collections.abc import Callable
from typing import Annotated, TypedDict

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field



class DetectiveProgressPayload(TypedDict):
    chapter: str
    shareableEvidenceCount: int
    protectedContentExcluded: bool
    transcriptsExcluded: bool
    guidance: str


class DetectiveEvidenceSummary(TypedDict):
    id: str
    title: str


class DetectiveEvidenceListPayload(TypedDict):
    items: list[DetectiveEvidenceSummary]


class DetectiveDocument(TypedDict):
    title: str
    body: str


class DetectiveRelation(TypedDict):
    id: str
    label: str


class DetectiveEvidenceDetailPayload(TypedDict):
    id: str
    title: str
    body: str
    documents: list[DetectiveDocument]
    relations: list[DetectiveRelation]


PROTECTED_EVIDENCE = frozenset({"E26", "E30"})


def create_detective_partner_mcp_server(
    load_context: Callable[[], dict],
) -> MCPServer:
    if not callable(load_context):
        raise TypeError("Authenticated context loader required")

    server = MCPServer("CASE-001 Detective Partner")

    readonly = ToolAnnotations(
        read_only_hint=True,
        open_world_hint=False,
    )

    def snapshot() -> dict:
        try:
            context = load_context()
        except Exception:
            raise RuntimeError(
                "Investigation context unavailable"
            ) from None

        if not isinstance(context, dict):
            raise RuntimeError("Invalid investigation context")

        return {
            "chapter": context["chapter"],
            "evidence": [
                item for item in context["evidence"]
                if item["id"] not in PROTECTED_EVIDENCE
            ],
        }

    @server.tool(
        annotations=readonly,
        structured_output=True,
    )
    def get_game_progress() -> DetectiveProgressPayload:
        """Return the current chapter and shareable evidence count."""
        data = snapshot()

        return {
            "chapter": data["chapter"],
            "shareableEvidenceCount": len(data["evidence"]),
            "protectedContentExcluded": True,
            "transcriptsExcluded": True,
            "guidance": (
                "Use collected evidence only. "
                "Distinguish facts from hypotheses. "
                "Do not invent clues or assume the culprit. "
                "Respond in Korean."
            ),
        }

    @server.tool(
        annotations=readonly,
        structured_output=True,
    )
    def list_collected_evidence() -> DetectiveEvidenceListPayload:
        """List only evidence available to this player."""
        data = snapshot()

        return {
            "items": [
                {
                    "id": item["id"],
                    "title": item["title"],
                }
                for item in data["evidence"]
            ],
        }

    @server.tool(
        annotations=readonly,
        structured_output=True,
    )
    def read_collected_evidence(
        evidence_id: Annotated[
            str,
            Field(pattern=r"^E(?:0[1-9]|[12][0-9]|30)$"),
        ],
    ) -> DetectiveEvidenceDetailPayload:
        """Read one acquired and shareable evidence item."""
        data = snapshot()

        for item in data["evidence"]:
            if item["id"] == evidence_id:
                return {
                    "id": item["id"],
                    "title": item["title"],
                    "body": item["body"],
                    "documents": item["documents"],
                    "relations": item["relations"],
                }

        raise PermissionError("Evidence unavailable")

    return server
