from dataclasses import replace

import pytest

from crimescene.chat.expanded_personas import (
    build_expanded_personas,
)
from crimescene.chat.npc_social_style import SOCIAL_STYLES
from crimescene.chat.npc_emotional_state import EMOTION_OPENERS
from crimescene.chat.npc_natural_reply import (
    LEGACY_HEADER,
    EXPANDED_NEUTRAL_OPENERS,
)
from crimescene.chat.npc_source_speech import (
    IDENTITY_KEYS,
    SPEECH_VARIANTS,
    render_persona_speech,
)
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    AuthorizedMultisourceItem,
)

NPC_IDS = tuple(f"C{i:02d}" for i in range(1, 11))


@pytest.fixture(params=NPC_IDS)
def persona_case(request):
    npc = request.param

    key = min(
        (key for key in IDENTITY_KEYS if key[0] == npc),
        key=lambda key: (len(key[2]), key),
    )

    _, source, quote = key

    message = (
        f"{LEGACY_HEADER}\n"
        f"“{quote}” (근거: {source})"
    )

    item = AuthorizedMultisourceItem(
        kind="chunk",
        item_id="test-chunk",
        source_id=source,
        score=1.0,
        methods=("dense",),
        content=quote,
        truth_status="character_claim",
    )

    context = AuthorizedMultisourceContext(
        items=(item,),
        text=quote,
    )

    return npc, message, (source,), quote, context, SPEECH_VARIANTS[key]


@pytest.mark.parametrize("npc", NPC_IDS)
def test_character_specific_base_voice(npc):
    persona = build_expanded_personas()[npc]

    assert SOCIAL_STYLES[npc].speaking_style in persona.voice


def test_distinct_personas():
    personas = build_expanded_personas()

    assert len({p.voice for p in personas.values()}) == 10


def test_authorized_first_person(persona_case):
    npc, message, ids, quote, context, expected = persona_case

    result = render_persona_speech(
        message, ids, npc,
        context=context,
        verified_display=(
            f"{EXPANDED_NEUTRAL_OPENERS[npc]}\n“{quote}”"
        ),
    )

    assert result == expected


@pytest.mark.parametrize("mood_index", range(4))
def test_emotional_voice_preserved(persona_case, mood_index):
    npc, message, ids, quote, context, expected = persona_case
    opener = EMOTION_OPENERS[npc][mood_index]

    result = render_persona_speech(
        message, ids, npc,
        context=context,
        verified_display=f"{opener}\n“{quote}”",
    )

    assert result == f"{opener}\n{expected}"


def test_revoked_source_denied(persona_case):
    npc, message, ids, quote, _, _ = persona_case

    assert render_persona_speech(
        message, ids, npc,
        context=AuthorizedMultisourceContext(
            items=(),
            text="",
        ),
        verified_display=(
            f"{EXPANDED_NEUTRAL_OPENERS[npc]}\n“{quote}”"
        ),
    ) is None


def test_wrong_truth_status_denied(persona_case):
    npc, message, ids, quote, context, _ = persona_case

    context = replace(
        context,
        items=(
            replace(context.items[0], truth_status=None),
        ),
    )

    assert render_persona_speech(
        message, ids, npc,
        context=context,
        verified_display=(
            f"{EXPANDED_NEUTRAL_OPENERS[npc]}\n“{quote}”"
        ),
    ) is None
