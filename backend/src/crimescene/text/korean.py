"""Small Korean postposition helpers shared by player-facing copy."""


def has_final_consonant(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    codepoint = ord(text[-1])
    if 0xAC00 <= codepoint <= 0xD7A3:
        return (codepoint - 0xAC00) % 28 != 0
    return False


def with_particle(value: str, pair: str) -> str:
    """Attach one of ``은/는``, ``이/가``, ``을/를`` or ``와/과``."""

    if "/" not in pair:
        raise ValueError("particle pair must contain '/'")
    first, second = pair.split("/", 1)
    return f"{value}{first if has_final_consonant(value) else second}"
