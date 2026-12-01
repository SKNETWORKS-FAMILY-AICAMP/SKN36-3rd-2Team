"""AWS staging Qdrant bootstrap safety regression tests."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from crimescene.db import staging_qdrant_bootstrap as target


def make_plan(
    *,
    added=0,
    updated=0,
    deleted=0,
    sparse_updated=0,
    unchanged=0,
):
    return SimpleNamespace(
        added=[None] * added,
        updated=[None] * updated,
        deleted=[None] * deleted,
        sparse_updated=[None] * sparse_updated,
        unchanged=[None] * unchanged,
        total_changes=added + updated + deleted + sparse_updated,
    )


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.setattr(target.settings, "app_env", "staging")

    records = [Mock() for _ in range(138)]
    docs = [SimpleNamespace(doc_id="DOC-TEST")]
    cards = [{"id": "CARD-TEST"}]
    policies = {"POL-TEST": Mock()}

    source = Mock(
        return_value=(records, docs, cards, policies)
    )

    client = Mock()

    client.get_collections.return_value = SimpleNamespace(
        collections=[]
    )

    client.count.return_value = SimpleNamespace(count=0)

    client_factory = Mock(return_value=client)
    ensure = Mock()
    sync = Mock()
    ollama = Mock()
    embedder = Mock()

    monkeypatch.setattr(target, "load_source", source)
    monkeypatch.setattr(target, "QdrantClient", client_factory)
    monkeypatch.setattr(target, "ensure_qdrant_collection", ensure)
    monkeypatch.setattr(target, "sync_qdrant_records", sync)
    monkeypatch.setattr(target, "Client", ollama)
    monkeypatch.setattr(target, "OllamaEmbedder", embedder)

    return SimpleNamespace(
        source=source,
        client=client,
        client_factory=client_factory,
        ensure=ensure,
        sync=sync,
        ollama=ollama,
        embedder=embedder,
    )


def run_bootstrap(tmp_path, *, apply=False):
    return target.bootstrap(
        tmp_path,
        "test-checksum",
        apply=apply,
    )


def test_reject_invalid_fixture_checksum(tmp_path):
    directory = tmp_path / "case001_aws_staging_export"
    directory.mkdir()

    fixture = directory / "content.fixture.json"
    fixture.write_text("[]", encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="fixture checksum mismatch",
    ):
        target.load_source(tmp_path, "invalid-checksum")


@pytest.mark.parametrize(
    "environment",
    ["development", "production"],
)
def test_reject_non_staging_environment(
    monkeypatch, runtime, tmp_path, environment
):
    monkeypatch.setattr(
        target.settings,
        "app_env",
        environment,
    )

    with pytest.raises(
        PermissionError,
        match="Staging environment required",
    ):
        run_bootstrap(tmp_path, apply=True)

    runtime.source.assert_not_called()
    runtime.client_factory.assert_not_called()


def test_reject_protected_collection(runtime, tmp_path):
    runtime.client.get_collections.return_value = SimpleNamespace(
        collections=[
            SimpleNamespace(name="case001_rag_v1")
        ]
    )

    with pytest.raises(
        PermissionError,
        match="Unexpected existing collections",
    ):
        run_bootstrap(tmp_path, apply=True)

    runtime.ensure.assert_not_called()
    runtime.sync.assert_not_called()
    runtime.client.close.assert_called_once()


def test_empty_database_dry_run(runtime, tmp_path):
    run_bootstrap(tmp_path)

    runtime.ensure.assert_not_called()
    runtime.sync.assert_not_called()
    runtime.embedder.assert_not_called()
    runtime.client.close.assert_called_once()


@pytest.mark.parametrize(
    "mutation",
    ["updated", "deleted", "sparse_updated"],
)
def test_reject_existing_data_mutation(
    runtime, tmp_path, mutation
):
    runtime.client.get_collections.return_value = SimpleNamespace(
        collections=[
            SimpleNamespace(name=target.COLLECTION)
        ]
    )

    runtime.sync.return_value = make_plan(
        **{mutation: 1}
    )

    with pytest.raises(
        PermissionError,
        match="Existing data mutation prohibited",
    ):
        run_bootstrap(tmp_path, apply=True)

    assert runtime.sync.call_count == 1
    assert runtime.sync.call_args.kwargs["dry_run"] is True

    runtime.client.close.assert_called_once()


def test_successful_initial_ingestion(runtime, tmp_path):
    runtime.sync.side_effect = [
        make_plan(added=138),
        make_plan(),
        make_plan(unchanged=138),
    ]

    runtime.client.count.side_effect = [
        SimpleNamespace(count=0),
        SimpleNamespace(count=138),
    ]

    run_bootstrap(tmp_path, apply=True)

    runtime.ensure.assert_called_once_with(
        runtime.client,
        collection_name=target.COLLECTION,
    )

    assert runtime.sync.call_count == 3

    calls = runtime.sync.call_args_list

    assert calls[0].kwargs["dry_run"] is True
    assert calls[1].kwargs["dry_run"] is False
    assert calls[1].kwargs["allow_delete"] is False
    assert calls[2].kwargs["dry_run"] is True

    runtime.client.close.assert_called_once()


def test_reject_final_snapshot_mismatch(runtime, tmp_path):
    runtime.sync.side_effect = [
        make_plan(added=138),
        make_plan(),
        make_plan(added=1, unchanged=137),
    ]

    with pytest.raises(
        RuntimeError,
        match="Final snapshot mismatch",
    ):
        run_bootstrap(tmp_path, apply=True)

    runtime.client.close.assert_called_once()


def test_reject_final_count_mismatch(runtime, tmp_path):
    runtime.sync.side_effect = [
        make_plan(added=138),
        make_plan(),
        make_plan(unchanged=138),
    ]

    runtime.client.count.side_effect = [
        SimpleNamespace(count=0),
        SimpleNamespace(count=137),
    ]

    with pytest.raises(
        RuntimeError,
        match="Final point count mismatch",
    ):
        run_bootstrap(tmp_path, apply=True)

    runtime.client.close.assert_called_once()
