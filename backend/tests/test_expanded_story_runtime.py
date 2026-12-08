import hashlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

import crimescene.api.expanded_story_runtime as runtime

from crimescene.api.django_content_client import ApprovedStoryEvent
from crimescene.api.story_event_conditions import StoryEventConditions
from crimescene.api.story_event_delivery_gate import (
    StoryEventBinding,
    story_event_payload_sha256,
)
from crimescene.scenario.investigation_progress import InferenceRule


@pytest.fixture
def setup(tmp_path, monkeypatch):
    key = "EVT-CH03-023"
    sid = "STORY_023"

    binding = StoryEventBinding(
        source_story_id=sid,
        event_key=key,
        chapter="CH03",
    )

    condition = StoryEventConditions(
        story_id=sid,
        chapter="CH03",
        all_evidence=frozenset({"E23"}),
        any_evidence=frozenset({"E21", "E22"}),
        required_flags=frozenset({"INF_ACCESS_WINDOW"}),
    )

    approved = ApprovedStoryEvent(
        event_key=key,
        chapter="CH03",
        trigger_type="EVIDENCE_COLLECTED",
        required_evidence_ids=["E23"],
        title="Test story",
        text="Test narrative",
    )

    existing = StoryEventBinding(
        source_story_id="STORY_026",
        event_key="EVT-CH03-026",
        chapter="CH03",
        payload_sha256="a" * 64,
    )

    existing_condition = StoryEventConditions(
        story_id="STORY_026",
        chapter="CH03",
        all_evidence=frozenset({"E20", "E26"}),
        required_flags=frozenset({
            "ACT_AUDIT_LOG_ACCESS_VERIFIED",
            "INF_POST_EVENT_DELETE",
        }),
    )

    app = SimpleNamespace(
        state=SimpleNamespace(
            story_event_bindings={
                existing.event_key: existing,
            },
            story_event_conditions={
                "STORY_026": existing_condition,
            },
            django_content_client=SimpleNamespace(
                get_approved_story_event=lambda *_: approved
            ),
            approved_inference_rules=tuple(
                InferenceRule(
                    rule_id=f"LINK-{i:03d}",
                    inference_id="INF_ACCESS_WINDOW",
                    chapter="CH03",
                    evidence_ids=frozenset({eid, "E23"}),
                )
                for i, eid in enumerate(
                    ("E21", "E22"), start=1
                )
            ),
        )
    )

    bindings_path = tmp_path / "story_event_bindings.json"
    conditions_path = tmp_path / "story_event_conditions.json"

    bindings_path.write_text("bindings", encoding="utf-8")
    conditions_path.write_text("conditions", encoding="utf-8")

    monkeypatch.setattr(
        runtime,
        "load_story_event_bindings",
        lambda *a, **kw: {key: binding},
    )

    monkeypatch.setattr(
        runtime,
        "load_story_event_conditions",
        lambda *a, **kw: {sid: condition},
    )

    monkeypatch.setenv(
        "CRIMESCENE_STORY_IMAGE_DIR",
        str(tmp_path),
    )

    image_path = tmp_path / f"{key}.webp"

    # Synthetic bytes for checksum contract tests.
    image_path.write_bytes(
        b"RIFF" + bytes(4) + b"WEBP-test-image"
    )

    manifest = {
        "approved_evidence": ["E21", "E22", "E23"],
        "approved_story_events": {
            "bindings_sha256": hashlib.sha256(
                bindings_path.read_bytes()
            ).hexdigest(),
            "conditions_sha256": hashlib.sha256(
                conditions_path.read_bytes()
            ).hexdigest(),
            "payload_sha256": {
                key: story_event_payload_sha256(approved),
            },
            "image_sha256": {
                key: hashlib.sha256(
                    image_path.read_bytes()
                ).hexdigest(),
            },
        },
    }

    return SimpleNamespace(
        app=app,
        manifest=manifest,
        root=tmp_path,
        key=key,
        sid=sid,
        approved=approved,
        existing=existing,
        image_path=image_path,
        bindings_path=bindings_path,
        conditions_path=conditions_path,
    )


def configure(env):
    return runtime.configure_optional_story_events(
        app=env.app,
        manifest=env.manifest,
        release_root=env.root,
    )


def test_legacy_release_unchanged(setup):
    setup.manifest.pop("approved_story_events")

    assert configure(setup) == 0
    assert len(setup.app.state.story_event_bindings) == 1


def test_approved_story_preserves_existing_contract(setup):
    assert configure(setup) == 1

    bindings = setup.app.state.story_event_bindings

    assert len(bindings) == 2
    assert bindings[setup.existing.event_key] == setup.existing
    assert bindings[setup.key].payload_sha256 == (
        story_event_payload_sha256(setup.approved)
    )

    assert set(setup.app.state.story_event_conditions) == {
        "STORY_026",
        "STORY_023",
    }


@pytest.mark.parametrize(
    "field",
    ["bindings_path", "conditions_path"],
)
def test_config_tampering_blocked(setup, field):
    getattr(setup, field).write_text(
        "tampered", encoding="utf-8"
    )

    with pytest.raises(
        PermissionError,
        match="configuration hash mismatch",
    ):
        configure(setup)

    assert len(setup.app.state.story_event_bindings) == 1


def test_payload_tampering_blocked(setup):
    setup.app.state.django_content_client = SimpleNamespace(
        get_approved_story_event=lambda *_: (
            setup.approved.model_copy(
                update={"text": "Modified narrative"}
            )
        )
    )

    with pytest.raises(
        PermissionError,
        match="Story payload mismatch",
    ):
        configure(setup)

    assert len(setup.app.state.story_event_bindings) == 1


def test_unpublished_evidence_blocked(setup):
    setup.manifest["approved_evidence"].remove("E22")

    with pytest.raises(
        PermissionError,
        match="Unpublished evidence",
    ):
        configure(setup)


def test_missing_inference_route_blocked(setup):
    setup.app.state.approved_inference_rules = (
        setup.app.state.approved_inference_rules[:1]
    )

    with pytest.raises(
        PermissionError,
        match="Unapproved inference route",
    ):
        configure(setup)


def test_duplicate_registration_blocked(setup):
    assert configure(setup) == 1

    with pytest.raises(
        PermissionError,
        match="Duplicate story event key",
    ):
        configure(setup)


def test_missing_payload_hash_blocked(setup):
    setup.manifest["approved_story_events"][
        "payload_sha256"
    ].clear()

    with pytest.raises(
        PermissionError,
        match="Story payload coverage mismatch",
    ):
        configure(setup)


def test_invalid_release_contract_blocked(setup):
    setup.manifest["approved_story_events"] = {}

    with pytest.raises(
        PermissionError,
        match="Invalid story release contract",
    ):
        configure(setup)



def test_approved_image_digest_registered(setup):
    assert configure(setup) == 1

    binding = setup.app.state.story_event_bindings[setup.key]

    assert binding.image_sha256 == hashlib.sha256(
        setup.image_path.read_bytes()
    ).hexdigest()


def test_image_tampering_blocks_release(setup):
    setup.image_path.write_bytes(
        b"RIFF" + bytes(4) + b"WEBP-tampered"
    )

    with pytest.raises(
        PermissionError,
        match="Story image mismatch",
    ):
        configure(setup)

    assert len(setup.app.state.story_event_bindings) == 1


def test_missing_image_blocks_release(setup):
    setup.image_path.unlink()

    with pytest.raises(
        PermissionError,
        match="Story image mismatch",
    ):
        configure(setup)


def test_missing_image_hash_blocks_release(setup):
    setup.manifest["approved_story_events"][
        "image_sha256"
    ].clear()

    with pytest.raises(
        PermissionError,
        match="Story image coverage mismatch",
    ):
        configure(setup)


def test_image_tampering_after_startup_blocked(setup):
    from crimescene.api.story_event_image_service import (
        resolve_story_event_image,
        read_verified_story_image,
    )

    assert configure(setup) == 1

    binding = setup.app.state.story_event_bindings[setup.key]

    assert resolve_story_event_image(binding) == setup.image_path

    assert read_verified_story_image(
        setup.image_path,
        binding,
    ) == setup.image_path.read_bytes()

    setup.image_path.write_bytes(
        b"RIFF" + bytes(4) + b"WEBP-modified"
    )

    assert resolve_story_event_image(binding) is None

    assert read_verified_story_image(
        setup.image_path,
        binding,
    ) is None


def test_invalid_image_digest_blocked(setup):
    setup.manifest["approved_story_events"][
        "image_sha256"
    ][setup.key] = "invalid-hash"

    with pytest.raises(
        PermissionError,
        match="Story image coverage mismatch",
    ):
        configure(setup)
