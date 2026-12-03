import csv
import hashlib
from types import SimpleNamespace

import pytest

from crimescene.api.expanded_npc_release import (
    activate_published_npc_cards,
    digest_json,
)
from crimescene.scenario.npc_content_compiler import (
    compile_npc_card,
)
from crimescene.scenario.schemas.access_policy import (
    AccessPolicy,
)


def fixture_data(tmp_path):
    source = tmp_path / "case001_1120_source"
    source.mkdir()

    dataset = tmp_path / "runtime"
    dataset.mkdir()

    knowledge = source / "08_NPC_KNOWLEDGE_CARDS.csv"

    knowledge.write_text(
        "npc_id,card_id,내용,공개조건" + chr(10),
        encoding="utf-8",
    )

    row = {
        "npc_id": "C01",
        "card_id": "K-C01-S01",
        "대화주제": "학교",
        "알고있는사실": "오래된 교실을 기억하고 있다.",
        "공개조건": "처음부터",
    }

    smalltalk = source / "08_NPC_SMALLTALK_CARDS.csv"

    with smalltalk.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(row),
        )
        writer.writeheader()
        writer.writerow(row)

    compiled = compile_npc_card(row)
    card = compiled["staging_card"]

    policy = AccessPolicy.model_validate(
        compiled["staging_policy"]
    )

    contract = {
        "card_id": card["id"],
        "character_id": "C01",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "policy_id": card["policy_id"],
        "source_sha256": hashlib.sha256(
            smalltalk.read_bytes()
        ).hexdigest(),
        "body_sha256": hashlib.sha256(
            card["body"].encode("utf-8")
        ).hexdigest(),
        "policy_sha256": digest_json(
            policy.model_dump(mode="json")
        ),
        "source_condition": "처음부터",
        "release_mode": "SMALLTALK_INITIAL",
    }

    remote = SimpleNamespace(
        card_id=card["id"],
        card_type="SMALLTALK",
        content=card["body"],
    )

    django = SimpleNamespace(
        get_approved_npc_cards=lambda *args: SimpleNamespace(
            character_id="C01",
            cards=[remote],
        )
    )

    manifest = {
        "approved_npc_cards": {
            card["id"]: contract,
        },
        "approved_evidence": {},
    }

    kwargs = {
        "manifest": manifest,
        "documents": [],
        "cards": [card],
        "policies": {
            card["policy_id"]: policy,
        },
        "django": django,
        "dataset_root": dataset,
    }

    return kwargs, card, contract, remote


def test_approved_smalltalk_is_activated(tmp_path):
    kwargs, card, contract, remote = fixture_data(tmp_path)

    result = activate_published_npc_cards(**kwargs)

    assert result[0]["required_flags"] == []
    assert result[0]["effects"] == {"find": []}
    assert result[0]["body"] == card["body"]

    assert kwargs["policies"][
        card["policy_id"]
    ].required_flags == []


def test_unapproved_smalltalk_remains_draft(tmp_path):
    kwargs, card, contract, remote = fixture_data(tmp_path)

    kwargs["manifest"]["approved_npc_cards"] = {}

    result = activate_published_npc_cards(**kwargs)

    assert result[0]["required_flags"] == [
        "INTERNAL_DRAFT_NOT_PUBLISHED"
    ]


@pytest.mark.parametrize(
    "field,value",
    [
        ("release_mode", "INITIAL"),
        ("source_sha256", "incorrect"),
        ("body_sha256", "incorrect"),
        ("policy_sha256", "incorrect"),
        ("source_condition", "다른 조건"),
    ],
)
def test_invalid_approval_is_rejected(
    tmp_path, field, value
):
    kwargs, card, contract, remote = fixture_data(tmp_path)

    contract[field] = value

    with pytest.raises((PermissionError, ValueError)):
        activate_published_npc_cards(**kwargs)


def test_wrong_django_type_is_rejected(tmp_path):
    kwargs, card, contract, remote = fixture_data(tmp_path)

    remote.card_type = "KNOWLEDGE"

    with pytest.raises(PermissionError):
        activate_published_npc_cards(**kwargs)


def test_wrong_django_body_is_rejected(tmp_path):
    kwargs, card, contract, remote = fixture_data(tmp_path)

    remote.content = "다른 내용"

    with pytest.raises(PermissionError):
        activate_published_npc_cards(**kwargs)


def test_smalltalk_cannot_grant_evidence(tmp_path):
    kwargs, card, contract, remote = fixture_data(tmp_path)

    card["effects"] = {"find": ["E19"]}

    with pytest.raises(PermissionError):
        activate_published_npc_cards(**kwargs)


def test_smalltalk_cannot_supersede_statement(tmp_path):
    kwargs, card, contract, remote = fixture_data(tmp_path)

    card["supersedes"] = ["K-C01-01"]

    with pytest.raises(PermissionError):
        activate_published_npc_cards(**kwargs)
