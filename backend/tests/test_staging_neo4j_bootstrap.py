"""Safety tests for isolated staging graph initialization."""

from unittest.mock import Mock

import pytest

from crimescene.db import staging_neo4j_bootstrap as target


NODES = {"node": {"entity_type": "npc"}}
EDGES = {"edge": {"kind": "test"}}


def test_invalid_catalog_checksum(tmp_path):
    catalog = tmp_path / "catalog.json"
    catalog.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="checksum mismatch"):
        target.load_source(catalog, "invalid")


@pytest.mark.parametrize(
    "environment",
    ["development", "production"],
)
def test_reject_non_staging(monkeypatch, tmp_path, environment):
    monkeypatch.setattr(
        target.settings, "app_env", environment
    )

    with pytest.raises(
        PermissionError,
        match="Staging environment required",
    ):
        target.bootstrap(tmp_path, "invalid", apply=True)


def test_reject_remote_neo4j(monkeypatch, tmp_path):
    monkeypatch.setattr(
        target.settings, "app_env", "staging"
    )

    monkeypatch.setattr(
        target.settings,
        "neo4j_uri",
        "bolt://example.invalid:7687",
    )

    with pytest.raises(
        PermissionError,
        match="loopback Neo4j required",
    ):
        target.bootstrap(tmp_path, "invalid", apply=True)


def test_empty_graph(monkeypatch):
    monkeypatch.setattr(
        target, "read_snapshot",
        Mock(return_value=({}, {})),
    )

    monkeypatch.setattr(
        target, "graph_counts",
        Mock(return_value=(0, 0)),
    )

    assert target.inspect_graph(
        Mock(), NODES, EDGES
    ) == "EMPTY"


def test_verified_graph(monkeypatch):
    monkeypatch.setattr(
        target, "read_snapshot",
        Mock(return_value=(NODES, EDGES)),
    )

    monkeypatch.setattr(
        target, "graph_counts",
        Mock(return_value=(1, 1)),
    )

    assert target.inspect_graph(
        Mock(), NODES, EDGES
    ) == "VERIFIED"


@pytest.mark.parametrize(
    "snapshot,counts",
    [
        (({}, {}), (1, 0)),
        ((NODES, EDGES), (2, 1)),
        ((NODES, {}), (1, 0)),
    ],
)
def test_reject_unexpected_graph(
    monkeypatch, snapshot, counts
):
    monkeypatch.setattr(
        target, "read_snapshot",
        Mock(return_value=snapshot),
    )

    monkeypatch.setattr(
        target, "graph_counts",
        Mock(return_value=counts),
    )

    with pytest.raises(PermissionError):
        target.inspect_graph(Mock(), NODES, EDGES)


def test_existing_snapshot_not_modified(monkeypatch):
    writer = Mock()

    monkeypatch.setattr(
        target, "inspect_graph",
        Mock(return_value="VERIFIED"),
    )

    monkeypatch.setattr(
        target, "apply_snapshot", writer
    )

    assert target.write_graph(
        Mock(), NODES, EDGES
    ) == "UNCHANGED"

    writer.assert_not_called()


def test_create_new_snapshot(monkeypatch):
    tx = Mock()
    writer = Mock()

    monkeypatch.setattr(
        target, "inspect_graph",
        Mock(side_effect=["EMPTY", "VERIFIED"]),
    )

    monkeypatch.setattr(
        target, "apply_snapshot", writer
    )

    assert target.write_graph(
        tx, NODES, EDGES
    ) == "CREATED"

    writer.assert_called_once_with(tx, NODES, EDGES)


def test_reject_failed_write_verification(monkeypatch):
    monkeypatch.setattr(
        target, "inspect_graph",
        Mock(side_effect=["EMPTY", "EMPTY"]),
    )

    monkeypatch.setattr(
        target, "apply_snapshot", Mock()
    )

    with pytest.raises(
        RuntimeError,
        match="Graph verification failed",
    ):
        target.write_graph(Mock(), NODES, EDGES)
