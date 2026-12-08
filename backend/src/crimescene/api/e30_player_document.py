"""Player-safe projection of an independently approved SC-0405 scene."""
import re

_TESTIMONY = re.compile(
    r"^[ \t]*(?:\*\*)?백서윤[ \t]*\(서면 진술\)[ \t]*:(?:\*\*)?[ \t]*[“\"](?P<quote>[^”\"\r\n]+)[”\"][ \t]*$",
    re.MULTILINE,
)


def project_e30_player_document(scene_text: str) -> tuple[str, str]:
    """Extract exactly one approved speaker quotation; never return raw script."""
    if not isinstance(scene_text, str) or len(scene_text.encode("utf-8")) > 65536:
        raise ValueError("Invalid protected scene")
    matches = list(_TESTIMONY.finditer(scene_text))
    if len(matches) != 1:
        raise ValueError("Unrecognized protected statement format")
    quote = matches[0].group("quote").strip()
    if not quote or any(token in quote for token in ("트리거:", "결과:", "**", "수사관:", "서미란:")):
        raise ValueError("Invalid protected statement")
    return "백서윤 본인 동의 최종 진술", quote
