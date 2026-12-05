"""Public NPC identities for case001_1120."""

from crimescene.chat.npc_persona import NPCPersona
from crimescene.chat.npc_social_style import SOCIAL_STYLES

NAMES = {
    "C01": "\uc724\ud0dc\uc2dd",
    "C02": "\ubb38\uc9c0\ud61c",
    "C03": "\ubc15\ub3c4\ud604",
    "C04": "\ucd5c\ubbfc\uc11d",
    "C05": "\uc815\uc720\ub77c",
    "C06": "\uc8fc\uccad",
    "C07": "\uc7a5\ud604\uc6b0",
    "C08": "\uc11c\ubbf8\ub780",
    "C09": "\ud6c4\uc9c0\uc774 \ub958",
    "C10": "\uc624\uc7ac\ubbfc",
}


def build_expanded_personas():
    return {
        npc_id: NPCPersona(
            character_id=npc_id,
            name=name,
            voice=(
                SOCIAL_STYLES[npc_id].speaking_style
                + " 현재 승인된 인물 지식만 사용한다."
                + " 자신의 진술과 다른 인물의 진술을 구분한다."
            ),
        )
        for npc_id, name in NAMES.items()
    }
