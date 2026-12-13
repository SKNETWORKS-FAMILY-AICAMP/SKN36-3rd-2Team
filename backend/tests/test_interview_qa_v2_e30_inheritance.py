import pytest

from crimescene.api.e30_consent_service import (
    build_e30_consent_review_key,
    resolve_inherited_e30_review_key,
)


OLD_CHECKSUM = "sha256:9a78e6720b754c673e70d147362c079b644c4d2053a6a498b6aa62b3a80c66b2"
NEW_CHECKSUM = "sha256:bd551c61d3b9f6099d31d26f65567b840d26e9c5ffc71089bca6485136545c27"


def test_verified_transition_preserves_existing_consent():
    previous = build_e30_consent_review_key(
        "v0.22.0",
        OLD_CHECKSUM,
        "v0.22.1",
    )

    inherited = resolve_inherited_e30_review_key(
        "v0.23.0",
        NEW_CHECKSUM,
        "v0.23.1",
        equivalence_verified=True,
    )

    assert inherited == previous


@pytest.mark.parametrize(
    "version,checksum,review,verified",
    [
        ("v0.23.0", NEW_CHECKSUM, "v0.23.1", False),
        ("v0.23.0", NEW_CHECKSUM, "v0.23.1", 1),
        ("v0.23.0", OLD_CHECKSUM, "v0.23.1", True),
        ("v0.23.0", NEW_CHECKSUM, "v0.23.2", True),
        ("v0.24.0", NEW_CHECKSUM, "v0.23.1", True),
    ],
)
def test_unverified_transition_rejected(
    version, checksum, review, verified
):
    with pytest.raises(PermissionError):
        resolve_inherited_e30_review_key(
            version,
            checksum,
            review,
            equivalence_verified=verified,
        )


def test_v024_inheritance_requires_final_checksum_and_new_review(monkeypatch):
    final = "a" * 64
    monkeypatch.setenv("CRIMESCENE_V024_FINAL_MANIFEST_SHA256", final)

    inherited = resolve_inherited_e30_review_key(
        "v0.24.0",
        f"sha256:{final}",
        "v0.24.1",
        equivalence_verified=True,
    )

    assert inherited == build_e30_consent_review_key(
        "v0.22.0",
        OLD_CHECKSUM,
        "v0.22.1",
    )
