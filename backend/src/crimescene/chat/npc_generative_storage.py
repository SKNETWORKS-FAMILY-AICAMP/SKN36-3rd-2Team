"""Signed persistence for verified generative NPC dialogue."""

import hashlib
import hmac
import json
import os
import re

from crimescene.chat.npc_verified_quotes import (
    is_renderable_quote,
    parse_canonical_quotes,
)
from crimescene.retriever.npc_output_guard import (
    _reject_duplicate_json_keys,
)

PREFIX = "NPCGEN1:"
KEY_ENV = "CRIMESCENE_NPC_DISPLAY_SIGNING_KEY"


def generative_enabled(session_id: str) -> bool:
    enabled = os.getenv(
        "CRIMESCENE_ENABLE_GENERATIVE_NPC",
        "false",
    ).strip().lower() in {"1", "true", "yes"}

    canary_session = os.getenv(
        "CRIMESCENE_GENERATIVE_NPC_TEST_SESSION",
        "",
    ).strip()

    return enabled and (
        not canary_session
        or session_id == canary_session
    )


def _key() -> bytes | None:
    value = os.getenv(KEY_ENV, "")

    if re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        return None

    return bytes.fromhex(value)


def signing_key_configured() -> bool:
    return _key() is not None


def is_signed_display(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def _valid_binding(binding) -> bool:
    return (
        isinstance(binding, tuple)
        and len(binding) == 3
        and isinstance(binding[0], str)
        and bool(binding[0])
        and type(binding[1]) is int
        and binding[1] >= 0
        and isinstance(binding[2], str)
        and bool(binding[2].strip())
    )


def _signature(
    key,
    message,
    source_ids,
    character_id,
    text,
    binding,
):
    # Bind the verified display to its exact session and turn.
    payload = json.dumps(
        [
            "CASE001-NPC-DISPLAY-V1",
            *binding,
            character_id,
            message,
            list(source_ids),
            text,
        ],
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("utf-8")

    return hmac.new(
        key,
        payload,
        hashlib.sha256,
    ).hexdigest()


def pack_verified_display(
    verified,
    *,
    character_id: str,
    binding: tuple[str, int, str],
) -> str:

    from crimescene.chat.npc_generative_validator import (
        VerifiedSynthesis,
        _safe_display,
    )

    if not isinstance(verified, VerifiedSynthesis):
        raise TypeError("Verified synthesis required")

    key = _key()

    if key is None:
        raise RuntimeError("NPC signing key unavailable")

    if not _valid_binding(binding):
        raise ValueError("Invalid dialogue binding")

    reply = verified.canonical_reply
    text = verified.display_text

    if (
        not reply.grounded
        or not parse_canonical_quotes(
            reply.text,
            reply.source_ids,
        )
        or not 1 <= len(text) <= 1202
        or not is_renderable_quote(text)
        or not _safe_display(text)
    ):
        raise ValueError("Invalid verified synthesis")

    signature = _signature(
        key,
        reply.text,
        reply.source_ids,
        character_id,
        text,
        binding,
    )

    return PREFIX + json.dumps(
        {
            "text": text,
            "signature": signature,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def read_signed_display(
    message,
    source_ids,
    character_id,
    stored_display,
    *,
    binding=None,
) -> str | None:

    key = _key()

    if (
        key is None
        or not _valid_binding(binding)
        or not is_signed_display(stored_display)
        or len(stored_display) > 12000
        or not parse_canonical_quotes(message, source_ids)
    ):
        return None

    try:
        data = json.loads(
            stored_display[len(PREFIX):],
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except (ValueError, TypeError, RecursionError):
        return None

    if (
        not isinstance(data, dict)
        or set(data) != {"text", "signature"}
    ):
        return None

    text = data["text"]
    signature = data["signature"]

    if (
        not isinstance(text, str)
        or not 1 <= len(text) <= 1202
        or not is_renderable_quote(text)
        or not isinstance(signature, str)
        or re.fullmatch(r"[0-9a-f]{64}", signature) is None
    ):
        return None

    expected = _signature(
        key,
        message,
        source_ids,
        character_id,
        text,
        binding,
    )

    if not hmac.compare_digest(expected, signature):
        return None

    return text
