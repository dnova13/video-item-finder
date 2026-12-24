import json

import cv2
import numpy as np
import pytest

from app.config import ModelSettings
from app.models.describer import Describer, PersonSelected, describe, parse_description
from app.models.fake import FakeDescriber, FakeSegmenter, color_name
from app.models.manager import ModelManager
from app.models.segmenter import crop_segment

VALID = {
    "category": "스탠드 조명",
    "color": "검은색",
    "material": "금속",
    "features": ["집게형", "관절 조절"],
    "brand_text": None,
    "query": "검은색 금속 집게형 스탠드 조명",
}


class Scripted(Describer):
    """정해 둔 응답을 차례로 돌려준다."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.retries: list[bool] = []

    def generate(self, image, point, retry):
        self.retries.append(retry)
        return self.answers.pop(0)


IMAGE = np.zeros((10, 10, 3), np.uint8)


def test_올바른_설명을_읽는다():
    assert parse_description(json.dumps(VALID, ensure_ascii=False)).to_dict() == VALID


@pytest.mark.parametrize(
    ("query", "expected"),
    [("초록색 공 쇼핑 검색", "초록색 공"), ("쇼핑 카트", "쇼핑 카트"), ("쇼핑", "쇼핑")],
)
def test_검색어_끝의_군말을_뗀다(query, expected):
    assert parse_description(json.dumps({**VALID, "query": query})).query == expected


def test_코드_블록으로_감싼_응답도_읽는다():
    text = "```json\n" + json.dumps(VALID, ensure_ascii=False) + "\n```"
    assert parse_description(text).query == VALID["query"]


@pytest.mark.parametrize(
    "broken",
    [
        "설명할 수 없습니다",
        "{category: 조명}",
        json.dumps([VALID]),
        json.dumps({**VALID, "query": " "}),
        json.dumps({**VALID, "features": "집게형"}),
        json.dumps({key: value for key, value in VALID.items() if key != "brand_text"}),
    ],
)
def test_형식이_틀리면_오류(broken):
    with pytest.raises(ValueError):
        parse_description(broken)


def test_사람이면_설명하지_않는다():
    with pytest.raises(PersonSelected):
        describe(Scripted('{"is_person": true}'), IMAGE, (0, 0))


def test_형식이_틀리면_한_번만_다시_요청한다():
    model = Scripted("잘못된 답", json.dumps(VALID, ensure_ascii=False))
    assert describe(model, IMAGE, (0, 0)).category == "스탠드 조명"
    assert model.retries == [False, True]


def test_두_번_틀리면_직접_입력으로_넘긴다():
    model = Scripted("잘못된 답", "또 잘못된 답", "쓰이면 안 되는 답")
    assert describe(model, IMAGE, (0, 0)) is None
    assert len(model.retries) == 2


def test_가짜_모델은_클릭한_사각형을_잘라낸다():
    image = np.full((360, 640, 3), (200, 200, 200), np.uint8)
    cv2.rectangle(image, (100, 80), (299, 179), (0, 0, 255), -1)
    segment = FakeSegmenter().segment(image, 150, 120)
    x0, y0, x1, y1 = segment.box
    assert abs(x0 - 100) <= 2 and abs(y0 - 80) <= 2 and abs(x1 - 300) <= 2 and abs(y1 - 180) <= 2
    crop, (left, top) = crop_segment(image, segment)
    assert left < 100 and top < 80
    description = parse_description(FakeDescriber().generate(crop, (0, 0), retry=False))
    assert description.query == "빨간색 물건"


def test_가짜_모델은_배경을_누르면_주변만_고른다():
    image = np.full((360, 640, 3), 128, np.uint8)
    x0, y0, x1, y1 = FakeSegmenter().segment(image, 320, 180).box
    assert x0 < 320 < x1 and y0 < 180 < y1
    assert (x1 - x0) * (y1 - y0) < 640 * 360 / 4


def test_색_이름():
    assert color_name(np.zeros((4, 4, 3), np.uint8)) == "검은색"
    assert color_name(np.full((4, 4, 3), 255, np.uint8)) == "흰색"
    assert color_name(np.full((4, 4, 3), (255, 0, 0), np.uint8)) == "파란색"


def test_모델은_처음_쓸_때_한_번만_불러온다():
    created = []

    def factory():
        created.append(1)
        return FakeSegmenter()

    manager = ModelManager(ModelSettings(), segmenter_factory=factory)
    assert created == []
    assert manager.segmenter() is manager.segmenter()
    assert created == [1]


def test_지원하지_않는_모델_설정은_거절():
    with pytest.raises(ValueError):
        ModelSettings(backend="unknown")
