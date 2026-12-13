#!/usr/bin/env python3
"""Read-only Workstream A.1 contract audit for AWS Session Manager.

This tool only reads the Django release endpoint and local environment
variables. It never opens a game database, calls an LLM, mutates a service,
or prints manifest text, NPC speech, tokens, URLs containing credentials, or
protected truth.

Example (on the backend host):

    python3 scripts/validate_private_contracts_readonly.py \
      --release-version "${CRIMESCENE_EXPANDED_RELEASE_VERSION:-v0.23.0}" \
      --consent-review-version "${CRIMESCENE_E30_CONSENT_REVIEW_VERSION:-v0.23.1}" \
      --subject-review-version "${CRIMESCENE_E30_SUBJECT_REVIEW_VERSION:-v0.23.2}"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import ProxyHandler, Request, build_opener

CASE_ID = "CASE-001"
CONTENT_VERSION = "case001_1120"
DEFAULT_DJANGO_URL = "http://127.0.0.1:18004/"
DEFAULT_RELEASE = "v0.23.0"
DEFAULT_CONSENT_REVIEW = "v0.23.1"
DEFAULT_SUBJECT_REVIEW = "v0.23.2"
EVIDENCE_FOCUS = ("E03", "E04", "E05", "E06", "E07")
NPC_IDS = tuple(f"C{i:02d}" for i in range(1, 11))
SERVICE_ENV_KEYS = frozenset({
    "CASE001_DJANGO_URL",
    "CRIMESCENE_EXPANDED_RELEASE_VERSION",
    "CRIMESCENE_E30_CONSENT_REVIEW_VERSION",
    "CRIMESCENE_E30_SUBJECT_REVIEW_VERSION",
    "CRIMESCENE_EXPANDED_CONTENT_ROOT",
    "DJANGO_CONTENT_SERVICE_TOKEN",
})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only CASE-001 private contract audit."
    )
    parser.add_argument(
        "--django-url",
        default=None,
        help="Django internal base URL; defaults to localhost only.",
    )
    parser.add_argument(
        "--release-version",
        default=None,
    )
    parser.add_argument(
        "--consent-review-version",
        default=None,
    )
    parser.add_argument(
        "--subject-review-version",
        default=None,
    )
    parser.add_argument(
        "--token-file",
        default=None,
        help="Optional root-only token file; token contents are never printed.",
    )
    parser.add_argument(
        "--service-name",
        default=os.getenv("CASE001_SERVICE_NAME", "case001-fastapi.service"),
        help="Systemd service whose allowlisted environment is read-only inspected.",
    )
    return parser.parse_args()


def emit(label: str, value: object) -> None:
    print(f"{label}: {value}")


def canonical_checksum(manifest: dict[str, Any]) -> str:
    payload = json.dumps(
        manifest,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def read_service_env(service_name: str) -> dict[str, str]:
    if not service_name:
        return {}
    try:
        result = subprocess.run(
            ["systemctl", "show", service_name, "--property=Environment", "--value"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return {}

    values: dict[str, str] = {}
    for item in shlex.split(result.stdout.strip()):
        key, separator, value = item.partition("=")
        if separator and key in SERVICE_ENV_KEYS:
            values[key] = value
    return values


def read_token(token_file: str, service_env: dict[str, str]) -> str | None:
    value = os.getenv("DJANGO_CONTENT_SERVICE_TOKEN", "").strip()
    if value:
        return value

    value = service_env.get("DJANGO_CONTENT_SERVICE_TOKEN", "").strip()
    if value:
        return value

    if not token_file:
        return None

    path = Path(token_file).expanduser()
    try:
        if not path.is_file() or path.is_symlink():
            return None
        return path.read_text(encoding="utf-8-sig").strip() or None
    except (OSError, UnicodeError):
        return None


def get_json(
    opener,
    base_url: str,
    path: str,
    token: str,
) -> tuple[int, Any]:
    url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
    request = Request(
        url,
        method="GET",
        headers={
            "Accept": "application/json",
            "X-Content-Service-Token": token,
        },
    )
    with opener.open(request, timeout=10) as response:
        body = response.read(128 * 1024 + 1)
        if len(body) > 128 * 1024:
            raise ValueError("response too large")
        return response.status, json.loads(body)


def nested_values(node: Any, key: str) -> list[Any]:
    found: list[Any] = []
    if isinstance(node, dict):
        if key in node:
            found.append(node[key])
        for child in node.values():
            found.extend(nested_values(child, key))
    elif isinstance(node, list):
        for child in node:
            found.extend(nested_values(child, key))
    return found


def count_npc_responses(manifest: dict[str, Any]) -> tuple[int, Counter[str], Counter[str]]:
    contracts = manifest.get("approved_npc_responses")
    if not isinstance(contracts, list):
        return 0, Counter(), Counter()

    by_npc: Counter[str] = Counter()
    by_intent: Counter[str] = Counter()
    for item in contracts:
        if not isinstance(item, dict):
            continue
        npc = item.get("character_id") or item.get("npc_id")
        intent = item.get("intent")
        if isinstance(npc, str) and npc in NPC_IDS:
            by_npc[npc] += 1
        if isinstance(intent, str):
            by_intent[intent] += 1
    return len(contracts), by_npc, by_intent


def audit(args: argparse.Namespace) -> int:
    service_env = read_service_env(args.service_name)
    django_url = (
        args.django_url
        or service_env.get("CASE001_DJANGO_URL")
        or os.getenv("CASE001_DJANGO_URL")
        or DEFAULT_DJANGO_URL
    )
    release_version = (
        args.release_version
        or service_env.get("CRIMESCENE_EXPANDED_RELEASE_VERSION")
        or os.getenv("CRIMESCENE_EXPANDED_RELEASE_VERSION")
        or DEFAULT_RELEASE
    )
    consent_review_version = (
        args.consent_review_version
        or service_env.get("CRIMESCENE_E30_CONSENT_REVIEW_VERSION")
        or os.getenv("CRIMESCENE_E30_CONSENT_REVIEW_VERSION")
        or DEFAULT_CONSENT_REVIEW
    )
    subject_review_version = (
        args.subject_review_version
        or service_env.get("CRIMESCENE_E30_SUBJECT_REVIEW_VERSION")
        or os.getenv("CRIMESCENE_E30_SUBJECT_REVIEW_VERSION")
        or DEFAULT_SUBJECT_REVIEW
    )
    token_file = args.token_file or os.getenv("CASE001_DJANGO_TOKEN_FILE", "")
    emit("SERVICE_ENV_READ", "YES" if service_env else "NO")
    emit("READ_ONLY", "YES")
    emit("LLM_CALLS", "0")
    emit("DATABASE_WRITES", "0")
    emit("RELEASE_REQUEST", release_version)
    emit("CONSENT_REVIEW_REQUEST", consent_review_version)
    emit("SUBJECT_REVIEW_REQUEST", subject_review_version)

    token = read_token(token_file, service_env)
    if not token:
        emit("STATUS", "BLOCKED: DJANGO_CONTENT_SERVICE_TOKEN or --token-file is required")
        return 2

    opener = build_opener(ProxyHandler({}))
    release_path = (
        f"/api/content/internal/cases/{quote(CASE_ID)}/releases/"
        f"{quote(release_version)}/"
    )

    try:
        status, response = get_json(
            opener, django_url, release_path, token
        )
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
        emit("STATUS", f"BLOCKED: Django read-only request failed ({type(exc).__name__})")
        return 2

    if status != 200 or not isinstance(response, dict):
        emit("STATUS", "FAIL: invalid release response")
        return 1

    manifest = response.get("manifest")
    observed_version = response.get("version")
    observed_checksum = response.get("checksum")
    if not isinstance(manifest, dict):
        emit("STATUS", "FAIL: release manifest is not an object")
        return 1

    checksum_ok = observed_checksum == canonical_checksum(manifest)
    release_ok = (
        observed_version == release_version
        and manifest.get("case_id") == CASE_ID
        and manifest.get("content_version") == CONTENT_VERSION
        and checksum_ok
    )
    emit("RELEASE_VERSION", "PASS" if release_ok else "FAIL")
    emit("RELEASE_CHECKSUM", "PASS" if checksum_ok else "FAIL")
    emit("CONTENT_VERSION", "PASS" if manifest.get("content_version") == CONTENT_VERSION else "FAIL")

    approved = manifest.get("approved_evidence")
    routes = manifest.get("approved_acquisition_routes")
    actions = manifest.get("approved_investigation_actions")
    approved_is_map = isinstance(approved, dict)
    routes_is_map = isinstance(routes, dict)
    actions_is_map = isinstance(actions, dict)
    emit("APPROVED_EVIDENCE_COUNT", len(approved) if approved_is_map else "INVALID")
    emit("ACQUISITION_ROUTE_COUNT", len(routes) if routes_is_map else "INVALID")
    emit("INVESTIGATION_ACTION_COUNT", len(actions) if actions_is_map else "INVALID")

    focus_ok = approved_is_map and routes_is_map
    if focus_ok:
        for evidence_id in EVIDENCE_FOCUS:
            evidence_contract = approved.get(evidence_id)
            route_contract = routes.get(evidence_id)
            route_count = (
                len(route_contract.get("routes", []))
                if isinstance(route_contract, dict)
                and isinstance(route_contract.get("routes"), list)
                else 0
            )
            evidence_ok = isinstance(evidence_contract, dict)
            route_ok = isinstance(route_contract, dict) and route_count > 0
            emit(
                evidence_id,
                f"{'PASS' if evidence_ok and route_ok else 'FAIL'} "
                f"approved={'YES' if evidence_ok else 'NO'} "
                f"routes={route_count}",
            )
            focus_ok = focus_ok and evidence_ok and route_ok
    else:
        for evidence_id in EVIDENCE_FOCUS:
            emit(evidence_id, "BLOCKED: approval maps unavailable")

    npc_contract_count, by_npc, by_intent = count_npc_responses(manifest)
    emit("NPC_APPROVED_RESPONSE_COUNT", npc_contract_count)
    emit("NPC_COVERAGE", f"{len(by_npc)}/10 NPCs with approved response contracts")
    emit("NPC_INTENT_COUNT", len(by_intent))
    emit("NPC_RESPONSE_TEXT", "NOT PRINTED")

    e07_excluded = (
        approved_is_map and "E07" not in approved
    )
    emit(
        "E07_PUBLIC_STATUS",
        "NOT_APPROVED (reason intentionally not printed)"
        if e07_excluded
        else "APPROVED_OR_UNAVAILABLE",
    )

    e26_sections = manifest.get("approved_e26_sections")
    e26_policy_ok = e26_sections in ([], ["A"])
    emit("E26_SECTION_POLICY", "PASS" if e26_policy_ok else "FAIL")
    emit("E30_CONTENT", "NOT READ")

    inherited_versions = {
        value
        for key in ("release_version", "base_release_version")
        for value in nested_values(manifest, key)
        if isinstance(value, str)
    }
    emit(
        "SOURCE_CONTENT_ROOT_VERSION",
        "PASS" if "v0.20.0" in inherited_versions else "NOT FOUND",
    )

    truth_candidates = nested_values(manifest, "approved_truth")
    proof_candidates = nested_values(manifest, "proof_axes")
    emit("RECONSTRUCTION_TRUTH_CONTRACT", "PRESENT" if truth_candidates else "NOT FOUND")
    emit("RECONSTRUCTION_PROOF_AXES", "PRESENT" if proof_candidates else "NOT FOUND")
    emit("RECONSTRUCTION_VALUES", "NOT PRINTED")

    consent_path = (
        f"/api/content/internal/cases/{quote(CASE_ID)}/releases/"
        f"{quote(release_version)}/e30-consent-reviews/"
        f"{quote(consent_review_version)}/"
    )
    subject_path = consent_path + f"subject-reviews/{quote(subject_review_version)}/"
    expected_consent = {
        "case_id": CASE_ID,
        "release_version": release_version,
        "release_checksum": canonical_checksum(manifest),
        "review_version": consent_review_version,
        "approved": True,
    }
    expected_subject = {
        "scope": "E30_SUBJECT_REVIEW",
        "case_id": CASE_ID,
        "release_version": release_version,
        "release_checksum": canonical_checksum(manifest),
        "consent_review_version": consent_review_version,
        "review_version": subject_review_version,
        "approved": True,
    }

    review_ok = subject_ok = False
    try:
        review_status, review = get_json(opener, django_url, consent_path, token)
        review_ok = review_status == 200 and review == expected_consent
        subject_status, subject = get_json(opener, django_url, subject_path, token)
        subject_ok = subject_status == 200 and subject == expected_subject
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        review_ok = subject_ok = False
    emit("E30_CONSENT_REVIEW", "PASS" if review_ok else "FAIL")
    emit("E30_SUBJECT_REVIEW", "PASS" if subject_ok else "FAIL")

    overall = release_ok and focus_ok and e26_policy_ok and review_ok and subject_ok
    emit("STATUS", "PASS" if overall else "FAIL")
    return 0 if overall else 1


if __name__ == "__main__":
    try:
        raise SystemExit(audit(parse_args()))
    except KeyboardInterrupt:
        print("STATUS: INTERRUPTED")
        raise SystemExit(130)
