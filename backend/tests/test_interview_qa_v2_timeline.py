import pytest

from crimescene.api.public_evidence_projection import (
    E20_SCHEDULE,
    PublicRecord,
    public_timeline_points,
)


@pytest.mark.parametrize(
    "body",
    [
        E20_SCHEDULE,
        "일정 알림: 20시대 이사장 면담 예정.",
    ],
)
def test_schedule_projection_preserves_both_revisions(body):
    points = public_timeline_points(
        "E20",
        (PublicRecord("일정 알림", body),),
    )

    assert len(points) == 1
    assert points[0].kind == "PLANNED"
    assert points[0].occurred_at is None
    assert points[0].clock_time is None


def test_unverified_meeting_not_projected():
    points = public_timeline_points(
        "E20",
        (
            PublicRecord(
                "면담 기록",
                "이사장과 만났다고 추정된다.",
            ),
        ),
    )

    assert points == ()
