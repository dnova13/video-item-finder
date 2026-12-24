"""물건 설명을 만드는 모델의 인터페이스와 응답 검사. 실제 Qwen 연결은 3단계에서 추가한다."""

import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# 사람을 선택하면 모델이 설명 대신 이 키만 담아 답하게 한다.
PERSON_KEY = "is_person"
MAX_QUERY_LENGTH = 200


class ModelError(Exception):
    """모델을 실행하지 못했을 때 발생한다. 메시지는 사용자에게 그대로 보여준다."""


class PersonSelected(Exception):
    """사람을 선택했을 때 발생한다. 사람에 대한 설명은 만들지 않는다."""


@dataclass(frozen=True)
class ItemDescription:
    category: str
    color: str | None
    material: str | None
    features: list[str]
    brand_text: str | None  # 화면에 실제로 보이는 글자만
    query: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Describer(ABC):
    @abstractmethod
    def generate(self, image: np.ndarray, point: tuple[int, int], retry: bool) -> str:
        """잘라낸 이미지(BGR)에서 point(x, y)에 있는 물건의 설명 JSON 문자열을 만든다.

        retry가 True면 앞선 응답의 형식이 틀렸다는 뜻이다. 형식을 더 엄격히 요구할 수 있다.
        """


def _optional_text(data: dict, key: str) -> str | None:
    value = data[key]
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{key}는 문자열 또는 null이어야 합니다.")
    return value.strip() or None


def _clean_query(query: str) -> str:
    """작은 모델이 검색어 끝에 붙이는 "쇼핑 검색" 같은 말을 뗀다."""
    return re.sub(r"(?:\s+(?:쇼핑|검색))+$", "", query.strip())[:MAX_QUERY_LENGTH]


def parse_description(text: str) -> ItemDescription:
    """모델 응답을 검사한다. 형식이 틀리면 ValueError, 사람이면 PersonSelected."""
    # 모델이 ```json 코드 블록으로 감싸 답하는 경우가 많아 그 표시만 벗긴다.
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(body)
    except json.JSONDecodeError as error:
        raise ValueError(f"JSON을 읽을 수 없습니다: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("JSON 객체가 아닙니다.")
    if data.get(PERSON_KEY) is True:
        raise PersonSelected

    missing = {"category", "color", "material", "features", "brand_text", "query"} - data.keys()
    if missing:
        raise ValueError(f"빠진 항목: {', '.join(sorted(missing))}")
    category, query = data["category"], data["query"]
    if not isinstance(category, str) or not category.strip():
        raise ValueError("category가 비어 있습니다.")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query가 비어 있습니다.")
    features = data["features"]
    if not isinstance(features, list) or not all(isinstance(item, str) for item in features):
        raise ValueError("features는 문자열 목록이어야 합니다.")
    return ItemDescription(
        category=category.strip(),
        color=_optional_text(data, "color"),
        material=_optional_text(data, "material"),
        features=[item.strip() for item in features if item.strip()],
        brand_text=_optional_text(data, "brand_text"),
        query=_clean_query(query),
    )


def describe(
    describer: Describer, image: np.ndarray, point: tuple[int, int]
) -> ItemDescription | None:
    """형식이 틀리면 한 번 다시 요청한다. 또 틀리면 None을 돌려 사용자가 직접 입력하게 한다."""
    for attempt in range(2):
        text = describer.generate(image, point, retry=attempt > 0)
        try:
            return parse_description(text)
        except ValueError as error:
            logger.warning("설명 형식 오류 (%d번째): %s", attempt + 1, error)
    return None
