"""클릭한 물건을 잘라내는 모델의 인터페이스. 실제 SAM 3 연결은 3단계에서 추가한다."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


class NothingSelected(Exception):
    """클릭한 위치에서 물건을 찾지 못했을 때 발생한다."""


@dataclass(frozen=True)
class Segment:
    mask: np.ndarray  # 이미지와 같은 크기의 bool 배열
    box: tuple[int, int, int, int]  # (x0, y0, x1, y1), x1과 y1은 포함하지 않는다
    padding: float = 0.1  # 설명 모델이 맥락을 보도록 잘라낼 때 더하는 여백 비율


class Segmenter(ABC):
    @abstractmethod
    def segment(self, image: np.ndarray, x: int, y: int) -> Segment:
        """image(BGR)에서 (x, y)를 클릭한 물건의 영역을 돌려준다."""


def box_from_mask(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        raise NothingSelected
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def crop_segment(image: np.ndarray, segment: Segment) -> tuple[np.ndarray, tuple[int, int]]:
    """여백을 두고 잘라낸 이미지와, 그 왼쪽 위 모서리의 원본 좌표를 돌려준다."""
    height, width = image.shape[:2]
    x0, y0, x1, y1 = segment.box
    pad_x, pad_y = round((x1 - x0) * segment.padding), round((y1 - y0) * segment.padding)
    left, top = max(0, x0 - pad_x), max(0, y0 - pad_y)
    crop = image[top : min(height, y1 + pad_y), left : min(width, x1 + pad_x)].copy()
    return crop, (left, top)
