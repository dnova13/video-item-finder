"""테스트 영상을 코드로 만든다. python -m tests.video_factory out.mp4 로 파일만 만들 수도 있다."""

import sys
from pathlib import Path

import cv2
import numpy as np

SIZE = (640, 360)
FPS = 20


def pattern(seed: int) -> np.ndarray:
    """서로 뚜렷하게 다른 화면: 배경색과 도형을 씨앗값으로 정한다."""
    rng = np.random.default_rng(seed)
    hue = (seed * 36) % 180
    background = cv2.cvtColor(np.uint8([[[hue, 180, 200]]]), cv2.COLOR_HSV2BGR)[0, 0]
    image = np.full((SIZE[1], SIZE[0], 3), background, np.uint8)
    for _ in range(12):
        x, y = int(rng.integers(0, SIZE[0] - 120)), int(rng.integers(0, SIZE[1] - 90))
        color = tuple(int(value) for value in rng.integers(0, 256, 3))
        cv2.rectangle(image, (x, y), (x + 100, y + 70), color, -1)
    return image


def hold(image: np.ndarray, seconds: float) -> list[np.ndarray]:
    return [image] * round(seconds * FPS)


def blur(image: np.ndarray, sigma: float = 4) -> np.ndarray:
    return cv2.GaussianBlur(image, (0, 0), sigma)


def dissolve(a: np.ndarray, b: np.ndarray, seconds: float) -> list[np.ndarray]:
    count = round(seconds * FPS)
    return [cv2.addWeighted(a, 1 - i / count, b, i / count, 0) for i in range(1, count)]


def write_video(path: Path, frames: list[np.ndarray]) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, SIZE)
    assert writer.isOpened(), "테스트 영상을 만들 수 없습니다."
    for frame in frames:
        # 큰 이미지의 일부를 가리키는 배열은 인코더가 범위 밖을 읽을 수 있어 복사해 넘긴다.
        writer.write(np.ascontiguousarray(frame))
    writer.release()
    return path


def five_scenes() -> list[np.ndarray]:
    """장면 5개. 세 번째 장면은 화면이 6초 동안 멈춰 있다."""
    frames: list[np.ndarray] = []
    for seed, seconds in enumerate([2, 2, 6, 2, 2]):
        frames += hold(pattern(seed), seconds)
    return frames


if __name__ == "__main__":
    print(write_video(Path(sys.argv[1]), five_scenes()))
