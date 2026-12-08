"""Release-bound configuration for optional story events."""

import hashlib
import re
from dataclasses import replace
from pathlib import Path

from crimescene.api.story_event_delivery_gate import (
    story_event_payload_sha256,
)
from crimescene.api.story_event_image_service import (
    SUPPORTED_STORIES,
    resolve_story_event_image,
)
from crimescene.scenario.loaders.story_event_bindings_loader import (
    load_story_event_bindings,
)
from crimescene.scenario.loaders.story_event_conditions_loader import (
    load_story_event_conditions,
)


def configure_optional_story_events(*, app, manifest, release_root):
    # Existing releases remain compatible.
    if "approved_story_events" not in manifest:
        return 0

    contract = manifest["approved_story_events"]

    if not isinstance(contract, dict) or set(contract) != {
        "bindings_sha256",
        "conditions_sha256",
        "payload_sha256",
        "image_sha256",
    }:
        raise PermissionError("Invalid story release contract")

    root = Path(release_root)

    bindings_path = root / "story_event_bindings.json"
    conditions_path = root / "story_event_conditions.json"

    for path, field in (
        (bindings_path, "bindings_sha256"),
        (conditions_path, "conditions_sha256"),
    ):
        actual = hashlib.sha256(path.read_bytes()).hexdigest()

        if actual != contract[field]:
            raise PermissionError("Story configuration hash mismatch")

    bindings = load_story_event_bindings(bindings_path)

    conditions = load_story_event_conditions(
        conditions_path,
        bindings=bindings,
    )

    hashes = contract["payload_sha256"]

    if not isinstance(hashes, dict) or set(hashes) != set(bindings):
        raise PermissionError("Story payload coverage mismatch")

    image_hashes = contract["image_sha256"]

    if (
        not isinstance(image_hashes, dict)
        or set(image_hashes) != set(bindings)
        or any(
            not isinstance(value, str)
            or not re.fullmatch(r"[a-f0-9]{64}", value)
            for value in image_hashes.values()
        )
    ):
        raise PermissionError("Story image coverage mismatch")

    published = set(manifest["approved_evidence"])

    existing_bindings = dict(
        getattr(app.state, "story_event_bindings", None) or {}
    )
    existing_conditions = dict(
        getattr(app.state, "story_event_conditions", None) or {}
    )

    existing_ids = {
        item.source_story_id
        for item in existing_bindings.values()
    }

    if set(bindings) & set(existing_bindings):
        raise PermissionError("Duplicate story event key")

    if set(conditions) & (set(existing_conditions) | existing_ids):
        raise PermissionError("Duplicate story source ID")

    if len(bindings) + len(existing_bindings) > 100:
        raise ValueError("Story event capacity exceeded")

    django = app.state.django_content_client

    inference_rules = getattr(
        app.state, "approved_inference_rules", ()
    )

    verified = {}

    for key, binding in bindings.items():
        sid = binding.source_story_id
        rule = conditions[sid]

        if (
            sid not in SUPPORTED_STORIES
            or key[-3:] != sid[-3:]
        ):
            raise PermissionError(f"Unsupported story: {sid}")

        required = rule.all_evidence | rule.any_evidence

        if not required.issubset(published):
            raise PermissionError(f"Unpublished evidence: {sid}")

        if required & {"E07", "E26", "E30"}:
            raise PermissionError(f"Protected evidence: {sid}")

        # Combined stories must match an approved inference route.
        if rule.required_flags:
            if len(rule.required_flags) != 1:
                raise PermissionError(f"Invalid story flags: {sid}")

            combinations = (
                [
                    rule.all_evidence | {eid}
                    for eid in rule.any_evidence
                ]
                if rule.any_evidence
                else [rule.all_evidence]
            )

            for evidence_ids in combinations:
                if not any(
                    item.chapter == binding.chapter
                    and item.inference_id in rule.required_flags
                    and item.evidence_ids == evidence_ids
                    for item in inference_rules
                ):
                    raise PermissionError(
                        f"Unapproved inference route: {sid}"
                    )

        approved = django.get_approved_story_event(
            "CASE-001",
            key,
        )

        if (
            approved.event_key != key
            or approved.chapter != binding.chapter
            or set(approved.required_evidence_ids)
                != set(rule.all_evidence)
            or story_event_payload_sha256(approved) != hashes[key]
        ):
            raise PermissionError(f"Story payload mismatch: {sid}")

        verified[key] = replace(
            binding,
            payload_sha256=hashes[key],
            image_sha256=image_hashes[key],
        )

    # Verify every approved image before activating the release.
    for key, binding in verified.items():
        if resolve_story_event_image(binding) is None:
            raise PermissionError(f"Story image mismatch: {key}")

    # Register only after every contract has been verified.
    app.state.story_event_bindings = {
        **existing_bindings,
        **verified,
    }

    app.state.story_event_conditions = {
        **existing_conditions,
        **conditions,
    }

    print("APPROVED OPTIONAL STORY EVENTS:", len(verified))

    return len(verified)
