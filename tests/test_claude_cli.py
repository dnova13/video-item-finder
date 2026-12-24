"""실제 Claude를 부르지 않고, 같은 형식으로 답하는 대역 스크립트로 확인한다."""

import base64
import json
import sys

import cv2
import numpy as np
import pytest

from app.config import Config, ModelSettings, load_config
from app.models.claude_cli import ClaudeCliDescriber
from app.models.describer import ModelError, PersonSelected, describe
from app.models.manager import ModelManager
from app.models.pointing import WindowSegmenter
from app.models.segmenter import crop_segment
from tests.test_api import open_client, upload
from tests.test_models import VALID
from tests.video_factory import five_scenes, write_video

IMAGE = np.full((200, 200, 3), 120, np.uint8)


@pytest.fixture
def stub(tmp_path):
    """정해 둔 답을 돌려주고 받은 인자와 입력을 기록하는 가짜 claude 명령."""

    def make(result, is_error=False, sleep=0):
        path, script = tmp_path / "claude", tmp_path / "stub.py"
        event = json.dumps({"type": "result", "is_error": is_error, "result": result})
        script.write_text(
            "import json, sys, time\n"
            f"open({str(tmp_path / 'call.json')!r}, 'w').write("
            "json.dumps([sys.argv[1:], sys.stdin.read()]))\n"
            f"time.sleep({sleep})\n"
            "print(json.dumps({'type': 'system'}))\n"
            f"print({event!r})\n",
            encoding="utf-8",
        )
        # 파이썬 경로에 공백이 있어도 실행되도록 셸을 거친다.
        path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        path.chmod(0o755)
        return ClaudeCliDescriber("sonnet", timeout=5 if not sleep else 0.5, command=str(path))

    return make


def test_점을_찍은_이미지를_도구_없이_보낸다(stub, tmp_path):
    result = describe(stub(json.dumps(VALID, ensure_ascii=False)), IMAGE, (50, 150))
    assert result.to_dict() == VALID
    args, sent = json.loads((tmp_path / "call.json").read_text())
    assert args[args.index("--tools") + 1] == ""
    assert "--safe-mode" in args and "--no-session-persistence" in args
    [picture, _] = json.loads(sent)["message"]["content"]
    data = np.frombuffer(base64.b64decode(picture["source"]["data"]), np.uint8)
    blue, green, red = cv2.imdecode(data, cv2.IMREAD_COLOR)[480, 160]  # 200px를 640px로 키운다
    assert red > 200 and green < 80 and blue < 80


def test_사람이면_설명하지_않는다(stub):
    with pytest.raises(PersonSelected):
        describe(stub('{"is_person": true}'), IMAGE, (10, 10))


def test_실행_실패는_안내한다(stub):
    with pytest.raises(ModelError, match="로그인"):
        describe(stub("Not logged in", is_error=True), IMAGE, (10, 10))
    with pytest.raises(ModelError, match="늦습니다"):
        describe(stub("", sleep=3), IMAGE, (10, 10))
    with pytest.raises(ModelError, match="찾을 수 없습니다"):
        describe(ClaudeCliDescriber("sonnet", 5, "/none/claude"), IMAGE, (10, 10))


def test_보내는_영역은_화면에_표시한_영역과_같다():
    image = np.zeros((1920, 1080, 3), np.uint8)
    for x, y in [(540, 960), (0, 0), (1079, 1919)]:
        segment = WindowSegmenter().segment(image, x, y)
        crop, (left, top) = crop_segment(image, segment)
        x0, y0, x1, y1 = segment.box
        assert (left, top) == (x0, y0)
        assert crop.shape[:2] == (y1 - y0, x1 - x0)
        assert 0 <= x - left < crop.shape[1] and 0 <= y - top < crop.shape[0]


def test_실패하면_503이고_임시_파일을_남기지_않는다(stub, tmp_path):
    settings = ModelSettings(backend="claude-cli")
    models = ModelManager(settings, describer_factory=lambda: stub("오류", is_error=True))
    config = Config(data_dir=tmp_path / "data")
    with open_client(config, models) as client:
        assert client.get("/api/info").json()["model_backend"] == "claude-cli"
        upload(client, write_video(tmp_path / "v.mp4", five_scenes()), "v.mp4")
        video = client.get("/api/videos").json()[0]
        scene = client.get(f"/api/videos/{video['id']}/scenes").json()[0]
        response = client.post(f"/api/scenes/{scene['id']}/pick", json={"x": 0.5, "y": 0.5})
        assert response.status_code == 503
        assert "로그인" in response.json()["detail"]
    assert list((config.data_dir / "picks").iterdir()) == []


def test_로컬_설정이_기본_설정을_덮어쓴다(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("models:\n  backend: fake\n  claude_model: sonnet\n", encoding="utf-8")
    assert load_config(path).models.backend == "fake"
    (tmp_path / "config.local.yaml").write_text("models:\n  backend: claude-cli\n", encoding="utf-8")
    models = load_config(path).models
    assert (models.backend, models.claude_model) == ("claude-cli", "sonnet")
