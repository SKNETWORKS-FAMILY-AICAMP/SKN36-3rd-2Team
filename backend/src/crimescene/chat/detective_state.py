"""Player-visible investigation conversation state."""

from dataclasses import dataclass
import re


@dataclass(frozen=True, slots=True)
class Interview:
    character_id: str
    character_name: str
    question: str
    answer: str
    revision: int
    has_grounded_source: bool


@dataclass(frozen=True, slots=True)
class ConversationState:
    interviews: tuple[Interview, ...]

    @classmethod
    def from_context(cls, context: dict):
        if context.get("transcriptsExcluded"):
            return cls(())

        interviews = []

        for npc in context.get("testimonies", []):
            character_id = npc["characterId"]

            character_name = (
                npc.get("characterName") or character_id
            )

            for message in npc.get("messages", []):
                revision = message.get("revision")
                answer = message.get("answer", "")

                if (
                    type(revision) is not int
                    or not answer.strip()
                ):
                    continue

                interviews.append(Interview(
                    character_id=character_id,
                    character_name=character_name,
                    question=message.get("question", ""),
                    answer=answer,
                    revision=revision,
                    has_grounded_source=bool(
                        message.get("hasGroundedSource")
                    ),
                ))

        return cls(tuple(interviews))

    def mentioned_characters(self, text: str) -> set[str]:
        result = set()

        for interview in self.interviews:
            cid = interview.character_id
            name = interview.character_name

            if re.search(
                rf"(?<![A-Z0-9]){re.escape(cid)}(?![A-Z0-9])",
                text.upper(),
            ):
                result.add(cid)

            elif name != cid and name in text:
                result.add(cid)

        return result

    def latest(
        self,
        character_id: str | None = None,
    ) -> Interview | None:

        candidates = [
            item for item in self.interviews
            if character_id is None
            or item.character_id == character_id
        ]

        if not candidates:
            return None

        revision = max(
            item.revision for item in candidates
        )

        newest = [
            item for item in candidates
            if item.revision == revision
        ]

        # Ambiguous ordering must not be guessed.
        return newest[0] if len(newest) == 1 else None

    def resolve(
        self,
        question: str,
        history: list[dict],
    ) -> Interview | None:

        mentioned = self.mentioned_characters(question)

        if len(mentioned) > 1:
            return None

        if mentioned:
            return self.latest(next(iter(mentioned)))

        if re.search(
            r"방금|최근|마지막",
            question,
        ):
            return self.latest()

        # Inherit only from the immediately preceding
        # conversation turn, not arbitrary old mentions.
        if history and re.search(
            r"그\s*(?:진술|답변|사람)|"
            r"그러면|그럼|이어서",
            question,
        ):
            previous = history[-1].get("question", "")

            if previous.startswith("플레이어 가설 "):
                return None

            mentioned = self.mentioned_characters(previous)

            if len(mentioned) == 1:
                return self.latest(next(iter(mentioned)))

        return None
