"""Player-authored hypotheses, separate from verified evidence."""

import re
from dataclasses import dataclass, field

from crimescene.chat import detective_grounding as grounding

MAX_HYPOTHESES = 8
MAX_STATEMENT_LENGTH = 120
MAX_QUESTIONS = 12


class HypothesisError(ValueError):
    pass


@dataclass
class InvestigationMemory:
    questions: list[str] = field(default_factory=list)
    hypotheses: list[dict] = field(default_factory=list)
    next_id: int = 1

    def remember_question(self, question: str):
        self.questions.append(question)
        self.questions = self.questions[-MAX_QUESTIONS:]

    def build_history(self, question: str) -> list[dict]:
        history = []

        requested = re.search(
            r"가설\s*(\d+)",
            question,
        )

        active = self.hypotheses

        selected = (
            next(
                (
                    item for item in active
                    if item["id"] == int(requested.group(1))
                ),
                None,
            )
            if requested
            else (active[-1] if active else None)
        )

        if requested and selected is None:
            raise HypothesisError(
                "등록된 가설을 찾을 수 없습니다."
            )

        if selected:
            history.append({
                "question": (
                    f"플레이어 가설 {selected['id']}"
                    f"(미검증): {selected['text']}"
                )
            })

        history.extend(
            {"question": item}
            for item in self.questions[-2:]
        )

        return history

    def apply_command(
        self,
        question: str,
        context: dict,
    ) -> str | None:
        """Explicit user commands only; never infer truth from them."""

        add = re.fullmatch(
            r"가설\s*:\s*(.*)",
            question,
            flags=re.DOTALL,
        )

        revise = re.fullmatch(
            r"가설\s+수정\s+(\d+)\s*:\s*(.*)",
            question,
            flags=re.DOTALL,
        )

        withdraw = re.fullmatch(
            r"가설\s+철회\s+(\d+)",
            question,
        )

        if not any((add, revise, withdraw)):
            if re.match(
                r"^가설\s+(수정|철회)\b",
                question,
            ):
                raise HypothesisError(
                    "가설 수정 또는 철회 형식을 확인해 주세요."
                )

            return None

        if withdraw:
            target = self.find(int(withdraw.group(1)))

            self.hypotheses.remove(target)

            return (
                f"가설 {target['id']}을 철회했습니다. "
                "다른 가능성도 함께 검토해 보시죠."
            )

        statement = (
            add.group(1)
            if add
            else revise.group(2)
        ).strip()

        if not 1 <= len(statement) <= MAX_STATEMENT_LENGTH:
            raise HypothesisError(
                "가설은 1~120자로 작성해 주세요."
            )

        available_ids = {
            item["id"]
            for item in context.get("evidence", [])
            if item["id"] not in grounding.PROTECTED_IDS
        }

        mentioned_ids = {
            item
            for item in grounding.extract_ids(statement)
            if item.startswith("E")
        }

        if not mentioned_ids.issubset(available_ids):
            raise HypothesisError(
                "현재 분석할 수 있는 증거를 기준으로 "
                "가설을 작성해 주세요."
            )

        if add:
            if len(self.hypotheses) >= MAX_HYPOTHESES:
                raise HypothesisError(
                    "가설은 최대 8개까지 등록할 수 있습니다."
                )

            target = {
                "id": self.next_id,
                "text": statement,
                "status": "unverified",
            }

            self.next_id += 1
            self.hypotheses.append(target)

            return (
                f"가설 {target['id']}을 등록했습니다. "
                "아직 확인된 사실은 아닙니다. "
                "이 가설을 뒷받침하거나 반박할 기록을 "
                "함께 찾아보시죠."
            )

        target = self.find(int(revise.group(1)))

        target["text"] = statement
        target["status"] = "unverified"

        return (
            f"가설 {target['id']}을 수정했습니다. "
            "수정한 가설도 추가 검증이 필요합니다."
        )

    def find(self, hypothesis_id: int) -> dict:
        for item in self.hypotheses:
            if item["id"] == hypothesis_id:
                return item

        raise HypothesisError(
            "등록된 가설을 찾을 수 없습니다."
        )
