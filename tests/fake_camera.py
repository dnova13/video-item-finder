"""실제 카메라를 켜지 않고 웹캠 흐름을 확인하기 위한 입력."""

import time

from app.video.source import Frame, FrameSource, VideoReadError
from tests.video_factory import pattern


class FakeCamera(FrameSource):
    """0.5초마다 화면이 바뀐다."""

    opened = 0

    def __init__(self):
        type(self).opened += 1

    @property
    def duration(self):
        return None

    def frames(self, sample_fps):
        start = time.monotonic()
        while True:
            now = time.monotonic() - start
            yield Frame(now, pattern(int(now * 2) % 5))
            time.sleep(1 / sample_fps)

    def close(self):
        type(self).opened -= 1


def broken_camera():
    raise VideoReadError("카메라를 열 수 없습니다.")
