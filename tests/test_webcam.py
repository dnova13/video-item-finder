"""4단계 완료 조건: 멈춘 뒤의 과정이 동영상 파일과 똑같이 동작한다."""

import time

import pytest

import app.webcam
from app.config import Config
from tests.fake_camera import FakeCamera, broken_camera
from tests.test_api import files_in, open_client, upload
from tests.video_factory import five_scenes, write_video


@pytest.fixture
def config(tmp_path):
    return Config(data_dir=tmp_path / "data")


def find_and_save(client, scene_id):
    """장면을 고른 뒤의 과정: 클릭 → 설명 → 수정 → 저장 → 목록."""
    body = client.post(f"/api/scenes/{scene_id}/pick", json={"x": 0.5, "y": 0.5}).json()
    item = client.post("/api/items", json={"pick_id": body["pick_id"], "query": "조명"}).json()
    assert client.get(item["image_url"]).status_code == 200
    assert item in client.get("/api/items", params={"video_id": item["video_id"]}).json()
    return set(body), body["status"], set(item), item["query"], item["scene_id"] == scene_id


def test_완료조건_멈춘_뒤_과정이_파일과_같다(config, tmp_path):
    with open_client(config, open_camera=FakeCamera) as client:
        assert client.post("/api/webcam/start").status_code == 204
        shown = client.get("/api/webcam/frame")
        time.sleep(0.7)  # 그사이 화면이 바뀌어도 사용자가 본 화면이 저장되어야 한다
        frame_id = int(shown.headers["x-frame-id"])
        scene = client.post("/api/webcam/capture", json={"frame_id": frame_id}).json()
        assert client.get(scene["image_url"]).content == shown.content
        assert client.post("/api/webcam/stop").status_code == 204
        assert FakeCamera.opened == 0

        upload(client, write_video(tmp_path / "v.mp4", five_scenes()), "v.mp4")
        video = next(v for v in client.get("/api/videos").json() if v["file_name"] == "v.mp4")
        file_scene = client.get(f"/api/videos/{video['id']}/scenes").json()[0]
        assert find_and_save(client, scene["id"]) == find_and_save(client, file_scene["id"])

    with open_client(config) as client:  # 다시 켜도 남아 있고 삭제할 수 있다
        saved = next(v for v in client.get("/api/videos").json() if v["id"] == scene["video_id"])
        assert saved["file_name"].startswith("웹캠 ")
        assert (saved["scene_count"], saved["item_count"]) == (1, 1)
        assert client.get(saved["poster_url"]).status_code == 200
        client.delete(f"/api/videos/{saved['id']}")
        assert files_in(config.data_dir / "videos" / saved["id"]) == []


def test_다시_켜서_멈추면_같은_영상에_시간순으로_모인다(config):
    with open_client(config, open_camera=FakeCamera) as client:
        scenes = []
        for _ in range(2):
            client.post("/api/webcam/start")
            frame_id = int(client.get("/api/webcam/frame").headers["x-frame-id"])
            scenes.append(client.post("/api/webcam/capture", json={"frame_id": frame_id}).json())
            client.post("/api/webcam/stop")
        assert scenes[0]["video_id"] == scenes[1]["video_id"]
        assert scenes[0]["time"] < scenes[1]["time"]


def test_화면을_닫으면_카메라가_꺼진다(config, monkeypatch):
    monkeypatch.setattr(app.webcam, "_IDLE_SECONDS", 0.2)
    with open_client(config, open_camera=FakeCamera) as client:
        client.post("/api/webcam/start")
        assert FakeCamera.opened == 1
        time.sleep(0.6)
        assert FakeCamera.opened == 0
        assert client.get("/api/webcam/frame").status_code == 409


def test_카메라를_못_열면_안내한다(config):
    with open_client(config, open_camera=broken_camera) as client:
        response = client.post("/api/webcam/start")
        assert response.status_code == 503
        assert "카메라" in response.json()["detail"]
        assert client.post("/api/webcam/capture", json={"frame_id": 1}).status_code == 409


def test_다른_사이트의_요청은_거절(config):
    with open_client(config, open_camera=FakeCamera) as client:
        for site in ("cross-site", "same-site"):
            headers = {"sec-fetch-site": site}
            assert client.post("/api/webcam/start", headers=headers).status_code == 403
        assert FakeCamera.opened == 0
        same = {"sec-fetch-site": "same-origin"}
        assert client.get("/api/videos", headers=same).status_code == 200
