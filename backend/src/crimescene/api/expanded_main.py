"""CASE-001 expanded content integration entrypoint."""

import hashlib
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from crimescene.api.app import create_app
from crimescene.api.operational_health import (
    parse_cors_origins,
    register_operational_health,
)
from crimescene.api.expanded_chapter_runtime import (
    configure_expanded_chapters,
)
from crimescene.api.django_content_client import DjangoContentClient
from crimescene.api.expanded_investigation_runtime import (
    configure_published_investigations,
)
from crimescene.api.expanded_npc_acquisition_runtime import (
    configure_published_npc_acquisitions,
)
from crimescene.api.expanded_progression_runtime import (
    configure_published_progression,
)
from crimescene.api.expanded_release_runtime import (
    BASE_URL,
    load_expanded_release_resources,
)
from crimescene.api.expanded_story_runtime import (
    configure_optional_story_events,
)
from crimescene.api.expanded_puzzle_runtime import (
    configure_expanded_puzzle,
)
from crimescene.api.expanded_truth_runtime import (
    configure_expanded_truth,
)
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository

BACKEND_ROOT = Path(__file__).resolve().parents[3]
PROJECT_ROOT = BACKEND_ROOT.parent

load_dotenv(BACKEND_ROOT / ".env", override=False)

IS_STAGING = (
    os.getenv("APP_ENV", "development").strip().lower()
    == "staging"
)

LOCAL_ROOT = PROJECT_ROOT / ".local"

if IS_STAGING:
    configured_root = os.environ.get(
        "CRIMESCENE_EXPANDED_CONTENT_ROOT", ""
    ).strip()

    if not configured_root:
        raise RuntimeError(
            "CRIMESCENE_EXPANDED_CONTENT_ROOT is required"
        )

    content_root = Path(configured_root).expanduser()

    if not content_root.is_absolute() or not content_root.is_dir():
        raise RuntimeError("Invalid staging content root")

    LOCAL_ROOT = content_root.resolve(strict=True)

    for key in (
        "CRIMESCENE_EXPANDED_RELEASE_VERSION",
        "CRIMESCENE_EXPANDED_DB_PATH",
    ):
        if not os.environ.get(key, "").strip():
            raise RuntimeError(f"{key} is required")

    game_db = Path(
        os.environ["CRIMESCENE_EXPANDED_DB_PATH"]
    ).expanduser()

    if (
        not game_db.is_absolute()
        or game_db.is_symlink()
        or game_db.resolve()
        != Path("/var/lib/case001/game/game.sqlite3")
        or not game_db.parent.is_dir()
        or (game_db.exists() and not game_db.is_file())
    ):
        raise RuntimeError("Invalid staging game database path")

RELEASE_ROOT = LOCAL_ROOT / "case001_1120_release"

SOURCE_DIR = (
    LOCAL_ROOT / "case001_1120_source/content/case001"
)

CATALOG_PATH = (
    LOCAL_ROOT / "case001_1120_runtime/catalog.draft.json"
)

DATASET_ROOT = LOCAL_ROOT / "case001_1120_rag"

CONTENT_VERSION = "case001_1120"

RELEASE_VERSION = os.getenv(
    "CRIMESCENE_EXPANDED_RELEASE_VERSION",
    "v0.11.0",
).strip()

DB_PATH = Path(
    os.getenv(
        "CRIMESCENE_EXPANDED_DB_PATH",
        str(RELEASE_ROOT / "expanded_game_state.sqlite3"),
    )
).expanduser().resolve()

TOKEN_PATH = RELEASE_ROOT / "service-token.txt"
TRUTH_PATH = RELEASE_ROOT / "expanded_case_truth.json"
PUZZLE_PATH = RELEASE_ROOT / "fund_gap_puzzle.json"

RUNTIME_ATTRIBUTES = (
    "case_truth",
    "expanded_truth_ready",
    "fund_gap_puzzle",
    "fund_gap_puzzle_binding",
    "fund_gap_puzzle_ready",
    "dialogue_resources",
    "dialogue_policies",
    "dialogue_triggers",
    "dialogue_flag_config",
    "django_content_client",
    "e30_approval_check",
    "e30_consent_review_key",
    "e30_subject_approval_check",
    "e30_protected_content_loader",
    "approved_acquisition_routes",
    "legacy_publication_ids",
    "e26_section_a_approved",
    "approved_investigation_actions",
    "investigation_release_version",
    "published_npc_acquisition",
    "dialogue_only_actions",
    "dialogue_driven_enabled",
    "dialogue_interview_gate",
    "dialogue_counseling_gate",
    "presentation_stage_rules",
    "approved_inference_rules",
    "approved_objective_rules",
    "chapter_unlock_rules",
    "story_event_bindings",
    "story_event_conditions",
    "chapter_interludes_enabled",
    "final_relationship_edges",
)


@asynccontextmanager
async def _load_expanded_lifespan(
    app: FastAPI,
) -> AsyncIterator[None]:
    """Load and verify all published runtime components."""

    app.state.expanded_runtime_ready = False
    app.state.expanded_truth_ready = False

    if IS_STAGING:
        token = os.environ.get(
            "DJANGO_CONTENT_SERVICE_TOKEN", ""
        ).strip()

        if len(token) < 32:
            raise RuntimeError("Staging service token is required")
    else:
        token = TOKEN_PATH.read_text(
            encoding="utf-8-sig"
        ).strip()

    if not token:
        raise ValueError("Content service token missing")

    with (
        load_expanded_release_resources(
            catalog_path=CATALOG_PATH,
            dataset_root=DATASET_ROOT,
            token=token,
            release_version=RELEASE_VERSION,
            include_manifest=True,
        ) as (resources, verified_manifest),
        DjangoContentClient(
            base_url=BASE_URL,
            token=token,
        ) as django,
    ):
        try:
            if resources.content_version != CONTENT_VERSION:
                raise ValueError("Runtime version mismatch")

            app.state.dialogue_resources = resources

            app.state.dialogue_policies = (
                resources.evaluator.snapshot_policies()
            )

            # Do not mix legacy trigger or unlock rules.
            app.state.dialogue_triggers = ()
            app.state.dialogue_flag_config = None
            app.state.django_content_client = django

            manifest = configure_published_investigations(
                app=app,
                token=token,
                catalog_path=CATALOG_PATH,
                release_version=RELEASE_VERSION,
                verified_manifest=verified_manifest,
            )

            configure_published_npc_acquisitions(
                app=app,
                manifest=manifest,
                source_dir=SOURCE_DIR,
            )

            configure_published_progression(
                app=app,
                manifest=manifest,
                source_dir=SOURCE_DIR,
            )

            # Separate, explicit canon approval; do not alter the base manifest.
            if IS_STAGING:
                from crimescene.api.responsibility_inference_runtime import (
                    configure_responsibility_inference,
                )
                configure_responsibility_inference(
                    app=app, manifest=manifest, source_dir=SOURCE_DIR,
                    release_version=RELEASE_VERSION,
                )

            configure_optional_story_events(
                app=app,
                manifest=manifest,
                release_root=RELEASE_ROOT,
            )

            configure_expanded_chapters(
                app=app,
                manifest=manifest,
                release_version=RELEASE_VERSION,
            )

            from crimescene.api.chapter_interlude_runtime import configure_chapter_interludes
            configure_chapter_interludes(app=app, manifest=manifest,
                release_root=RELEASE_ROOT, release_version=RELEASE_VERSION)

            app.state.fund_gap_puzzle_ready = (
                configure_expanded_puzzle(
                    app=app,
                    manifest=manifest,
                    release_version=RELEASE_VERSION,
                    puzzle_path=PUZZLE_PATH,
                )
            )

            review_version = os.getenv(
                "CRIMESCENE_E30_CONSENT_REVIEW_VERSION",
                "",
            ).strip()

            if review_version:
                release_checksum = "sha256:" + hashlib.sha256(
                    json.dumps(
                        manifest,
                        sort_keys=True,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ).encode("utf-8")
                ).hexdigest()

                def check_e30_approval(state):
                    return django.get_e30_consent_approval(
                        case_id=state.case_id,
                        release_version=RELEASE_VERSION,
                        release_checksum=release_checksum,
                        review_version=review_version,
                    )

                app.state.e30_approval_check = check_e30_approval

                print("E30 CONSENT REVIEW: CONFIGURED")

            else:
                print("E30 CONSENT REVIEW: NOT CONFIGURED")

            from crimescene.api.e30_consent_service import (
                build_e30_consent_review_key,
                is_e30_consent_current,
                resolve_inherited_e30_review_key,
            )

            review_key = None

            if review_version:
                review_key = build_e30_consent_review_key(
                    RELEASE_VERSION,
                    release_checksum,
                    review_version,
                )

                if RELEASE_VERSION in {"v0.23.0", "v0.24.0"}:
                    expected_review_version = (
                        "v0.23.1"
                        if RELEASE_VERSION == "v0.23.0"
                        else "v0.24.1"
                    )
                    if review_version != expected_review_version:
                        raise ValueError(
                            "Independent E30 consent review version required"
                        )
                    verified = django.get_e30_consent_approval(
                        case_id="CASE-001",
                        release_version=RELEASE_VERSION,
                        release_checksum=release_checksum,
                        review_version=review_version,
                    )

                    review_key = resolve_inherited_e30_review_key(
                        RELEASE_VERSION,
                        release_checksum,
                        review_version,
                        equivalence_verified=verified,
                    )

                    print("E30 CONSENT INHERITANCE: VERIFIED")

                app.state.e30_consent_review_key = review_key

            subject_review_version = os.getenv(
                "CRIMESCENE_E30_SUBJECT_REVIEW_VERSION",
                "",
            ).strip()

            if subject_review_version:
                if (
                    not review_version
                    or subject_review_version in {
                        RELEASE_VERSION,
                        review_version,
                    }
                ):
                    raise ValueError(
                        "Independent subject review version required"
                    )
                if (
                    RELEASE_VERSION == "v0.24.0"
                    and subject_review_version != "v0.24.2"
                ):
                    raise ValueError(
                        "v0.24.2 subject review required"
                    )

                def check_e30_subject_approval(state):
                    if (
                        state.content_version != CONTENT_VERSION
                        or review_key is None
                        or not is_e30_consent_current(
                            state, review_key
                        )
                    ):
                        return False

                    return django.get_e30_subject_approval(
                        case_id=state.case_id,
                        release_version=RELEASE_VERSION,
                        release_checksum=release_checksum,
                        consent_review_version=review_version,
                        review_version=subject_review_version,
                    )

                app.state.e30_subject_approval_check = (
                    check_e30_subject_approval
                )

                def load_e30_protected_content(state):
                    if (
                        state.content_version != CONTENT_VERSION
                        or review_key is None
                        or not is_e30_consent_current(
                            state, review_key
                        )
                    ):
                        return None

                    return django.get_e30_protected_content(
                        case_id=state.case_id,
                        release_version=RELEASE_VERSION,
                        release_checksum=release_checksum,
                        consent_review_version=review_version,
                        review_version=subject_review_version,
                    )

                app.state.e30_protected_content_loader = (
                    load_e30_protected_content
                )

                print("E30 SUBJECT REVIEW: CONFIGURED")

            else:
                print("E30 SUBJECT REVIEW: NOT CONFIGURED")

            require_truth = os.getenv(
                "CRIMESCENE_REQUIRE_EXPANDED_TRUTH",
                "false",
            ).strip().lower()

            if require_truth not in {"true", "false"}:
                raise ValueError(
                    "Invalid expanded truth requirement"
                )

            app.state.expanded_truth_ready = (
                configure_expanded_truth(
                    app=app,
                    manifest=manifest,
                    release_version=RELEASE_VERSION,
                    truth_path=TRUTH_PATH,
                    required=require_truth == "true",
                )
            )

            from crimescene.api.final_relationship_runtime import (
                configure_final_relationships,
            )

            configure_final_relationships(
                app=app,
                manifest=manifest,
                release_version=RELEASE_VERSION,
                release_root=RELEASE_ROOT,
                catalog_path=CATALOG_PATH,
            )

            app.state.expanded_runtime_ready = True

            print("=" * 60)
            print("EXPANDED APPLICATION READY")
            print("CONTENT VERSION:", CONTENT_VERSION)
            print("RELEASE VERSION:", RELEASE_VERSION)
            print("DJANGO:", BASE_URL)
            print("=" * 60)

            yield

        finally:
            app.state.expanded_runtime_ready = False


def _clear_runtime_state(app: FastAPI) -> None:
    app.state.expanded_runtime_ready = False

    for name in RUNTIME_ATTRIBUTES:
        if hasattr(app.state, name):
            delattr(app.state, name)


@asynccontextmanager
async def expanded_lifespan(
    app: FastAPI,
) -> AsyncIterator[None]:
    _clear_runtime_state(app)

    try:
        async with _load_expanded_lifespan(app):
            yield
    finally:
        _clear_runtime_state(app)


DB_PATH.parent.mkdir(parents=True, exist_ok=True)

repository = SQLiteCase001Repository(
    DB_PATH,
    retain_all_exchanges=True,
)

app = create_app(
    repository,
    session_secret=os.environ["CRIMESCENE_SESSION_SECRET"],
    secure_cookie=(
        os.getenv(
            "CRIMESCENE_COOKIE_SECURE", "false"
        ).lower() == "true"
    ),
    allowed_origins=parse_cors_origins(
        os.getenv("CRIMESCENE_CORS_ORIGINS")
    ),
    lifespan=expanded_lifespan,
)

app.state.content_version = CONTENT_VERSION
app.state.django_evidence_gate_enabled = True
app.state.expanded_runtime_ready = False

register_operational_health(app)
