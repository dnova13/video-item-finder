"""웹캠 미리보기. 최근 화면만 메모리에 두고, 사용자가 멈춘 화면만 저장한다."""

import logging
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

import cv2

from app.config import WebcamSettings
from app.video.source import FrameSource, VideoReadError

logger = logging.getLogger(__name__)

_START_TIMEOUT = 75  # 카메라 권한 창에 답하는 시간을 포함한다
_IDLE_SECONDS = 5  # 화면을 닫아 요청이 끊기면 카메라를 끈다
_RECENT_FRAMES = 30


@dataclass(frozen=True)
class Preview:
    id: int
    time: float  # 웹캠을 처음 켠 뒤 지난 시간(초)
    jpeg: bytes


class _Run:
    """카메라를 한 번 켜서 끌 때까지의 상태."""

    def __init__(self) -> None:
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.error: str | None = None
        self.last_request = monotonic()


class Webcam:
    def __init__(self, open_source: Callable[[], FrameSource], settings: WebcamSettings) -> None:
        self._open_source = open_source
        self._settings = settings
        self._lock = threading.Lock()
        self._run: _Run | None = None
        self._thread: threading.Thread | None = None
        self._recent: deque[Preview] = deque(maxlen=_RECENT_FRAMES)
        self._base: float | None = None
        self._next_id = 1
        self.video_id: str | None = None  # 멈춘 화면을 모아 두는 영상

    def start(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._recent.clear()
                self._run = _Run()
                self._thread = threading.Thread(
                    target=self._read, args=(self._run,), name="webcam", daemon=True
                )
                self._thread.start()
            run = self._run
        if not run.ready.wait(_START_TIMEOUT):
            run.stop.set()
            raise VideoReadError("카메라가 응답하지 않습니다.")
        if run.error:
            raise VideoReadError(run.error)

    def stop(self) -> None:
        with self._lock:
            run, thread = self._run, self._thread
        if run:
            run.stop.set()
        if thread:
            thread.join(timeout=5)

    def latest(self) -> Preview | None:
        """마지막 화면. 카메라가 꺼져 있으면 None, 도중에 끊겼으면 VideoReadError."""
        run, thread = self._run, self._thread
        if run is None or thread is None:
            return None
        run.last_request = monotonic()
        if run.error:
            raise VideoReadError(run.error)
        if not thread.is_alive() or not self._recent:
            return None
        return self._recent[-1]

    def find(self, frame_id: int) -> Preview | None:
        """사용자가 보고 멈춘 바로 그 화면을 찾는다."""
        return next((frame for frame in list(self._recent) if frame.id == frame_id), None)

    def _read(self, run: _Run) -> None:
        try:
            with self._open_source() as source:
                started = monotonic()
                if self._base is None:
                    self._base = started
                offset = started - self._base
                run.last_request = started
                for frame in source.frames(self._settings.preview_fps):
                    if run.stop.is_set() or monotonic() - run.last_request > _IDLE_SECONDS:
                        break
                    ok, encoded = cv2.imencode(
                        ".jpg", frame.image, [cv2.IMWRITE_JPEG_QUALITY, 92]
                    )
                    if not ok:
                        continue
                    self._recent.append(
                        Preview(self._next_id, offset + frame.time, encoded.tobytes())
                    )
                    self._next_id += 1
                    run.ready.set()
        except VideoReadError as error:
            run.error = str(error)
        except Exception:
            logger.exception("웹캠 오류")
            run.error = "웹캠을 읽지 못했습니다. 서버 로그를 확인해 주세요."
        finally:
            run.ready.set()
