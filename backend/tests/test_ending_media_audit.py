"""Protected media hardening and read-only audit checks."""

import pytest
from fastapi import HTTPException

from crimescene.api import ending_image_service
from crimescene.api.ending_media_audit import audit_ending_media
from crimescene.api.ending_image_service import resolve_ending_image

from test_issue305_ending_webp import make_state


def test_png_size_and_extension_are_validated(tmp_path, monkeypatch):
    monkeypatch.setenv("CRIMESCENE_ENDING_IMAGE_DIR", str(tmp_path))
    image = tmp_path / "escaped.png"
    image.write_bytes(b"x")

    assert resolve_ending_image(make_state("UNSOLVED"), 1) == image

    image.write_bytes(b"")
    with pytest.raises(HTTPException) as empty:
        resolve_ending_image(make_state("UNSOLVED"), 1)
    assert empty.value.status_code == 404

    monkeypatch.setattr(ending_image_service, "MAX_ENDING_IMAGE_BYTES", 1)
    image.write_bytes(b"xx")
    with pytest.raises(HTTPException) as oversized:
        resolve_ending_image(make_state("UNSOLVED"), 1)
    assert oversized.value.status_code == 404


def test_read_only_audit_reports_metadata_without_paths_or_bytes(tmp_path, monkeypatch):
    private = tmp_path / "private"
    packaged = tmp_path / "packaged"
    private.mkdir()
    packaged.mkdir()
    (private / "escaped.png").write_bytes(b"synthetic")
    (packaged / "card_full.webp").write_bytes(b"synthetic-card")
    monkeypatch.setenv("CRIMESCENE_ENDING_IMAGE_DIR", str(private))
    monkeypatch.setattr(ending_image_service, "get_packaged_ending_directory", lambda: packaged)

    result = audit_ending_media()

    assert result["privateImages"]["UNSOLVED"]["files"]["escaped.png"]["safePath"] is True
    assert result["packagedCards"]["FULL"]["present"] is True
    assert str(private) not in str(result)
    assert "synthetic" not in str(result)
