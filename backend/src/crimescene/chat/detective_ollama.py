"""Isolated Ollama client for the detective partner."""

import json
import os
import re
from threading import Lock

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_relevance as relevance
from crimescene.chat import detective_intent as intent

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

MODEL = "qwen3:1.7b"
URL = "http://127.0.0.1:11434/api/chat"
MAX_CONTEXT_BYTES = grounding.MAX_CONTEXT_BYTES

_slot = Lock()


class DetectiveChatError(RuntimeError):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


class DetectiveChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    question: str = Field(min_length=1, max_length=300)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Empty question")
        return value


def enabled() -> bool:
    return os.getenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "0"
    ) == "1"


SYSTEM_PROMPT = grounding.SYSTEM_PROMPT

encode = grounding.encode
extract_ids = grounding.extract_ids
select_context = grounding.select_context


def generate_reply(
    context: dict,
    question: str,
    *,
    history: list[dict] | None = None,
) -> dict:
    if not enabled():
        raise DetectiveChatError(
            "동료 형사가 비활성화되어 있습니다.", 503
        )

    history = history or []

    previous = [
        {
            "question": item["question"][:150],
        }
        for item in history[-3:]
    ]

    if context.get("transcriptsExcluded"):
        previous = []

    while previous and len(
        encode(previous).encode("utf-8")
    ) > 1200:
        # Prefer retaining the explicitly selected hypothesis.
        removable = next(
            (
                i for i, item in enumerate(previous)
                if not item["question"].startswith("플레이어 가설 ")
            ),
            None,
        )

        if removable is None:
            previous.pop()
        else:
            previous.pop(removable)

    available_ids = {
        item["id"]
        for item in context.get("evidence", [])
        if item["id"] not in {"E26", "E30"}
    }

    requested_ids = {
        item for item in extract_ids(question)
        if item.startswith("E")
    }

    if len(requested_ids) > 2:
        return {
            "answer": (
                "한 번에 두 개의 증거부터 비교해 보시죠. "
                "어떤 증거가 가장 의심스러운가요?"
            ),
            "evidenceIds": [],
            "model": MODEL,
        }

    if not requested_ids.issubset(available_ids):
        return {
            "answer": (
                "현재 분석할 수 없는 증거가 포함되어 있습니다. "
                "확보한 증거를 기준으로 질문해 주세요."
            ),
            "evidenceIds": [],
            "model": MODEL,
        }

    from crimescene.chat.detective_investigation import (
        try_verified_dialogue_reply,
    )

    dialogue_reply = try_verified_dialogue_reply(
        context, question
    )

    if dialogue_reply is not None:
        return {
            **dialogue_reply,
            "model": MODEL,
        }

    if os.getenv(
        "CRIMESCENE_DETECTIVE_REASONING_V2", "0"
    ) == "1":
        from crimescene.chat import detective_reasoning

        reasoning_reply = detective_reasoning.try_reply(
            context,
            question,
            previous,
        )

        if reasoning_reply is not None:
            return {
                **reasoning_reply,
                "model": MODEL,
            }

    if os.getenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_GRAPH", "0"
    ) == "1":
        from crimescene.chat import detective_observation_graph
        from crimescene.chat import detective_cross_evidence
        from crimescene.chat import detective_claim_verdict

        verdict_reply = detective_claim_verdict.try_reply(
            context,
            question,
            previous,
        )

        if verdict_reply is not None:
            return {
                **verdict_reply,
                "model": MODEL,
            }

        from crimescene.chat import detective_investigation

        investigation_reply = detective_investigation.try_reply(
            context,
            question,
            previous,
        )

        if investigation_reply is not None:
            return {
                **investigation_reply,
                "model": MODEL,
            }

        cross_reply = detective_cross_evidence.try_reply(
            context,
            question,
            previous,
        )

        if cross_reply is not None:
            return {
                **cross_reply,
                "model": MODEL,
            }

        graph_reply = detective_observation_graph.try_reply(
            context,
            question,
        )

        if graph_reply is not None:
            return {
                **graph_reply,
                "model": MODEL,
            }

    if os.getenv(
        "CRIMESCENE_DETECTIVE_REASONING_V2", "0"
    ) == "1":
        from crimescene.chat import detective_collaboration

        collaboration_reply = detective_collaboration.try_reply(
            context,
            question,
            previous,
        )

        if collaboration_reply is not None:
            return {
                **collaboration_reply,
                "model": MODEL,
            }

    direct_reply = intent.try_reply(
        context,
        question,
        previous,
    )

    if direct_reply is not None:
        return {
            **direct_reply,
            "model": MODEL,
        }

    previous_questions = " ".join(
        item["question"] for item in previous[-2:]
    )

    hypothesis = next(
        (
            item["question"]
            for item in previous
            if item["question"].startswith("플레이어 가설 ")
        ),
        "",
    )

    search_question = question

    if hypothesis and re.search(r"가설\s*\d+", question):
        search_question = f"{question} {hypothesis}"

    selected = select_context(
        context, search_question, previous_questions
    )

    if not selected["records"]:
        return {
            "answer": (
                "저도 아직 이 사건을 판단할 만한 자료가 없습니다. "
                "증거와 진술을 하나씩 함께 확인해 보시죠."
            ),
            "evidenceIds": [],
            "model": MODEL,
        }

    if not _slot.acquire(blocking=False):
        raise DetectiveChatError(
            "동료 형사가 다른 요청을 처리 중입니다. "
            "잠시 후 다시 시도해 주세요.", 429
        )

    try:
        if os.getenv(
            "CRIMESCENE_DETECTIVE_HYBRID_RAG", "0"
        ) == "1":
            selected = select_context(
                context,
                search_question,
                previous_questions,
                hybrid=True,
            )

        if os.getenv(
            "CRIMESCENE_DETECTIVE_REASONING_V2", "0"
        ) == "1":
            from crimescene.chat import detective_hypothesis

            hypothesis_reply = detective_hypothesis.try_reply(
                context,
                selected,
                question,
                hypothesis=hypothesis,
            )

            if hypothesis_reply is not None:
                return {
                    **hypothesis_reply,
                    "model": MODEL,
                }

        payload = {
            "model": MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": encode({
                        "investigation": grounding.model_context(
                            selected
                        ),
                        "previousConversation": previous,
                        "question": question,
                    }),
                },
            ],
            "format": grounding.response_schema(
                selected["records"]
            ),
            "stream": False,
            "think": False,
            "keep_alive": "1m",
            "options": {
                "num_ctx": 4096,
                "num_predict": 192,
                "num_thread": 1,
                "temperature": 0.0,
            },
        }

        with httpx.Client(
            timeout=httpx.Timeout(75.0, connect=3.0),
            trust_env=False,
        ) as client:
            response = client.post(URL, json=payload)
            response.raise_for_status()
            data = response.json()

        raw = data["message"]["content"].strip()

        if (
            not data.get("done")
            or data.get("done_reason") == "length"
            or not raw
            or len(raw) > 1500
        ):
            raise DetectiveChatError(
                "수사 기록 분석을 완료하지 못했습니다.",
                502,
            )

        try:
            choice, cited_records = grounding.validate_choice(
                raw, selected, question
            )

        except ValueError:
            raise DetectiveChatError(
                "근거를 검증하지 못했습니다. "
                "질문을 다시 작성해 주세요.",
                502,
            ) from None

        choice, cited_records = relevance.refine_choice(
            choice,
            selected,
            question,
            hypothesis=hypothesis,
        )

        if os.getenv(
            "CRIMESCENE_DETECTIVE_REASONING_V2", "0"
        ) == "1":
            from crimescene.chat.detective_collaboration import (
                align_citations,
            )

            choice, cited_records = align_citations(
                choice, cited_records, question
            )

        answer = grounding.render_reply(
            choice, cited_records
        )

        if hypothesis and re.search(r"가설\s*\d+", question):
            statement = hypothesis.split(":", 1)[-1].strip()

            answer = (
                f"검토 중인 가설(미검증): {statement}\n\n"
                + answer
            )

        ids = sorted({
            item["id"]
            for item in cited_records
            if item["type"] == "evidence"
        })

        return {
            "answer": answer,
            "evidenceIds": ids,
            "model": MODEL,
        }

    except httpx.TimeoutException:
        raise DetectiveChatError(
            "동료 형사의 응답 시간이 초과되었습니다.", 504
        ) from None

    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        raise DetectiveChatError(
            "동료 형사 모델을 사용할 수 없습니다.", 503
        ) from None

    finally:
        _slot.release()
