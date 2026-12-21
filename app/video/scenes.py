"""바뀐 장면을 나누고 구간마다 가장 선명한 화면을 고른다. AI는 쓰지 않는다."""

from collections.abc import Iterable, Iterator

import cv2
import numpy as np

from app.config import SceneSettings
from app.video.source import Frame

_SIGNATURE_SIZE = (64, 36)
_SHARPNESS_WIDTH = 640


def signature(image: np.ndarray) -> np.ndarray:
    """잡음과 작은 흔들림에 둔감하도록 줄인 비교용 이미지."""
    small = cv2.resize(image, _SIGNATURE_SIZE, interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(small, (3, 3), 0).astype(np.float32) / 255


def difference(a: np.ndarray, b: np.ndarray) -> float:
    """두 비교용 이미지의 평균 차이 (0: 같음, 1: 정반대)."""
    return float(np.mean(np.abs(a - b)))


def _gray(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    if width > _SHARPNESS_WIDTH:
        size = (_SHARPNESS_WIDTH, max(1, round(height * _SHARPNESS_WIDTH / width)))
        image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


class _Segment:
    """한 구간에서 가장 선명한 프레임 1장만 기억한다."""

    def __init__(self, blank_std: float) -> None:
        self._blank_std = blank_std
        self._best_score = -1.0
        self.best: Frame | None = None

    def add(self, frame: Frame) -> None:
        gray = _gray(frame.image)
        # 페이드 중간의 검은 화면처럼 찾을 물건이 없는 단색 화면은 후보에서 뺀다.
        if float(gray.std()) < self._blank_std:
            return
        score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if score > self._best_score:
            self._best_score = score
            self.best = frame


def select_scenes(frames: Iterable[Frame], settings: SceneSettings) -> Iterator[Frame]:
    """구간마다 대표 프레임을 하나씩 시간 순서로 내보낸다.

    구간의 기준 화면과 달라지면 바로 나누지 않고 전환이 끝나기를 기다린다.
    그래서 화면이 겹치며 바뀌는 중간 프레임은 별도 장면이 되지 않는다.
    """
    segment = _Segment(settings.blank_std)
    anchor: np.ndarray | None = None
    previous: tuple[Frame, np.ndarray] | None = None
    transition: _Segment | None = None
    transition_start = 0.0

    for frame in frames:
        current = signature(frame.image)
        if anchor is None or previous is None:
            anchor = current
            segment.add(frame)
        elif difference(current, anchor) <= settings.change_threshold:
            # 번쩍임처럼 잠깐 달라졌다가 돌아온 경우도 같은 구간으로 본다.
            segment.add(frame)
            transition = None
        else:
            was_changing = transition is not None
            if transition is None:
                transition = _Segment(settings.blank_std)
                transition_start = frame.time
            transition.add(frame)

            started: _Segment | None = None
            if difference(current, previous[1]) <= settings.stable_threshold:
                started = _Segment(settings.blank_std)
                if was_changing:
                    started.add(previous[0])
                started.add(frame)
            elif frame.time - transition_start >= settings.max_transition_seconds:
                started = transition

            if started is not None:
                if segment.best is not None:
                    yield segment.best
                segment, anchor, transition = started, current, None
        previous = (frame, current)

    if segment.best is not None:
        yield segment.best
