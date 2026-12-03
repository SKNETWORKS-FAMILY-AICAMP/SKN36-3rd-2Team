"""Issue #328 - player-facing evidence disclosure HTTP regression."""

from importlib import import_module
from types import SimpleNamespace

from fastapi.testclient import TestClient

from crimescene.api.app import create_app
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import EvidenceState, GameState
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


app_module = import_module("crimescene.api.app")


def make_rule(name: str) -> EvidenceRule:
    return EvidenceRule(
        name=name,
        score=1,
        holder="C01",
        prerequisites=[],
        presentation=[],
        q=[],
    )


def start_game(client: TestClient) -> str:
    response = client.post("/api/games")
    assert response.status_code == 201, response.text

    sid = response.json()["sessionId"]

    response = client.post(
        f"/api/games/{sid}/prologue/complete"
    )
    assert response.status_code == 200, response.text

    return sid


def grant_evidence(repository, sid, evidence_id):
    old = repository.load_state(sid)

    evidence = {
        **old.evidence,
        evidence_id: EvidenceState(stage="found"),
    }

    updated = GameState.model_validate({
        **old.model_dump(mode="python"),
        "evidence": evidence,
        "score": old.score + 1,
        "revision": old.revision + 1,
    })

    repository.commit_state(
        expected_state=old,
        updated_state=updated,
    )


def test_evidence_disclosure_http(tmp_path, monkeypatch):
    repository = SQLiteCase001Repository(
        tmp_path / "issue328.sqlite3"
    )

    app = create_app(
        repository,
        session_secret="issue328-test-" + "x" * 40,
    )

    document = SimpleNamespace(
        doc_id="DOC-ISSUE328-01",
        family="evidence",
        access_scope="collected_evidence",
        source_evidence_ids=("E01",),
        protected_fact_ids=(),
        title="E02 및 E18 관련 문서",
        content="수집한 E01과 관련 자료 E02 및 E18입니다.",
    )

    dependent_document = SimpleNamespace(
        doc_id="DOC-ISSUE328-02",
        family="evidence",
        access_scope="collected_evidence",
        source_evidence_ids=("E01", "E02"),
        protected_fact_ids=(),
        title="연결 문서",
        content="두 증거 획득 후에만 공개되는 문서입니다.",
    )

    # 승인 문서 선택 단계만 대체합니다.
    # HTTP 응답과 획득 상태 검증은 실제 로직을 사용합니다.
    monkeypatch.setattr(
        app_module,
        "select_authorized_player_documents",
        lambda documents, state, evaluator: documents,
    )

    with TestClient(app) as client_a, TestClient(app) as client_b:
        app.state.dialogue_resources = SimpleNamespace(
            evidence_rules={
                "E01": make_rule("테스트 증거 1"),
                "E02": make_rule("테스트 증거 2"),
            },
            documents=(document, dependent_document),
            evaluator=object(),
            trusted_edges=(),
        )

        sid_a = start_game(client_a)
        sid_b = start_game(client_b)

        path_a = f"/api/games/{sid_a}/evidence/E01"
        path_b = f"/api/games/{sid_b}/evidence/E01"

        # 1. 미획득 증거 직접 접근 차단
        assert client_a.get(path_a).status_code == 404

        grant_evidence(repository, sid_a, "E01")
        grant_evidence(repository, sid_b, "E01")

        # 2. 미획득 참조는 제목과 본문에서 마스킹
        response = client_a.get(path_a)
        assert response.status_code == 200, response.text

        detail = response.json()

        assert "E02" not in detail["body"]
        assert "E18" not in detail["body"]
        assert "E01" in detail["body"]
        assert "[비공개 참조]" in detail["body"]

        assert len(detail["documents"]) == 1

        first = detail["documents"][0]

        assert "E02" not in first["title"]
        assert "E18" not in first["title"]
        assert "E02" not in first["body"]
        assert "E18" not in first["body"]

        # 3. 미획득 의존 증거가 있는 문서는 전체 차단
        assert not any(
            item["id"] == dependent_document.doc_id
            for item in detail["documents"]
        )

        # 4. E02 획득 이후 해당 참조만 공개
        grant_evidence(repository, sid_a, "E02")

        response = client_a.get(path_a)
        assert response.status_code == 200, response.text

        detail = response.json()

        assert "E02" in detail["body"]
        assert "E18" not in detail["body"]
        assert len(detail["documents"]) == 2

        # 5. 다른 세션에는 E02가 공개되지 않아야 함
        response = client_b.get(path_b)
        assert response.status_code == 200, response.text

        detail = response.json()

        assert "E02" not in detail["body"]
        assert "E18" not in detail["body"]
        assert len(detail["documents"]) == 1

        # 6. 원본 문서가 변경되지 않아야 함
        assert document.title == "E02 및 E18 관련 문서"
        assert document.content == (
            "수집한 E01과 관련 자료 E02 및 E18입니다."
        )

        # 7. 사용자별 증거 응답 캐싱 방지
        assert response.headers["Cache-Control"] == (
            "private, no-store"
        )