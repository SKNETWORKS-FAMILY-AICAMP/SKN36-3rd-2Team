"""SC-0202 server-owned fund gap puzzle."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

PUZZLE_FLAG = "ACT_FUND_GAP_PUZZLE_VERIFIED"
INFERENCE_FLAG = "INF_2016_FUND_GAP"

REQUIRED_EVIDENCE = frozenset({"E12", "E13"})


class FundGapRow(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
    )

    rowId: str = Field(
        pattern=r"^[A-Za-z0-9_-]{1,40}$"
    )

    transactionCode: str = Field(
        min_length=1,
        max_length=80,
    )

    ledgerAmount: int = Field(
        ge=0,
        le=10**12,
    )

    noticeAmount: int = Field(
        ge=0,
        le=10**12,
    )


class FundGapPuzzle(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
    )

    schema_version: int = Field(ge=1, le=1)

    case_id: Literal["CASE-001"]

    content_version: Literal["case001_1120"]

    scene_id: Literal["SC-0202"]

    release_version: str = Field(
        pattern=r"^v[0-9]+\.[0-9]+\.[0-9]+$"
    )

    rows: tuple[FundGapRow, ...] = Field(
        min_length=2,
        max_length=64,
    )

    @model_validator(mode="after")
    def validate_rows(self):

        ids = [row.rowId for row in self.rows]

        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate puzzle row")

        if not self.correct_rows:
            raise ValueError("Puzzle has no discrepancy")

        return self

    @property
    def correct_rows(self) -> frozenset[str]:

        return frozenset(
            row.rowId
            for row in self.rows
            if row.ledgerAmount != row.noticeAmount
        )

    def verify(self, selected: list[str]) -> bool:

        ids = set(selected)

        if not ids or len(ids) != len(selected):
            raise ValueError("Invalid row selection")

        valid_ids = {
            row.rowId
            for row in self.rows
        }

        if not ids.issubset(valid_ids):
            raise ValueError("Unknown puzzle row")

        # 일부 정답 또는 정답 외 행을 함께 선택하면 실패.
        return ids == self.correct_rows
