"""The live relationship audit uses aggregate read transactions only."""

import importlib.util
from pathlib import Path


_SCRIPT = Path(__file__).parents[1] / "scripts" / "audit_relationship_graph_runtime_readonly.py"
_SPEC = importlib.util.spec_from_file_location("relationship_runtime_audit", _SCRIPT)
assert _SPEC and _SPEC.loader
audit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(audit)


class _Result:
    def __init__(self, values):
        self.values = values

    def single(self):
        return self.values


class _Transaction:
    def __init__(self):
        self.queries = []

    def run(self, query, **parameters):
        self.queries.append((query, parameters))
        if "MATCH (node)" in query:
            return _Result({"total": 12, "case_total": 5})
        return _Result({"total": 18, "case_total": 7})


class _Session:
    def __init__(self, transaction):
        self.transaction = transaction

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute_read(self, callback, case_id):
        return callback(self.transaction, case_id)


class _Driver:
    def __init__(self):
        self.transaction = _Transaction()
        self.verified = False
        self.closed = False

    def verify_connectivity(self):
        self.verified = True

    def session(self):
        return _Session(self.transaction)

    def close(self):
        self.closed = True


def test_runtime_audit_is_read_only_and_aggregate(monkeypatch):
    driver = _Driver()
    monkeypatch.setattr(audit.GraphDatabase, "driver", lambda *args, **kwargs: driver)

    result = audit.audit_runtime_graph("CASE-001")

    assert result == {
        "source": "runtime_neo4j_read_only",
        "caseId": "CASE-001",
        "connectivity": "verified",
        "readOnly": True,
        "totalNodes": 12,
        "caseNodes": 5,
        "totalRelationships": 18,
        "caseRelationships": 7,
    }
    assert driver.verified is True
    assert driver.closed is True
    assert len(driver.transaction.queries) == 2
    for query, parameters in driver.transaction.queries:
        assert parameters == {"case_id": "CASE-001"}
        assert not any(keyword in query.upper() for keyword in ("CREATE", "MERGE", "DELETE", "SET"))
