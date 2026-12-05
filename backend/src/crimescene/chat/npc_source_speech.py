"""Issue #256 - exact source-bound NPC natural speech."""

import os
import re

from types import MappingProxyType

from crimescene.chat.expanded_personas import NAMES
from crimescene.chat.npc_verified_quotes import (
    parse_canonical_quotes,
)

# Curated candidates derived from previously authorized quotes.
# Story review is required before production activation.

SPEECH_VARIANTS = MappingProxyType({('C01', 'K-C01-01', '재단 이사장이다. 후원 재단 이사장이자 옛 교사로 동창회에 왔다.'): '저는 후원 재단 이사장입니다. 예전에는 교사였고, 이번 동창회에 '
                                                              '참석했지요.',
 ('C02', 'K-C02-01', '재단 자산운용 책임자다.'): '재단의 자산운용을 책임지고 있습니다.',
 ('C02', 'K-C02-03', '재단 쪽 거래 창구로 신기범이 속한 투자회사와 업무상 연락했다.'): '재단 쪽 거래 창구로서 신기범 씨가 속한 투자회사와 업무상 '
                                                             '연락했습니다.',
 ('C03', 'K-C03-01', '부동산·시설 운영 회사 후계자다.'): '저는 부동산하고 시설 운영 쪽 회사의 후계자입니다.',
 ('C03', 'K-C03-01', '부동산·시설 운영 회사 후계자다. 동창으로서 자기 회사로 동창회 시설을 협찬했고 시설 점검을 맡았다.'): '저는 부동산하고 시설 운영 '
                                                                                  '쪽 회사의 후계자입니다. '
                                                                                  '동창으로서 저희 회사가 행사 '
                                                                                  '시설을 협찬했고, 시설 '
                                                                                  '점검도 제가 맡았습니다.',
 ('C04', 'K-C04-01', '사이버보안 회사 공동창업자다.'): '사이버보안 회사의 공동창업자입니다.',
 ('C05', 'K-C05-01', '의사(전공의)이고 동창으로 참석했다.'): '저는 의사입니다. 전공의이고, 이번에는 동창으로 참석했습니다.',
 ('C05', 'K-C05-02', '19:02~19:12 신기범이 부탁해 2층 사무실에서 컨디션을 확인했다. 병명이나 이상은 없었다.'): '19:02~19:12에 신기범 '
                                                                                '씨의 부탁으로 2층 사무실에서 '
                                                                                '컨디션을 확인했습니다. 병명이나 '
                                                                                '이상은 없었습니다.',
 ('C05', 'K-C05-03', '그 뒤로 신기범을 보지 못했다.'): '그 뒤로 신기범 씨를 보지 못했습니다.',
 ('C06', 'K-C06-01', '상하이 투자회사 전략 담당이고 동창으로 참석했다.'): '상하이에 있는 투자회사에서 전략을 담당하고 있습니다. 동창으로 참석했고요.',
 ('C07', 'K-C07-01', '물류·전시 회사 후계자이고 동창으로 참석했다.'): '저는 물류하고 전시 쪽 회사의 후계자예요. 이번에는 동창으로 참석했고요.',
 ('C07', 'K-C07-02', '자기 물류 회사가 신기범에게 소포를 운송했다. 내용물은 모르고 오래된 학교 자료라고만 들었다.'): '저희 물류 회사에서 신기범 씨에게 '
                                                                              '소포를 운송했어요. 내용물은 '
                                                                              '모르고, 오래된 학교 자료라고만 '
                                                                              '들었습니다.',
 ('C08', 'K-C08-01', '교육 컨설팅 회사 대표이고 옛 교사로 초청받았다.'): '지금은 교육 컨설팅 회사 대표입니다. 예전 교사 자격으로 초청받았죠.',
 ('C09', 'K-C09-01', '미디어 그룹 후계자이자 제작자다.'): '저는 미디어 그룹의 후계자이자 제작자입니다.',
 ('C10', 'K-C10-01', '데이터 감사 스타트업 대표이고 동창으로 참석했다.'): '데이터 감사 스타트업 대표입니다. 이번에는 동창으로 참석했죠.'})

IDENTITY_KEYS = frozenset([('C01', 'K-C01-01', '재단 이사장이다. 후원 재단 이사장이자 옛 교사로 동창회에 왔다.'),
 ('C02', 'K-C02-01', '재단 자산운용 책임자다.'),
 ('C03', 'K-C03-01', '부동산·시설 운영 회사 후계자다.'),
 ('C03', 'K-C03-01', '부동산·시설 운영 회사 후계자다. 동창으로서 자기 회사로 동창회 시설을 협찬했고 시설 점검을 맡았다.'),
 ('C04', 'K-C04-01', '사이버보안 회사 공동창업자다.'),
 ('C05', 'K-C05-01', '의사(전공의)이고 동창으로 참석했다.'),
 ('C06', 'K-C06-01', '상하이 투자회사 전략 담당이고 동창으로 참석했다.'),
 ('C07', 'K-C07-01', '물류·전시 회사 후계자이고 동창으로 참석했다.'),
 ('C08', 'K-C08-01', '교육 컨설팅 회사 대표이고 옛 교사로 초청받았다.'),
 ('C09', 'K-C09-01', '미디어 그룹 후계자이자 제작자다.'),
 ('C10', 'K-C10-01', '데이터 감사 스타트업 대표이고 동창으로 참석했다.')])


NAME_REQUEST_PATTERN = re.compile(
    r"(?:(?:안녕하세요|안녕하십니까)[,.! ]+)?"
    r"(?:이름|성함)(?:이랑|하고|과|와)\s*"
    r"(?:직업|하시는\s*일|(?:여기서\s*)?맡은\s*일)"
    r"(?:을|이)?\s*"
    r"(?:좀\s*)?"
    r"(?:알려\s*줄래요|알려\s*주세요|"
    r"말해\s*주세요|뭔가요|무엇인가요)"
    r"[.!?~]*"
)


def source_speech_enabled() -> bool:
    return os.getenv(
        "CRIMESCENE_ENABLE_NATURAL_SPEECH",
        "false",
    ).lower() in {"true", "1", "yes"}


def name_requested(question: str) -> bool:
    return (
        isinstance(question, str)
        and NAME_REQUEST_PATTERN.fullmatch(
            question.strip()
        ) is not None
    )


def render_source_speech(
    message: str,
    source_ids,
    character_id: str,
    *,
    include_name: bool = False,
    allow_mixed: bool = False,
) -> str | None:
    """Render only exact, server-owned source mappings."""

    if (
        not isinstance(message, str)
        or not isinstance(source_ids, (tuple, list))
        or not source_ids
        or character_id not in NAMES
        or type(include_name) is not bool
    ):
        return None

    if type(allow_mixed) is not bool:
        return None

    quotes = parse_canonical_quotes(message, source_ids)

    if quotes is None:
        return None

    rendered = []
    identity_present = False
    mapped = 0

    for item in quotes:
        key = (
            character_id,
            item.source_id,
            item.quote,
        )

        speech = SPEECH_VARIANTS.get(key)

        if speech is None:
            if not allow_mixed:
                return None

            rendered.append(f"“{item.quote}”")
            continue

        rendered.append(speech)
        mapped += 1

        if key in IDENTITY_KEYS:
            identity_present = True

    if mapped == 0:
        return None

    body = " ".join(rendered)

    if include_name and identity_present:
        body = f"{NAMES[character_id]}입니다. {body}"

    return body


def source_speech_candidates(
    message: str,
    source_ids,
    character_id: str,
) -> frozenset[str]:

    candidates = {
        render_source_speech(
            message,
            source_ids,
            character_id,
            include_name=include_name,
            allow_mixed=allow_mixed,
        )
        for include_name in (False, True)
        for allow_mixed in (False, True)
    }

    return frozenset(
        item for item in candidates
        if item is not None
    )


def select_identity_quote(
    context,
    character_id: str,
) -> tuple[str, str] | None:
    """Select a curated identity quote from current authorized RAG."""

    from crimescene.retriever.authorized_multisource_context import (
        AuthorizedMultisourceContext,
    )

    if (
        not isinstance(context, AuthorizedMultisourceContext)
        or character_id not in NAMES
    ):
        return None

    matches = set()

    for npc, source, quote in IDENTITY_KEYS:
        if npc != character_id:
            continue

        if any(
            item.kind == "chunk"
            and item.source_id == source
            and item.truth_status in {
                "character_claim",
                "known_to_character",
            }
            and quote in item.content
            for item in context.items
        ):
            matches.add((source, quote))

    if not matches:
        return None

    # Prefer the shortest approved introduction.
    # Do not append unnecessary investigation details.
    return min(
        matches,
        key=lambda item: (
            len(item[1]),
            item[0],
            item[1],
        ),
    )


def render_persona_speech(
    message: str,
    source_ids,
    character_id: str,
    *,
    context,
    verified_display: str,
    include_name: bool = False,
) -> str | None:
    """Render persona speech without granting new knowledge."""

    from crimescene.chat.npc_natural_reply import (
        EXPANDED_NEUTRAL_OPENERS,
    )
    from crimescene.chat.npc_history_display import (
        is_valid_stored_display,
    )
    from crimescene.retriever.authorized_multisource_context import (
        AuthorizedMultisourceContext,
    )

    if not isinstance(context, AuthorizedMultisourceContext):
        return None

    if character_id not in NAMES:
        return None

    if type(include_name) is not bool:
        return None

    quotes = parse_canonical_quotes(message, source_ids)

    if quotes is None:
        return None

    if not is_valid_stored_display(
        message,
        source_ids,
        character_id,
        verified_display,
    ):
        return None

    for item in quotes:
        matching = [
            candidate
            for candidate in context.items
            if candidate.source_id == item.source_id
            and item.quote in candidate.content
        ]

        if not matching:
            return None

        key = (
            character_id,
            item.source_id,
            item.quote,
        )

        if key in SPEECH_VARIANTS:
            # First-person transformation requires own NPC knowledge.
            if not re.fullmatch(
                rf"K-{character_id}-[0-9]{{2}}",
                item.source_id,
            ):
                return None

            if not all(
                candidate.kind == "chunk"
                and candidate.truth_status in {
                    "character_claim",
                    "known_to_character",
                }
                for candidate in matching
            ):
                return None

    speech = render_source_speech(
        message,
        source_ids,
        character_id,
        include_name=include_name,
        allow_mixed=True,
    )

    if speech is None:
        return None

    opener = verified_display.splitlines()[0]

    if (
        not opener.startswith("“")
        and opener != EXPANDED_NEUTRAL_OPENERS[character_id]
    ):
        speech = opener + "\n" + speech

    if not is_valid_stored_display(
        message, source_ids, character_id, speech
    ):
        return None

    return speech
