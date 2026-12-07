"""Source-anchored public observations for CASE-001.

Catalog entries are not hidden truth. They become usable only
when their exact source text is present in player-visible records.
"""

from dataclasses import dataclass

from crimescene.chat import detective_grounding as grounding


@dataclass(frozen=True, slots=True)
class Claim:
    id: str
    evidence_id: str
    quote: str
    observation: str
    topics: tuple[str, ...]
    status: str
    task: str


CATALOG = (
    Claim(
        "PC-001", "E01",
        "14:00 거래처 자료 대조",
        "거래처 자료 대조가 일정에 기록되어 있습니다.",
        ("거래", "자료 대조"),
        "PLANNED",
        "거래처 자료 대조의 실제 수행 여부와 대조 대상을 확인",
    ),
    Claim(
        "PC-002", "E01",
        "20:10 윤태식 - 신고 전 상의",
        "윤태식과 신고 전 상의가 예정되어 있습니다.",
        ("신고", "윤태식", "상의", "20시대"),
        "PLANNED",
        "상의의 실제 시각, 내용, 독립적인 확인 자료 확보",
    ),
    Claim(
        "PC-003", "E01",
        "21:00 기록실 - 장부 원본 확인 (H)",
        "장부 원본 확인이 예정되어 있습니다.",
        ("장부", "기록실", "H"),
        "PLANNED",
        "장부 원본 확인 여부와 H의 신원 확인",
    ),
    Claim(
        "PC-004", "E01",
        "비고: H는 원본에 기재된 별칭이며 실명·전화번호는 "
        "이 일정표만으로 확인할 수 없다. "
        "본관 내부 기록실 약속은 예정 사항이다.",
        "H의 신원과 기록실 약속의 실제 수행 여부는 미확인입니다.",
        ("H", "신원", "기록실"),
        "LIMITATION",
        "H의 별칭과 실제 인물을 연결하는 독립적인 자료 확보",
    ),
    Claim(
        "PC-005", "E11",
        "최종본에서 지워진 이름 자리와 원본 단체사진 대조",
        "앨범 최종본에서 지워진 이름과 원본 사진을 대조할 수 있습니다.",
        ("앨범", "이름", "사진", "삭제"),
        "DOCUMENTED",
        "삭제된 이름의 신원과 삭제 경위를 확인",
    ),
    Claim(
        "PC-006", "E19",
        "과거 자료가 신기범에게 재전달. 발송인 칸 미기재. "
        "[비공개 참조]과 같은 서식",
        "과거 자료가 재전달됐지만 발송인이 기재되지 않았습니다.",
        ("과거 자료", "발송인", "소포"),
        "DOCUMENTED",
        "재전달된 자료의 내용과 발송 경로를 확인",
    ),
    Claim(
        "PC-007", "E20",
        "두 부분: PC 일정 알림(20시대 이사장 면담 예정 한 줄) / "
        "미발송 메일(2016/2026 거래 코드 공통성 암시)",
        "20시대 이사장 면담 예정이 기록되어 있습니다.",
        ("이사장", "면담", "20시대"),
        "PLANNED",
        "이사장 면담의 실제 시각과 수행 여부를 확인",
    ),
    Claim(
        "PC-008", "E20",
        "두 부분: PC 일정 알림(20시대 이사장 면담 예정 한 줄) / "
        "미발송 메일(2016/2026 거래 코드 공통성 암시)",
        "2016년과 2026년 거래 코드의 공통성이 암시됩니다.",
        ("거래", "거래 코드", "2016", "2026"),
        "INDICATION",
        "두 연도의 실제 거래 코드와 공통 항목을 비교",
    ),
)


def collect(context: dict) -> tuple[Claim, ...]:
    available = set()

    for record in grounding.collect_records(context):
        if record["type"] != "evidence":
            continue

        if record["id"] in grounding.PROTECTED_IDS:
            continue

        available.update(
            (record["id"], line.strip())
            for line in record["text"].splitlines()
            if line.strip()
        )

    # Match a complete source line, never a partial substring.
    return tuple(
        claim for claim in CATALOG
        if (claim.evidence_id, claim.quote) in available
    )



def collect_extended(context: dict) -> tuple[Claim, ...]:
    """Index all authorized evidence, including uncatalogued records.

    Raw observations are not semantically verified propositions.
    """

    from hashlib import sha256

    approved = collect(context)

    covered = {
        (claim.evidence_id, claim.quote)
        for claim in approved
    }

    result = list(approved)

    stop = {
        "증거", "기록", "자료", "내용", "확인",
        "관련", "현재", "사건", "문서", "원본",
        "최종", "부분", "대상", "정보", "제목",
    }

    for record in grounding.collect_records(context):
        if record["type"] != "evidence":
            continue

        eid = record["id"]

        if eid in grounding.PROTECTED_IDS:
            continue

        # Preserve full source segments instead of extracting
        # isolated sentences that might lose their conditions.
        text = record["text"].strip()

        if not text:
            continue

        # Fully catalogued segments need no raw duplicate.
        lines = {
            line.strip()
            for line in text.splitlines()
            if line.strip()
        }

        if lines and all(
            (eid, line) in covered for line in lines
        ):
            continue

        identity = sha256(
            (eid + "\0" + text).encode("utf-8")
        ).hexdigest()

        topics = tuple(sorted(
            term for term in grounding.terms(text)
            if term not in stop
            and (
                not term.isdigit()
                or len(term) == 4
            )
        )[:40])

        result.append(
            Claim(
                id="RAW-" + identity,
                evidence_id=eid,
                quote=text,
                observation=(
                    "공개 기록 원문입니다. "
                    "실제 행위나 인과관계는 별도 검증이 필요합니다."
                ),
                topics=topics,
                status="RAW_RECORD",
                task=(
                    f"{eid} 기록의 작성 주체와 시점, "
                    "다른 기록과 대조할 수 있는 항목 확인"
                ),
            )
        )

    return tuple(result)
