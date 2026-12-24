"""GPU 없이 전체 흐름을 확인하기 위한 가짜 모델. 결과는 실제 물건과 관계없다."""

import json

import cv2
import numpy as np

from app.models.describer import Describer
from app.models.segmenter import Segment, Segmenter, box_from_mask

_WORK_SIZE = 480
_COLOR_TOLERANCE = 12


class FakeSegmenter(Segmenter):
    """클릭한 점과 색이 비슷하게 이어진 영역을 고른다."""

    def segment(self, image: np.ndarray, x: int, y: int) -> Segment:
        height, width = image.shape[:2]
        scale = min(1.0, _WORK_SIZE / max(height, width))
        small = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))))
        small_h, small_w = small.shape[:2]
        seed = (min(int(x * scale), small_w - 1), min(int(y * scale), small_h - 1))

        fill = np.zeros((small_h + 2, small_w + 2), np.uint8)
        tolerance = (_COLOR_TOLERANCE,) * 3
        flags = 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8)
        cv2.floodFill(small, fill, seed, 0, tolerance, tolerance, flags)
        region = fill[1:-1, 1:-1] > 0

        # 배경처럼 너무 넓거나 점처럼 작으면 클릭한 곳 주변을 대신 고른다.
        if region.mean() > 0.5 or region.sum() < 16:
            region = np.zeros_like(region)
            half_w, half_h = max(1, small_w // 10), max(1, small_h // 10)
            region[
                max(0, seed[1] - half_h) : seed[1] + half_h,
                max(0, seed[0] - half_w) : seed[0] + half_w,
            ] = True

        mask = cv2.resize(region.astype(np.uint8), (width, height), interpolation=cv2.INTER_NEAREST)
        mask = mask.astype(bool)
        return Segment(mask=mask, box=box_from_mask(mask))


_COLOR_NAMES = [
    (10, "빨간색"),
    (22, "주황색"),
    (35, "노란색"),
    (85, "초록색"),
    (130, "파란색"),
    (150, "보라색"),
    (170, "분홍색"),
    (180, "빨간색"),
]


def color_name(image: np.ndarray) -> str:
    """이미지 중앙부의 평균 색을 이름으로 바꾼다."""
    height, width = image.shape[:2]
    center = image[height // 4 : max(height // 4 + 1, height * 3 // 4),
                   width // 4 : max(width // 4 + 1, width * 3 // 4)]
    mean = center.reshape(-1, 3).mean(axis=0).astype(np.uint8)
    hue, saturation, value = cv2.cvtColor(mean.reshape(1, 1, 3), cv2.COLOR_BGR2HSV)[0, 0]
    if value < 50:
        return "검은색"
    if saturation < 40:
        return "흰색" if value > 200 else "회색"
    return next(name for limit, name in _COLOR_NAMES if hue < limit)


class FakeDescriber(Describer):
    """색만 보고 정해진 형식의 설명을 만든다."""

    def generate(self, image: np.ndarray, point: tuple[int, int], retry: bool) -> str:
        color = color_name(image)
        return json.dumps(
            {
                "category": "물건",
                "color": color,
                "material": None,
                "features": [],
                "brand_text": None,
                "query": f"{color} 물건",
            },
            ensure_ascii=False,
        )
