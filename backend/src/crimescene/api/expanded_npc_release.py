"""Issue #165 - approved NPC knowledge publication."""

import csv
import hashlib
import json

from crimescene.scenario.schemas.access_policy import AccessPolicy

VERSION = "case001_1120"
DRAFT_FLAG = "INTERNAL_DRAFT_NOT_PUBLISHED"
PROTECTED_EVIDENCE_IDS = frozenset({"E26", "E30"})


def _validate_explicit_npc_contract(
    *,
    mode,
    contract,
    manifest,
    row,
    policy,
    npc_id,
):
    """Validate opt-in contracts for protected or multi-step cards.

    These modes are deliberately separate from ``AFTER_PRESENTATION``.  A
    release cannot broaden the old policy by merely adding E26/E30 or a
    second presentation to an existing contract.
    """
    if mode == "AFTER_PRESENTATION_SECTION_A":
        scope = contract.get("protected_content_scope")
        if (
            npc_id != "C10"
            or contract.get("presentation_evidence_id") != "E26"
            or scope not in {"SECTION_A", "E26_SECTION_A"}
            or manifest.get("approved_e26_sections") != ["A"]
            or "E26" not in manifest.get("approved_evidence", {})
            or row["공개조건"] != "P:E26"
            or policy.required_evidence != ["E26"]
            or policy.required_presentations != ["C10:E26"]
            or policy.required_npc_stage not in (1, 2, 3)
            or policy.required_topics
            or policy.required_disclosed_cards
            or policy.required_ending is not None
            or contract.get("protected_content_excludes", ["B", "E30"])
            != ["B", "E30"]
        ):
            raise PermissionError("Invalid E26 Section A NPC contract")
        return

    if mode == "AFTER_PRESENTATION_MULTI_STAGE":
        evidence_ids = contract.get("presentation_evidence_ids")
        if (
            npc_id != "C10"
            or evidence_ids != ["E17", "E27"]
            or contract.get("required_npc_stage") != 3
            or contract.get("requires_multiple_presentation") is not True
            # The parenthesized stage marker is part of the reviewed source
            # condition; stage 3 remains validated independently below.
            or row["공개조건"] != "P:E17+E27 (3단계)"
            or not {"E17", "E27"}.issubset(
                manifest.get("approved_evidence", {})
            )
            or policy.required_evidence != ["E17", "E27"]
            or policy.required_presentations != ["C10:E17", "C10:E27"]
            or policy.required_npc_stage != 3
            or policy.required_topics
            or policy.required_disclosed_cards
            or policy.required_ending is not None
            or set(evidence_ids).intersection(PROTECTED_EVIDENCE_IDS)
        ):
            raise PermissionError("Invalid multi-presentation NPC contract")
        return

    if mode == "ALWAYS_INITIAL":
        if (
            contract.get("source_condition") != "항상"
            or contract.get("approved_always") is not True
            or row["공개조건"] != "항상"
            or policy.required_evidence
            or policy.required_presentations
            or policy.required_topics
            or policy.required_disclosed_cards
            or policy.required_ending is not None
            or policy.required_npc_stage not in (None, 1)
        ):
            raise PermissionError("Invalid always-visible NPC contract")
        return

    raise PermissionError("Unknown NPC release mode")


def digest_json(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def activate_published_npc_cards(
    *,
    manifest,
    documents,
    cards,
    policies,
    django,
    dataset_root,
):
    approved = manifest.get("approved_npc_cards", {})

    if not isinstance(approved, dict):
        raise TypeError("Invalid NPC release manifest")

    if not approved:
        return tuple(cards)

    source_files = list(
        (dataset_root.parent / "case001_1120_source")
        .rglob("08_NPC_KNOWLEDGE_CARDS.csv")
    )

    if len(source_files) != 1:
        raise ValueError("NPC source file mismatch")

    source_hash = hashlib.sha256(
        source_files[0].read_bytes()
    ).hexdigest()

    with source_files[0].open(
        encoding="utf-8-sig",
        newline="",
    ) as file:
        source_rows = {
            row["card_id"]: row
            for row in csv.DictReader(file)
        }

    smalltalk_rows = {}
    smalltalk_hash = None

    if any(
        item.get("release_mode") == "SMALLTALK_INITIAL"
        for item in approved.values()
    ):
        smalltalk_files = list(
            (dataset_root.parent / "case001_1120_source")
            .rglob("08_NPC_SMALLTALK_CARDS.csv")
        )

        if len(smalltalk_files) != 1:
            raise ValueError("Smalltalk source file mismatch")

        smalltalk_hash = hashlib.sha256(
            smalltalk_files[0].read_bytes()
        ).hexdigest()

        with smalltalk_files[0].open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            for row in csv.DictReader(file):
                cid = row["card_id"]

                if cid in smalltalk_rows:
                    raise ValueError("Duplicate Smalltalk card")

                smalltalk_rows[cid] = row

    published = set()
    updated = []
    remote_cards = {}

    for card in cards:
        cid = card["id"]

        if cid not in approved:
            updated.append(card)
            continue

        contract = approved[cid]
        npc_id = card["character_id"]
        policy_id = card["policy_id"]
        mode = contract.get("release_mode", "INITIAL")

        is_smalltalk = cid.rsplit("-", 1)[-1].startswith("S")

        if is_smalltalk != (mode == "SMALLTALK_INITIAL"):
            raise PermissionError("NPC release type mismatch")

        expected_type = (
            "SMALLTALK" if is_smalltalk else "KNOWLEDGE"
        )

        expected_source_hash = (
            smalltalk_hash if is_smalltalk else source_hash
        )

        if (
            contract["card_id"] != cid
            or contract["character_id"] != npc_id
            or contract["content_version"] != VERSION
            or contract["scope"] != "LOCAL_INTEGRATION_TEST"
            or contract["policy_id"] != policy_id
            or contract["source_sha256"] != expected_source_hash
            or not cid.startswith(f"K-{npc_id}-")
            or card["case_id"] != "CASE-001"
        ):
            raise PermissionError("NPC publication mismatch")

        body_hash = hashlib.sha256(
            card["body"].encode("utf-8")
        ).hexdigest()

        if body_hash != contract["body_sha256"]:
            raise ValueError("NPC body hash mismatch")

        if npc_id not in remote_cards:
            response = django.get_approved_npc_cards(
                "CASE-001",
                npc_id,
            )

            if response.character_id != npc_id:
                raise PermissionError("NPC response mismatch")

            remote_cards[npc_id] = {
                item.card_id: (item.card_type, item.content)
                for item in response.cards
            }

        if remote_cards[npc_id].get(cid) != (
            expected_type,
            card["body"],
        ):
            raise PermissionError("NPC card is not approved")

        policy = policies[policy_id]

        if digest_json(
            policy.model_dump(mode="json")
        ) != contract["policy_sha256"]:
            raise ValueError("NPC policy hash mismatch")

        row = (
            smalltalk_rows[cid]
            if is_smalltalk
            else source_rows[cid]
        )

        body_key = (
            "알고있는사실"
            if is_smalltalk
            else "내용"
        )

        if (
            row["npc_id"] != npc_id
            or row[body_key].strip() != card["body"]
            or row["\uacf5\uac1c\uc870\uac74"]
            != contract["source_condition"]
        ):
            raise PermissionError("NPC source row mismatch")

        mode = contract.get("release_mode", "INITIAL")

        if mode == "SMALLTALK_INITIAL":
            if (
                card.get("family") != "npc_smalltalk"
                or card.get("access_scope") != "character_only"
                or card.get("truth_status") != "character_claim"
                or card.get("effects") != {"find": []}
                or card.get("supersedes") != []
            ):
                raise PermissionError("Unsafe Smalltalk contract")

            embedded_policy = AccessPolicy.model_validate({
                key: card[key]
                for key in policy.model_dump()
            })

            if embedded_policy != policy:
                raise PermissionError(
                    "Smalltalk card policy mismatch"
                )

        if mode in {"INITIAL", "SMALLTALK_INITIAL"}:
            if row["\uacf5\uac1c\uc870\uac74"] != "\ucc98\uc74c\ubd80\ud130":
                raise PermissionError(
                    "Unreviewed initial disclosure condition"
                )

            if any((
                policy.required_evidence,
                policy.required_presentations,
                policy.required_topics,
                policy.required_disclosed_cards,
                policy.required_ending,
                policy.required_npc_stage not in (None, 1),
            )):
                raise PermissionError(
                    "Invalid initial NPC policy"
                )

        elif mode == "AFTER_PRESENTATION":
            eid = contract["presentation_evidence_id"]
            presentation = f"{npc_id}:{eid}"

            if (
                eid not in manifest["approved_evidence"]
                or eid in {"E26", "E30"}
                or row["\uacf5\uac1c\uc870\uac74"] != f"P:{eid}"
                or set(policy.required_presentations)
                != {presentation}
                or not set(policy.required_evidence)
                .issubset({eid})
                or policy.required_topics
                or policy.required_disclosed_cards
                or policy.required_ending is not None
                or policy.required_npc_stage not in (None, 1, 2)
            ):
                raise PermissionError(
                    "Invalid presentation NPC policy"
                )

        elif mode in {
            "AFTER_PRESENTATION_SECTION_A",
            "AFTER_PRESENTATION_MULTI_STAGE",
            "ALWAYS_INITIAL",
        }:
            _validate_explicit_npc_contract(
                mode=mode,
                contract=contract,
                manifest=manifest,
                row=row,
                policy=policy,
                npc_id=npc_id,
            )

        else:
            raise PermissionError("Unknown NPC release mode")

        if policy.required_character != npc_id:
            raise PermissionError("NPC ownership mismatch")

        if set(policy.required_flags) != {DRAFT_FLAG}:
            raise PermissionError("Unexpected NPC policy flags")

        if set(card["required_flags"]) != {DRAFT_FLAG}:
            raise PermissionError("Unexpected card flags")

        policy_users = sum(
            item["policy_id"] == policy_id
            for item in cards
        ) + sum(
            item.policy_id == policy_id
            for item in documents
        )

        if policy_users != 1:
            raise PermissionError("Shared NPC policy")

        policy_data = policy.model_dump(mode="json")
        policy_data["required_flags"] = []

        policies[policy_id] = AccessPolicy.model_validate(
            policy_data
        )

        updated.append({
            **card,
            "required_flags": [],
        })

        published.add(cid)

    if published != set(approved):
        raise ValueError("Published NPC coverage mismatch")

    print("PUBLISHED NPC CARDS:", sorted(published))
    print("BLOCKED NPC CARDS:", len(cards) - len(published))

    return tuple(updated)
