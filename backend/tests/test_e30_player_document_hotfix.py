import pytest
from crimescene.api.e30_player_document import project_e30_player_document

SCENE = """**트리거:** 내부 조건
**서미란:** “승인된 면담 대사”
**백서윤(서면 진술):** “이번에는 제 진술을 제 뜻대로 남기겠습니다.”
**수사관:** “면담 종료”
**결과:** 내부 엔딩 조건"""


def test_only_approved_statement_is_exposed():
    title, body = project_e30_player_document(SCENE)
    assert title == "백서윤 본인 동의 최종 진술"
    assert body == "이번에는 제 진술을 제 뜻대로 남기겠습니다."
    assert "트리거" not in body and "결과" not in body


@pytest.mark.parametrize("raw", ["raw private script", SCENE + "\n" + SCENE,
    "**백서윤(서면 진술):** “결과: 내부 정보”"])
def test_unrecognized_or_ambiguous_content_is_rejected(raw):
    with pytest.raises(ValueError):
        project_e30_player_document(raw)
