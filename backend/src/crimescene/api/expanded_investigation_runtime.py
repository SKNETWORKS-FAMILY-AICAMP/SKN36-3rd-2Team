"""Release-bound investigation runtime configuration."""

from crimescene.api.expanded_acquisition_runtime import (
    load_published_acquisition_policies,
    resolve_legacy_publication_ids,
    validate_e26_release_contract,
)
from crimescene.api.expanded_release_runtime import (
    load_release_manifest,
)
from crimescene.api.investigation_http import ACTION_CANDIDATES


def validate_e26_followup_contract(manifest):
    approved = manifest["approved_evidence"]
    actions = manifest["approved_investigation_actions"]

    for eid, action_id in (
        ("E27", "inspect-e27-a"),
        ("E29", "inspect-e29-a"),
    ):
        matching_actions = {
            key for key, item in actions.items()
            if item.get("evidence_id") == eid
        }

        if eid not in approved:
            if matching_actions:
                raise PermissionError(
                    "Unpublished follow-up evidence"
                )
            continue

        if (
            manifest.get("approved_e26_sections") != ["A"]
            or manifest.get("approved_e26_inference") is not True
            or not {"E20", "E26"}.issubset(approved)
            or matching_actions != {action_id}
        ):
            raise PermissionError(
                "Follow-up evidence approval unavailable"
            )

        candidate = ACTION_CANDIDATES[action_id]
        contract = actions[action_id]
        evidence = approved[eid]

        if (
            evidence.get("score") != 3
            or set(evidence.get("required_evidence", []))
            != candidate.required_evidence
            or not candidate.required_evidence.issubset(approved)
            or contract.get("scene_id") != candidate.scene_id
            or contract.get("chapter") != candidate.chapter
            or contract.get("route_ids") != sorted(candidate.route_ids)
            or set(contract.get("required_flags", []))
            != candidate.required_flags
            or contract.get("character_id") is not None
        ):
            raise PermissionError(
                "Invalid follow-up evidence contract"
            )


def validate_e07_release_contract(manifest, release_version):
    """Keep E07 unavailable to pre-v0.24 runtimes."""
    approved = manifest.get("approved_evidence", {})
    if "E07" not in approved:
        return
    if release_version != "v0.24.0":
        raise PermissionError("E07 is unavailable before v0.24.0")
    contract = approved["E07"]
    route = manifest.get("approved_acquisition_routes", {}).get("E07")
    routes = route.get("routes") if isinstance(route, dict) else None
    policy = routes[0].get("policy") if isinstance(routes, list) and routes else None
    if (
        contract.get("score") != 2
        or contract.get("required_evidence") != ["E03", "E04"]
        or "E07" not in manifest.get("approved_legacy_publication_ids", [])
        or not isinstance(policy, dict)
        or policy.get("required_character") != "C08"
        or policy.get("required_evidence") != ["E03", "E04"]
        or policy.get("required_presentations") != ["C08:E04"]
    ):
        raise PermissionError("Invalid v0.24 E07 acquisition contract")


def configure_published_investigations(
    *,
    app,
    token,
    catalog_path,
    release_version,
    verified_manifest=None,
):
    manifest = verified_manifest

    if manifest is None:
        manifest = load_release_manifest(
            token,
            release_version,
        )

    if not isinstance(manifest, dict) or {"candidate_only", "candidate_release_version", "candidate_manifest_sha256"}.intersection(manifest):
        raise PermissionError("Candidate or invalid manifest cannot be loaded")

    if manifest["content_version"] != "case001_1120":
        raise ValueError("Invalid content version")

    validate_e07_release_contract(manifest, release_version)

    policies = load_published_acquisition_policies(
        manifest=manifest,
        catalog_path=catalog_path,
    )

    validate_e26_followup_contract(manifest)

    actions = manifest["approved_investigation_actions"]

    if not actions:
        raise ValueError("No published investigation actions")

    for action_id, contract in actions.items():
        action = ACTION_CANDIDATES.get(action_id)

        if action is None:
            raise ValueError("Unknown investigation action")

        if (
            action.scene_id != contract["scene_id"]
            or action.chapter != contract["chapter"]
            or action.evidence_id != contract["evidence_id"]
            or action.required_character != contract.get("character_id")
        ):
            raise ValueError("Investigation contract mismatch")

        published_route_ids = contract.get("route_ids")

        if (
            published_route_ids is not None
            and frozenset(published_route_ids) != action.route_ids
        ):
            raise ValueError("Published route IDs mismatch")

        if (
            action.required_flags
            != frozenset(contract.get("required_flags", []))
        ):
            raise ValueError("Investigation flags mismatch")

        policy = policies.get(action.evidence_id)

        if policy is None:
            raise ValueError("Missing acquisition policy")

        valid_routes = {
            route.route_id
            for route in policy.routes
            if route.chapter == action.chapter
            and route.action_flag == action.action_flag
            and route.policy.required_character == action.required_character
        }

        if not action.route_ids.issubset(valid_routes):
            raise ValueError("Investigation route mismatch")

    app.state.e26_section_a_approved = validate_e26_release_contract(manifest)
    app.state.approved_acquisition_routes = policies
    app.state.legacy_publication_ids = resolve_legacy_publication_ids(manifest)
    app.state.approved_investigation_actions = frozenset(actions)
    app.state.investigation_release_version = release_version

    print("INVESTIGATION RELEASE:", release_version)
    print("ACQUISITION POLICIES:", len(policies))
    print("APPROVED ACTIONS:", sorted(actions))

    return manifest
