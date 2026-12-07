"""Session-scoped lexical and semantic retrieval."""

import logging
import math
import re
from collections import Counter

import httpx


EMBED_URL = "http://127.0.0.1:11434/api/embed"
EMBED_MODEL = "bge-m3"
MAX_SEMANTIC_CANDIDATES = 12
RRF_K = 60


def tokenize(text: str) -> list[str]:
    tokens = re.findall(
        r"[가-힣]+|[a-z0-9]+",
        text.lower(),
    )

    result = []

    for token in tokens:
        result.append(token)

        # Korean character bigrams improve particle matching.
        if re.fullmatch(r"[가-힣]+", token):
            result.extend(
                token[i:i + 2]
                for i in range(len(token) - 1)
            )

    return result


def record_text(record: dict) -> str:
    return "\n".join([
        record["title"],
        record.get("question", ""),
        record["text"],
    ])


def bm25(
    documents: list[str],
    query: str,
) -> list[float]:

    if not documents:
        return []

    corpus = [
        Counter(tokenize(document))
        for document in documents
    ]

    lengths = [
        sum(document.values())
        for document in corpus
    ]

    avgdl = max(
        sum(lengths) / len(lengths), 1.0
    )

    query_terms = set(tokenize(query))

    document_frequency = Counter(
        term
        for document in corpus
        for term in document
        if term in query_terms
    )

    scores = []

    for document, length in zip(corpus, lengths):
        score = 0.0

        for term in query_terms:
            tf = document.get(term, 0)

            if not tf:
                continue

            df = document_frequency[term]

            idf = math.log(
                1 + (len(corpus) - df + 0.5) / (df + 0.5)
            )

            denominator = (
                tf + 1.5 * (0.25 + 0.75 * length / avgdl)
            )

            score += idf * tf * 2.5 / denominator

        scores.append(score)

    return scores


def _embed(texts: list[str]) -> list[list[float]]:
    with httpx.Client(
        timeout=httpx.Timeout(8.0, connect=1.0),
        trust_env=False,
    ) as client:
        response = client.post(
            EMBED_URL,
            json={
                "model": EMBED_MODEL,
                "input": texts,
                "truncate": False,
            },
        )
        response.raise_for_status()

        return response.json()["embeddings"]


def cosine(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        raise ValueError("Invalid embedding dimensions")

    left_norm = math.sqrt(sum(v * v for v in left))
    right_norm = math.sqrt(sum(v * v for v in right))

    if not left_norm or not right_norm:
        raise ValueError("Invalid embedding norm")

    value = (
        sum(a * b for a, b in zip(left, right))
        / (left_norm * right_norm)
    )

    if not math.isfinite(value):
        raise ValueError("Non-finite similarity")

    return value


logger = logging.getLogger(__name__)


def tied_ranks(indices, scores):
    """Assign identical ranks to equal scores."""

    ordered = sorted(
        indices,
        key=lambda index: scores[index],
        reverse=True,
    )

    result = {}
    previous = None
    rank = 0

    for position, index in enumerate(ordered, 1):
        score = scores[index]

        if previous is None or not math.isclose(
            score, previous,
            rel_tol=1e-9,
            abs_tol=1e-12,
        ):
            rank = position

        result[index] = rank
        previous = score

    return result


def direct_lookup(question: str) -> bool:
    """Skip embeddings only for a simple evidence-ID lookup."""

    return bool(re.fullmatch(
        r"\s*E\d{2}(?:을|를|은|는)?\s*"
        r"(?:분석|검토|설명|요약)"
        r"(?:해\s*(?:주세요|줘|주십시오)|하세요)?"
        r"[.!?]?\s*",
        question,
        flags=re.IGNORECASE,
    ))


def rank_records(
    records: list[dict],
    question: str,
    previous_questions: str = "",
    *,
    explicit_ids: set[str] | None = None,
    embed=None,
) -> list[dict]:
    """Rank only records already authorized by the caller."""

    if not records:
        return []

    explicit_ids = explicit_ids or set()
    documents = [record_text(r) for r in records]

    current = bm25(documents, question)
    previous = bm25(documents, previous_questions)

    lexical = sorted(
        range(len(records)),
        key=lambda i: (
            records[i]["id"] in explicit_ids,
            current[i] + 0.15 * previous[i],
        ),
        reverse=True,
    )

    # Keep at least one candidate per explicitly requested ID.
    anchors = []

    for record_id in sorted(explicit_ids):
        match = next(
            (
                i for i in lexical
                if records[i]["id"] == record_id
            ),
            None,
        )

        if match is not None:
            anchors.append(match)

    lexical = list(dict.fromkeys(anchors + lexical))

    # Explicit simple lookups do not need semantic search.
    if len(explicit_ids) == 1 and anchors and direct_lookup(question):
        return [records[i] for i in lexical]

    pool = lexical[:MAX_SEMANTIC_CANDIDATES]

    if len(pool) < 2:
        return [records[i] for i in lexical]

    try:
        vectors = (embed or _embed)(
            [question] + [documents[i] for i in pool]
        )

        if len(vectors) != len(pool) + 1:
            raise ValueError("Embedding count mismatch")

        similarities = {
            index: cosine(vectors[0], vector)
            for index, vector in zip(pool, vectors[1:])
        }

        semantic = sorted(
            pool,
            key=similarities.__getitem__,
            reverse=True,
        )

    except (
        httpx.HTTPError,
        KeyError,
        ValueError,
        TypeError,
        OverflowError,
    ) as exc:
        # Never log player questions or evidence content.
        logger.warning(
            "DETECTIVE_EMBED_FALLBACK error=%s",
            type(exc).__name__,
        )
        return [records[i] for i in lexical]

    lexical_scores = {
        index: current[index] + 0.15 * previous[index]
        for index in pool
    }

    lexical_rank = tied_ranks(
        pool, lexical_scores
    )

    semantic_rank = tied_ranks(
        semantic, similarities
    )

    fused = sorted(
        pool,
        key=lambda i: (
            1 / (RRF_K + lexical_rank[i])
            + 1 / (RRF_K + semantic_rank[i])
        ),
        reverse=True,
    )

    ordered = list(dict.fromkeys(
        anchors + fused + lexical
    ))

    return [records[i] for i in ordered]
