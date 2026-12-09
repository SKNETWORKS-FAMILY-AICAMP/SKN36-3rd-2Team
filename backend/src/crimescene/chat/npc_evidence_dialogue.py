"""Issue #174 - presentation-only evidence dialogue context."""

import re
from dataclasses import dataclass
from types import MappingProxyType

from crimescene.chat.npc_emotional_state import (
    EMOTION_OPENERS,
    NPCEmotionalState,
    NPCMood,
    get_emotion_opener,
)
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
)
from crimescene.scenario.schemas.game_state import GameState


NPC_IDS = frozenset(f"C{i:02d}" for i in range(1, 11))
EVIDENCE_ID_PATTERN = re.compile(r"E(?:0[1-9]|[12][0-9]|30)")
PROTECTED_EVIDENCE = frozenset({"E26", "E30"})


@dataclass(frozen=True, slots=True, repr=False)
class EvidenceDialogueContext:
    """Server-owned presentation metadata, never an access grant."""

    session_id: str
    character_id: str
    evidence_id: str
    revision: int
    first_presentation: bool
    secondary_evidence_id: str | None = None
    comparison_only: bool = False
    restored_presentation: bool = False

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        if self.secondary_evidence_id is None:
            return (self.evidence_id,)

        return (self.evidence_id, self.secondary_evidence_id)

    def validate(
        self,
        state: GameState,
        character_id: str,
    ) -> None:

        if not isinstance(state, GameState):
            raise TypeError("GameState required")

        if (
            state.case_id != "CASE-001"
            or state.content_version != "case001_1120"
        ):
            raise PermissionError("Unsupported evidence context")

        if (
            not isinstance(self.character_id, str)
            or self.character_id not in NPC_IDS
            or self.character_id != character_id
            or character_id not in state.unlocked_characters
        ):
            raise PermissionError("Invalid evidence character")

        if (
            not isinstance(self.session_id, str)
            or self.session_id != state.session_id
        ):
            raise PermissionError("Evidence session mismatch")

        if (
            type(self.revision) is not int
            or self.revision < 0
            or self.revision != state.revision
        ):
            raise PermissionError("Evidence revision mismatch")

        if type(self.first_presentation) is not bool:
            raise TypeError("Invalid presentation status")

        if type(self.comparison_only) is not bool:
            raise TypeError("Invalid comparison status")

        if type(self.restored_presentation) is not bool:
            raise TypeError("Invalid restoration status")
        if self.restored_presentation and (
            not self.comparison_only
            or not set(self.evidence_ids).issubset(state.presented.get(character_id, ()))
        ):
            raise PermissionError("Restoration requires previous presentation")

        if self.comparison_only and self.first_presentation:
            raise PermissionError("Invalid comparison context")

        if (
            not isinstance(self.evidence_id, str)
            or EVIDENCE_ID_PATTERN.fullmatch(self.evidence_id) is None
            or self.evidence_id in PROTECTED_EVIDENCE
        ):
            raise PermissionError("Evidence unavailable")

        if state.outcome not in (None, "ONGOING"):
            raise PermissionError("Game unavailable")

        evidence = state.evidence.get(self.evidence_id)

        if evidence is None or evidence.stage not in {
            "found", "resolved"
        }:
            raise PermissionError("Evidence not collected")

        if (
            not self.comparison_only
            and self.evidence_id not in state.presented.get(
                character_id, []
            )
        ):
            raise PermissionError("Evidence not presented")

        secondary = self.secondary_evidence_id

        if secondary is not None:
            if (
                not isinstance(secondary, str)
                or EVIDENCE_ID_PATTERN.fullmatch(secondary) is None
                or secondary in PROTECTED_EVIDENCE
                or secondary == self.evidence_id
            ):
                raise PermissionError("Invalid secondary evidence")

            item = state.evidence.get(secondary)

            if (
                item is None
                or item.stage not in {"found", "resolved"}
                or (
                    not self.comparison_only
                    and secondary not in state.presented.get(
                        character_id, []
                    )
                )
            ):
                raise PermissionError("Secondary evidence unavailable")


def build_evidence_dialogue_context(
    *,
    before: GameState,
    after: GameState,
    character_id: str,
    evidence_id: str,
    presentation_created: bool,
    secondary_evidence_id: str | None = None,
) -> EvidenceDialogueContext:
    """Build only after the existing presentation service succeeds."""

    if not isinstance(before, GameState):
        raise TypeError("Previous GameState required")

    if not isinstance(after, GameState):
        raise TypeError("Updated GameState required")

    if type(presentation_created) is not bool:
        raise TypeError("Invalid presentation status")

    if (
        before.session_id != after.session_id
        or before.case_id != after.case_id
        or before.content_version != after.content_version
        or after.revision < before.revision
    ):
        raise PermissionError("Invalid presentation transition")

    context = EvidenceDialogueContext(
        session_id=after.session_id,
        character_id=character_id,
        evidence_id=evidence_id,
        revision=after.revision,
        first_presentation=presentation_created,
        secondary_evidence_id=secondary_evidence_id,
    )

    context.validate(after, character_id)

    previously_presented = all(
        eid in before.presented.get(character_id, [])
        for eid in context.evidence_ids
    )

    if presentation_created != (not previously_presented):
        raise PermissionError("Presentation status mismatch")

    if presentation_created and after.revision <= before.revision:
        raise PermissionError("Invalid presentation revision")

    previous_evidence = before.evidence.get(evidence_id)

    if (
        previous_evidence is None
        or previous_evidence.stage not in {"found", "resolved"}
        or character_id not in before.unlocked_characters
    ):
        raise PermissionError("Invalid previous evidence state")

    for eid in context.evidence_ids:
        item = before.evidence.get(eid)

        if item is None or item.stage not in {"found", "resolved"}:
            raise PermissionError("Invalid previous evidence state")

    return context


def build_evidence_dialogue_prompt(
    evidence: EvidenceDialogueContext,
    context: AuthorizedMultisourceContext,
) -> str:

    if not isinstance(evidence, EvidenceDialogueContext):
        raise TypeError("EvidenceDialogueContext required")

    if not isinstance(context, AuthorizedMultisourceContext):
        raise TypeError("AuthorizedMultisourceContext required")

    if (
        evidence.comparison_only
        and evidence.secondary_evidence_id is None
    ):
        return (
            "[READ ONLY EVIDENCE DISCUSSION]\n"
            "Explain relevant facts from the shared public document.\n"
            "Distinguish document facts from personal knowledge.\n"
            "Use only currently authorized sources.\n"
            "플레이어가 보여 준 문서는 NPC도 함께 읽을 수 있다.\n"
            "직접 경험하지 않은 사실도 문서의 기록으로 설명할 수 있다.\n"
            "개인적 기억이 없다는 이유로 공개 문서 설명을 거절하지 않는다.\n"
            "일정을 아느냐는 질문에는 관련된 기록부터 설명한다.\n"
            "예정된 일정과 실제 발생한 행동을 구분한다.\n"
            "확인할 수 없는 부분만 모른다고 답한다.\n"
            "Do not infer guilt, confession or hidden facts.\n"
            "Answer supported parts without inventing missing facts."
        )

    if evidence.comparison_only:
        available = {
            item.item_id
            for item in context.items
            if item.kind == "evidence"
            and item.source_id == item.item_id
            and item.item_id in evidence.evidence_ids
        }

        return "\n".join((
            "[READ ONLY EVIDENCE COMPARISON]",
            *(
                f"{eid}: "
                + (
                    "직접 승인 근거 있음"
                    if eid in available
                    else "직접 승인 근거 없음"
                )
                for eid in evidence.evidence_ids
            ),
            "두 자료의 승인된 사실을 각각 검토한다.",
            "직접 근거가 없으면 관련 승인 진술만 사용한다.",
            "한쪽만 설명할 수 있으면 해당 부분만 답한다.",
            "관계가 입증되지 않으면 단정하지 않는다.",
            "비교는 제시, 자백 또는 공개 권한이 아니다.",
            "질문에 관련된 승인 원문만 인용한다.",
        ))

    status = (
        "최초 제시"
        if evidence.first_presentation
        else "동일 증거 재제시"
    )

    direct_evidence_available = any(
        item.kind == "evidence"
        and item.item_id == evidence.evidence_id
        and item.source_id == evidence.evidence_id
        for item in context.items
    )

    guidance = (
        "현재 승인 근거에 제시된 증거의 직접 근거가 있다. "
        "질문과 관련된 경우 해당 근거를 우선 검토한다."
        if direct_evidence_available
        else
        "현재 승인 근거에서 직접 증거 항목이 확인되지 않았다. "
        "증거와 다른 진술의 관계를 임의로 추론하지 않는다."
    )

    pair_guidance = ()

    if evidence.secondary_evidence_id is not None:
        available = {
            item.item_id
            for item in context.items
            if item.kind == "evidence"
            and item.source_id == item.item_id
            and item.item_id in evidence.evidence_ids
        }

        pair_guidance = (
            "두 증거가 동시에 제시되었다.",
            *(
                f"{eid}: "
                + (
                    "직접 승인 근거 있음"
                    if eid in available
                    else "직접 승인 근거 없음"
                )
                for eid in evidence.evidence_ids
            ),
            "두 증거를 각각 검토하고 관련성이 확인된 경우에만 비교한다.",
            "공통 관계가 입증되지 않아도 각 증거에서 질문에 답할 수 있는 사실은 각각 설명한다.",
            "한쪽 근거만 있으면 그쪽에 한정해 답하고 다른 쪽과의 관계는 단정하지 않는다.",
            "근거가 부족한 증거의 내용이나 관계를 추정하지 않는다.",
        )

    return "\n".join((
        "[NPC EVIDENCE DIALOGUE]",
        *pair_guidance,
        f"제시 상황: {status}",
        guidance,
        "Explain relevant facts from currently authorized sources.",
        "Distinguish document facts from personal experience.",
        "Answer supported parts even if other facts are unavailable.",
        "공개 자료는 NPC 개인의 사전 지식이 없어도 설명할 수 있다.",
        "자료에 기록된 예정 사항과 실제 경험을 구분한다.",
        "질문에 관련된 공개 사실부터 자연스럽게 답한다.",
        "이전 진술은 현재 승인 원문으로 재검증된 기록만 참고한다.",
        "증거 제시만으로 자백, 거짓말, 모순 또는 유죄를 추정하지 않는다.",
        "증거 제시 이력은 새로운 정보 공개 권한이 아니다.",
        "질문에 직접 관련된 현재 승인 원문 중 실제 사건 사실을 담은 본문 구절만 인용한다.",
        "지식카드 제목, 내부 분류명, 출처 헤더는 답변 구절로 선택하지 않는다.",
        "실제 문서의 제목과 내부 지식카드 제목은 구분한다.",
        "관련 근거가 없다면 기존 빈 quotes 배열을 반환한다.",
    ))


REPEATED_EVIDENCE_OPENERS = MappingProxyType({
    "C01": "앞서 보여주신 자료군요. 다시 확인하겠습니다.",
    "C02": "이미 제시하신 자료군요. 확인하죠.",
    "C03": "아, 앞서 보여주신 자료네요.",
    "C04": "다시 보여주시는군요.",
    "C05": "앞서 제시하신 자료를 다시 확인하겠습니다.",
    "C06": "전에 보여주셨던 자료군요.",
    "C07": "아, 아까 그 자료군요.",
    "C08": "앞서 보여주셨던 자료네요.",
    "C09": "이전에 제시하신 자료군요.",
    "C10": "다시 그 자료군요. 확인하죠.",
})

FIRST_PREFIX = "제시하신 자료군요."
REPEAT_PREFIX = "앞서 제시하신 자료군요."


def get_evidence_dialogue_opener(
    evidence: EvidenceDialogueContext,
    emotion: NPCEmotionalState | None = None,
) -> str | None:

    if not isinstance(evidence, EvidenceDialogueContext):
        raise TypeError("Invalid evidence context")

    if evidence.character_id not in NPC_IDS:
        raise ValueError("Unknown NPC")

    if evidence.comparison_only:
        return None

    if emotion is not None:
        if not isinstance(emotion, NPCEmotionalState):
            raise TypeError("Invalid emotional state")

        if emotion.character_id != evidence.character_id:
            raise ValueError("Emotional context mismatch")

        if emotion.mood in {NPCMood.GUARDED, NPCMood.TENSE}:
            prefix = (
                FIRST_PREFIX
                if evidence.first_presentation
                else REPEAT_PREFIX
            )

            return f"{prefix} {get_emotion_opener(emotion)}"

    if evidence.first_presentation:
        # Keep the existing first-presentation opener.
        return None

    return REPEATED_EVIDENCE_OPENERS[evidence.character_id]


def allowed_evidence_dialogue_openers(
    character_id: str,
) -> tuple[str, ...]:

    if character_id not in NPC_IDS:
        raise ValueError("Unknown NPC")

    return (
        REPEATED_EVIDENCE_OPENERS[character_id],
        *(
            f"{prefix} {opener}"
            for prefix in (FIRST_PREFIX, REPEAT_PREFIX)
            for opener in EMOTION_OPENERS[character_id][2:]
        ),
    )
