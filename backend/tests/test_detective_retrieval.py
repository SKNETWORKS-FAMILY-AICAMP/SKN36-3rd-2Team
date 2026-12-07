import httpx
import pytest

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_retrieval as retrieval


def records():
    return [
        {
            "id": "E01",
            "type": "evidence",
            "title": "일정표",
            "text": "윤태식 - 신고 전 상의",
        },
        {
            "id": "E02",
            "type": "evidence",
            "title": "장부",
            "text": "회계 자료 원본 확인",
        },
        {
            "id": "E03",
            "type": "evidence",
            "title": "출입 기록",
            "text": "출입문 개방",
        },
    ]


def test_korean_bm25():
    scores = retrieval.bm25(
        [
            "신고 전 상의",
            "출입문 개방",
        ],
        "신고랑 관련된 내용",
    )

    assert scores[0] > scores[1]


def test_semantic_ranking():
    source = records()

    def embed(texts):
        vectors = {
            "회계 문제": [1.0, 0.0],
            "E01": [0.0, 1.0],
            "E02": [1.0, 0.0],
            "E03": [-1.0, 0.0],
        }

        return [
            vectors[texts[0]],
            *[
                vectors[next(
                    record["id"]
                    for record in source
                    if retrieval.record_text(record) == text
                )]
                for text in texts[1:]
            ],
        ]

    ranked = retrieval.rank_records(
        source, "회계 문제", embed=embed
    )

    assert ranked[0]["id"] == "E02"


def test_explicit_id_priority():
    def embed(texts):
        return [[1.0, 0.0] for _ in texts]

    ranked = retrieval.rank_records(
        records(),
        "신고 전 상의",
        explicit_ids={"E03"},
        embed=embed,
    )

    assert ranked[0]["id"] == "E03"


def test_embedding_failure_fallback():
    def embed(texts):
        raise httpx.ReadTimeout("Timeout")

    ranked = retrieval.rank_records(
        records(), "신고", embed=embed
    )

    assert ranked[0]["id"] == "E01"
    assert len(ranked) == 3


def test_invalid_embedding_fallback():
    ranked = retrieval.rank_records(
        records(),
        "신고",
        embed=lambda texts: [[float("nan")]],
    )

    assert ranked[0]["id"] == "E01"


def test_empty_records_no_embedding():
    def forbidden(texts):
        pytest.fail("Unexpected embedding request")

    assert retrieval.rank_records(
        [], "사건 분석", embed=forbidden
    ) == []


def test_candidate_limit():
    source = [
        {
            "id": f"E{i:02d}",
            "title": "자료",
            "text": f"기록 {i}",
        }
        for i in range(1, 20)
    ]

    def embed(texts):
        assert len(texts) <= 13

        return [
            [1.0, 0.0] for _ in texts
        ]

    ranked = retrieval.rank_records(
        source, "기록", embed=embed
    )

    assert len(ranked) == len(source)


def test_protected_context_not_embedded(monkeypatch):
    context = {
        "chapter": "CH01",
        "evidence": [
            {
                "id": "E01",
                "title": "일정표",
                "body": "신고 전 상의",
            },
            {
                "id": "E02",
                "title": "장부",
                "body": "회계 자료",
            },
            {
                "id": "E30",
                "title": "보호된 증거",
                "body": "PROTECTED_SECRET",
            },
        ],
        "testimonies": [{
            "characterId": "C01",
            "messages": [{
                "question": "면담",
                "answer": "PROTECTED_TRANSCRIPT",
            }],
        }],
        "transcriptsExcluded": True,
    }

    def embed(texts):
        joined = "\n".join(texts)

        assert "PROTECTED_SECRET" not in joined
        assert "PROTECTED_TRANSCRIPT" not in joined

        return [
            [1.0, 0.0] for _ in texts
        ]

    monkeypatch.setattr(retrieval, "_embed", embed)

    selected = grounding.select_context(
        context,
        "신고와 장부",
        hybrid=True,
    )

    assert {
        item["id"] for item in selected["records"]
    } == {"E01", "E02"}



def test_equal_scores_share_rank():
    ranks = retrieval.tied_ranks(
        [0, 1, 2, 3],
        {0: 2.0, 1: 1.0, 2: 1.0, 3: 0.0},
    )

    assert ranks == {
        0: 1,
        1: 2,
        2: 2,
        3: 4,
    }


def test_semantic_candidate_outside_old_pool():
    source = [
        {
            "id": f"E{i:02d}",
            "type": "evidence",
            "title": "기록",
            "text": f"내용 {i}",
        }
        for i in range(1, 9)
    ]

    source.append({
        "id": "E19",
        "type": "evidence",
        "title": "익명 소포",
        "text": "발송인 미기재",
    })

    def embed(texts):
        assert len(texts) == 10

        return [
            [1.0, 0.0],
            *[
                [1.0, 0.0]
                if "익명 소포" in text
                else [0.0, 1.0]
                for text in texts[1:]
            ],
        ]

    ranked = retrieval.rank_records(
        source,
        "우편물",
        embed=embed,
    )

    assert ranked[0]["id"] == "E19"


def test_direct_lookup_skips_embedding():
    def forbidden(texts):
        pytest.fail("Direct lookup called embeddings")

    ranked = retrieval.rank_records(
        records(),
        "E03을 분석해 주세요",
        explicit_ids={"E03"},
        embed=forbidden,
    )

    assert ranked[0]["id"] == "E03"


def test_complex_lookup_keeps_semantic_search():
    called = []

    def embed(texts):
        called.append(True)

        return [
            [1.0, 0.0]
            for _ in texts
        ]

    ranked = retrieval.rank_records(
        records(),
        "E01과 관련된 다른 증거를 찾아주세요.",
        explicit_ids={"E01"},
        embed=embed,
    )

    assert called
    assert ranked[0]["id"] == "E01"
