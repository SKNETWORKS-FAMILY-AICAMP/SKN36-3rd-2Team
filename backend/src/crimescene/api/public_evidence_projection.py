"""Read-only projections of already player-visible documents, not hidden canon."""
import hashlib
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, time

from crimescene.chat.expanded_personas import NAMES
from crimescene.api.public_relationship_projection import (
    public_relationship_status,
    public_relationship_type,
)
from crimescene.scenario.acquisition_policy import AcquisitionPolicy
from crimescene.scenario.document_access import select_authorized_player_documents
from crimescene.scenario.evidence_disclosure import redact_uncollected_evidence_references
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.document import PlayerDocument

VERSION = "case001_1120"
EXCLUDED_IDS = frozenset({"E07", "E26", "E27", "E29", "E30"})
PEOPLE = {**NAMES, "V01": "신기범"}

# Exact lines already used by the public-claim catalog. No admin timeline import.
SCHEDULE = {
    "14:00 거래처 자료 대조": ("14:00", "거래처 자료 대조 예정"),
    "20:10 윤태식 - 신고 전 상의": ("20:10", "윤태식과 신고 전 상의 예정"),
    "21:00 기록실 - 장부 원본 확인 (H)": ("21:00", "기록실 장부 원본 확인 예정"),
}
E20_SCHEDULE = (
    "두 부분: PC 일정 알림(20시대 이사장 면담 예정 한 줄) / "
    "미발송 메일(2016/2026 거래 코드 공통성 암시)"
)
DATE = re.compile(r"(?<!\d)(?P<y>(?:19|20)\d{2})\s*(?:년\s*|[-./])"
                  r"(?P<m>\d{1,2})\s*(?:월\s*|[-./])(?P<d>\d{1,2})(?:일)?(?!\d)")
CLOCK = re.compile(r"(?<!\d)(?P<h>[01]?\d|2[0-3]):(?P<m>[0-5]\d)(?!\d)")
CLOCK_KOREAN = re.compile(r"(?<!\d)(?P<h>[01]?\d|2[0-3])시\s*(?P<m>[0-5]?\d)분(?!\d)")
CLOCK_PREFIX = re.compile(r"^(?:\d{1,2}:\d{2}|\d{1,2}시\s*\d{1,2}분)(?:\s|[-:])")
TIME_HEADING = re.compile(r"^(?:일시|날짜|기록\s*(?:일시|시각|시간)|작성\s*(?:일시|시각|시간)|"
                          r"발생\s*(?:일시|시각|시간)|사건\s*발생\s*(?:일시|시각|시간)|"
                          r"접속\s*(?:일시|시각|시간)|출입\s*(?:일시|시각|시간)|"
                          r"(?:입장|퇴장|이동|촬영|발송|수신|면담)\s*(?:일시|시각|시간))\s*[:：]")
ACTUAL_HEADING = re.compile(r"^(?:사건\s*)?발생\s*(?:일시|시각|시간)\s*[:：]")
PLANNED = re.compile(r"예정|계획")
UNCERTAIN = re.compile(r"추정|미확인|불명|가능성|전후|이전|이후|무렵|아님|오류|취소|"
                       r"\d\s*경(?:\s|$)|[?？~∼～]|부터|까지")
AM_PM = re.compile(r"오전|오후|\b(?:AM|PM)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class PublicRecord:
    title: str
    body: str


def public_evidence_records(resources, policies, state):
    """Reuse player document policy; expose only single-source collected records.

    Django requirements are checked by the endpoint before projecting any item.
    Missing resource metadata fails closed without altering legacy graph behavior.
    """
    if state.case_id != "CASE-001" or state.content_version != VERSION:
        return {}
    documents = getattr(resources, "documents", None)
    evaluator = getattr(resources, "evaluator", None)
    if not isinstance(documents, (tuple, list)) or not isinstance(evaluator, PolicyEvaluator):
        return {}
    if not isinstance(policies, Mapping):
        return {}
    acquired = {eid for eid, item in state.evidence.items() if item.stage in {"found", "resolved"}}
    safe = acquired - EXCLUDED_IDS
    eligible = []
    for doc in documents:
        if not isinstance(doc, PlayerDocument) or len(doc.source_evidence_ids) != 1:
            continue
        eid = doc.source_evidence_ids[0]
        policy = policies.get(eid)
        if (
            eid not in safe or doc.case_id != state.case_id
            or doc.content_version != VERSION or doc.state_version != VERSION
            or doc.family != "evidence" or doc.access_scope != "collected_evidence"
            or doc.protected_fact_ids or doc.required_ending is not None
            or not set(doc.required_evidence).issubset(safe)
            or any(p.split(":")[-1] not in safe for p in doc.required_presentations)
            or "INTERNAL_DRAFT_NOT_PUBLISHED" in doc.required_flags
            or not isinstance(policy, AcquisitionPolicy) or policy.evidence_id != eid
            or not any(route.chapter in state.unlocked_chapters for route in policy.routes)
        ):
            continue
        if hashlib.sha256(doc.body.encode("utf-8")).hexdigest() != doc.content_hash:
            continue
        eligible.append(doc)
    # Only the existing evaluator can authorize a document for the player.
    authorized = {doc.doc_id: doc for doc in select_authorized_player_documents(eligible, state, evaluator)}
    result = defaultdict(list)
    for doc in eligible:
        approved = authorized.get(doc.doc_id)
        if approved is None:
            continue
        result[doc.source_evidence_ids[0]].append(PublicRecord(
            redact_uncollected_evidence_references(approved.title, safe),
            redact_uncollected_evidence_references(approved.content, safe),
        ))
    return {eid: tuple(records) for eid, records in result.items()}


def _lines(records):
    return {line.strip() for record in records for line in record.body.splitlines() if line.strip()}


def public_relationship_candidates(records, visible_ids):
    """Return an exact planned relation and neutral two-person co-mentions.

    Co-mentions are not proof of personal relationships, guilt or actual meetings.
    A line containing hidden or more than two named people is never projected.
    """
    result = []
    for eid, documents in sorted(records.items()):
        if eid in EXCLUDED_IDS:
            continue
        lines = _lines(documents)
        if (eid == "E01" and "20:10 윤태식 - 신고 전 상의" in lines
                and {"C01", "V01"}.issubset(visible_ids)):
            result.append((eid, "C01", "V01", "PLANNED"))
        pairs = set()
        for line in lines:
            if len(line) > 320 or "[비공개 참조]" in line:
                continue
            mentioned = tuple(sorted(pid for pid, name in PEOPLE.items() if name in line))
            if len(mentioned) != 2 or not set(mentioned).issubset(visible_ids):
                continue
            pairs.add(mentioned)
        result.extend((eid, a, b, "CO_MENTION") for a, b in sorted(pairs))
    return tuple(result)


def public_relationship_edges(candidates):
    """Aggregate only candidates whose source evidence was approved by caller."""
    pairs = defaultdict(set)
    planned = set()
    for eid, a, b, kind in candidates:
        pair = tuple(sorted((a, b)))
        pairs[pair].add(eid)
        if kind == "PLANNED":
            planned.add(pair)
    edges = []
    for (a, b), ids in sorted(pairs.items()):
        identity = hashlib.sha256(f"CASE-001:public-record:{a}:{b}".encode()).hexdigest()
        if (a, b) in planned:
            relation = "E01 · 신고 전 상의 예정"
            candidate_kind = "PLANNED"
        else:
            sources = ", ".join(sorted(ids)[:3])
            if len(ids) > 3:
                sources += f" 외 {len(ids) - 3}건"
            relation = f"{sources} · 자료 공동 언급 (관계 미확정)"
            candidate_kind = "CO_MENTION"
        confirmation_status = public_relationship_status(
            "documented_in_game",
            relation,
            candidate_kind=candidate_kind,
        )
        edges.append({
            "id": f"public_{identity}",
            "sourceId": a,
            "targetId": b,
            "relation": relation,
            "relationType": public_relationship_type(
                relation,
                status=confirmation_status,
            ),
            "confirmationStatus": confirmation_status,
            "temporalContext": "UNKNOWN",
            "incidentYear": None,
            "evidenceIds": sorted(ids),
            "statementCharacterIds": [],
            "inferenceRefs": [],
        })
    return tuple(edges)


@dataclass(frozen=True, slots=True)
class PublicTime:
    source_line: str
    label: str
    description: str
    kind: str
    occurred_at: str | None = None
    recorded_at: str | None = None
    clock_time: str | None = None


def _dates(text):
    found = set()
    for match in DATE.finditer(text):
        try:
            found.add(date(int(match["y"]), int(match["m"]), int(match["d"])).isoformat())
        except ValueError:
            return set()
    return found


def _clocks(text):
    # AM/PM and mixed temporal expressions are not guessed as 24h time.
    if AM_PM.search(text):
        return set()
    return {time(int(m["h"]), int(m["m"])).strftime("%H:%M")
            for pattern in (CLOCK, CLOCK_KOREAN) for m in pattern.finditer(text)}


def _schedule_date(record):
    # Only a date explicitly printed in the schedule title/date header.
    # The current game date is not substituted for a missing document date.
    header = [record.title, *(line for line in record.body.splitlines()
                             if re.match(r"^\s*(?:날짜|일자|일시|일정일)\s*[:：]", line))]
    dates = _dates("\n".join(header))
    return next(iter(dates)) if len(dates) == 1 else None


def public_timeline_points(eid, records):
    """Project printed dates/times, distinguishing occurrence from schedules.

    Unknown date or time stays unknown; never use acquisition time as event time.
    Generic document timestamps are record references, not asserted events.
    """
    if eid in EXCLUDED_IDS:
        return ()
    result = {}
    for record in records:
        schedule_day = _schedule_date(record) if eid == "E01" else None
        for line in record.body.splitlines():
            line = line.strip()
            if not line or len(line) > 280 or "[비공개 참조]" in line:
                continue
            if eid == "E01" and line in SCHEDULE:
                clock, description = SCHEDULE[line]
                stamp = f"{schedule_day}T{clock}:00" if schedule_day else None
                label = f"{schedule_day or '날짜 미상'} {clock} · 예정"
                point = PublicTime(line, label, description + " (실제 수행 미확인)",
                                   "PLANNED", recorded_at=stamp, clock_time=clock)
            elif eid == "E20" and line in {
                E20_SCHEDULE,
                "일정 알림: 20시대 이사장 면담 예정.",
            }:
                point = PublicTime(line, "20시대 · 예정", "이사장 면담 예정 (실제 수행 및 정확한 시각 미확인)", "PLANNED")
            else:
                dates, clocks = _dates(line), _clocks(line)
                # Do not treat an arbitrary date mention as an event. Require an
                # explicit timestamp heading, a timestamp-led row, or full date+clock.
                if not (TIME_HEADING.match(line) or CLOCK_PREFIX.match(line) or (dates and clocks)):
                    continue
                if len(dates) > 1 or len(clocks) > 1 or not (dates or clocks):
                    continue
                if UNCERTAIN.search(line):
                    # Uncertain/range rows retain exact text but no synthetic point.
                    continue
                day = next(iter(dates)) if dates else None
                clock = next(iter(clocks)) if clocks else None
                stamp = (f"{day}T{clock}:00" if clock else day) if day else None
                planned = bool(PLANNED.search(line))
                actual_field = ACTUAL_HEADING.match(line)
                # Only a dedicated occurrence field with an exact datetime is
                # classified as such, not an arbitrary sentence about an event.
                remainder = line[actual_field.end():] if actual_field else ""
                remainder = CLOCK_KOREAN.sub("", CLOCK.sub("", DATE.sub("", remainder)))
                actual = bool(actual_field and day and clock and not planned
                              and not remainder.strip(" T,;()[]"))
                kind = "EVENT" if actual else "PLANNED" if planned else "RECORDED"
                label = " ".join(x for x in (day or "날짜 미상", clock) if x)
                label += " · 발생 기록" if actual else " · 예정" if planned else " · 문서 기재"
                point = PublicTime(line, label, line, kind,
                                   occurred_at=stamp if actual else None,
                                   recorded_at=stamp if not actual else None,
                                   clock_time=clock)
            key = (point.source_line, point.label)
            result[key] = point
    # Stable ordering and bounded UI payload. No inference from unprojected lines.
    return tuple(sorted(result.values(), key=lambda p: (
        p.occurred_at or p.recorded_at or "9999", p.clock_time or "99:99", p.source_line
    )))[:24]
