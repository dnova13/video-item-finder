"""영상 입력. 파일과 웹캠이 같은 인터페이스를 쓴다."""

import subprocess
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

import cv2
import numpy as np


CAMERA_ERROR = (
    "카메라를 열 수 없습니다. 카메라 연결과 사용 권한을 확인해 주세요. "
    "맥은 시스템 설정 > 개인정보 보호 및 보안 > 카메라에서 바꿀 수 있습니다."
)


class VideoReadError(Exception):
    """영상을 열거나 읽을 수 없을 때 발생한다."""


@dataclass(frozen=True)
class Frame:
    time: float  # 영상 시작부터의 시간(초)
    image: np.ndarray  # BGR 이미지


class FrameSource(ABC):
    """프레임을 시간 순서로 내보내는 입력."""

    @property
    @abstractmethod
    def duration(self) -> float | None:
        """전체 길이(초). 웹캠처럼 끝을 알 수 없으면 None."""

    @abstractmethod
    def frames(self, sample_fps: float) -> Iterator[Frame]:
        """1초에 최대 sample_fps장의 프레임을 내보낸다."""

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> "FrameSource":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class FileSource(FrameSource):
    def __init__(self, path: Path) -> None:
        self._capture = cv2.VideoCapture(str(path))
        if not self._capture.isOpened():
            self._capture.release()
            raise VideoReadError("동영상을 열 수 없습니다. 파일 형식을 확인해 주세요.")
        fps = self._capture.get(cv2.CAP_PROP_FPS)
        self._fps = fps if fps > 0 else 30.0
        count = self._capture.get(cv2.CAP_PROP_FRAME_COUNT)
        self._duration = count / self._fps if count > 0 else None

    @property
    def duration(self) -> float | None:
        return self._duration

    def frames(self, sample_fps: float) -> Iterator[Frame]:
        interval = 1 / sample_fps
        next_time = 0.0
        last_time = -1.0
        index = 0
        # grab은 이미지 변환을 건너뛰므로 필요 없는 프레임을 빠르게 넘긴다.
        while self._capture.grab():
            # 프레임 간격이 일정하지 않은 영상도 있어 영상에 기록된 시간을 우선 쓴다.
            time = self._capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if time <= last_time:
                time = max(index / self._fps, last_time + 1 / self._fps)
            last_time = time
            index += 1
            if time + 1e-6 < next_time:
                continue
            ok, image = self._capture.retrieve()
            if not ok:
                continue
            next_time = time + interval
            yield Frame(time, image)
        if index == 0:
            raise VideoReadError("동영상에서 화면을 읽을 수 없습니다.")
        # 헤더에 적힌 길이가 없으면 실제로 읽은 시간으로 채운다.
        if self._duration is None:
            self._duration = last_time + 1 / self._fps

    def close(self) -> None:
        self._capture.release()


class WebcamSource(FrameSource):
    """컴퓨터에 연결된 카메라. 닫을 때까지 끝나지 않는다."""

    def __init__(self, device: int = 0) -> None:
        if sys.platform == "darwin":
            self._request_permission(device)
        self._capture = cv2.VideoCapture(device)
        if not self._capture.isOpened():
            self._capture.release()
            raise VideoReadError(CAMERA_ERROR)

    @staticmethod
    def _request_permission(device: int) -> None:
        try:
            done = subprocess.run(
                [sys.executable, "-m", "app.video.camera_permission", str(device)],
                cwd=Path(__file__).resolve().parents[2],
                capture_output=True,
                timeout=60,
            )
        except subprocess.TimeoutExpired as error:
            raise VideoReadError(CAMERA_ERROR) from error
        if done.returncode != 0:
            raise VideoReadError(CAMERA_ERROR)

    @property
    def duration(self) -> float | None:
        return None

    def frames(self, sample_fps: float) -> Iterator[Frame]:
        interval = 1 / sample_fps
        start = monotonic()
        next_time = 0.0
        while self._capture.grab():
            time = monotonic() - start
            if time < next_time:
                continue
            ok, image = self._capture.retrieve()
            if not ok:
                continue
            next_time = time + interval
            yield Frame(time, image)
        raise VideoReadError("카메라 연결이 끊겼습니다.")

    def close(self) -> None:
        self._capture.release()
