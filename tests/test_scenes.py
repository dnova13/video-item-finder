import numpy as np
import pytest

from app.config import SceneSettings
from app.video.scenes import difference, select_scenes, signature
from app.video.source import FileSource, VideoReadError
from tests.video_factory import blur, dissolve, five_scenes, hold, pattern, write_video

SETTINGS = SceneSettings()


def scenes_of(tmp_path, frames):
    path = write_video(tmp_path / "video.mp4", frames)
    with FileSource(path) as source:
        return list(select_scenes(source.frames(SETTINGS.sample_fps), SETTINGS))


def closest_pattern(image, count):
    return min(range(count), key=lambda seed: difference(signature(image), signature(pattern(seed))))


def test_완료조건_장면_5개에서_대표_5개(tmp_path):
    scenes = scenes_of(tmp_path, five_scenes())
    assert len(scenes) == 5
    assert [closest_pattern(scene.image, 5) for scene in scenes] == [0, 1, 2, 3, 4]
    # 각 대표 화면의 시간이 실제 구간 안에 있어야 한다.
    ranges = [(0, 2), (2, 4), (4, 10), (10, 12), (12, 14)]
    for scene, (start, end) in zip(scenes, ranges, strict=True):
        assert start <= scene.time < end


def test_완료조건_멈춘_화면은_한_번만_저장(tmp_path):
    assert len(scenes_of(tmp_path, hold(pattern(1), 20))) == 1


def test_구간에서_가장_선명한_화면을_고른다(tmp_path):
    sharp = pattern(2)
    frames = hold(blur(sharp), 2) + hold(sharp, 1) + hold(blur(sharp), 2)
    scenes = scenes_of(tmp_path, frames)
    assert len(scenes) == 1
    assert 2 <= scenes[0].time < 3


def test_겹치며_바뀌는_중간_화면은_장면이_아니다(tmp_path):
    a, b = pattern(0), pattern(3)
    scenes = scenes_of(tmp_path, hold(a, 2) + dissolve(a, b, 1) + hold(b, 2))
    assert [closest_pattern(scene.image, 5) for scene in scenes] == [0, 3]


def test_검은_화면은_저장하지_않는다(tmp_path):
    black = np.zeros_like(pattern(0))
    scenes = scenes_of(tmp_path, hold(black, 1) + hold(pattern(0), 2) + hold(black, 1))
    assert len(scenes) == 1


def test_잠깐_번쩍이고_돌아오면_같은_장면(tmp_path):
    white = np.full_like(pattern(0), 255)
    frames = hold(pattern(0), 2) + hold(white, 0.1) + hold(pattern(0), 2)
    assert len(scenes_of(tmp_path, frames)) == 1


def test_계속_움직여도_장면이_나온다(tmp_path):
    # 이어 붙인 넓은 화면을 옆으로 훑는다. 처음 모습으로 돌아오지 않는다.
    wide = np.hstack([pattern(seed) for seed in range(5)])
    frames = [wide[:, i * 16 : i * 16 + 640] for i in range(20 * 8)]
    assert len(scenes_of(tmp_path, frames)) >= 2


def test_영상이_아닌_파일은_오류(tmp_path):
    path = tmp_path / "fake.mp4"
    path.write_bytes(b"not a video")
    with pytest.raises(VideoReadError):
        FileSource(path)
