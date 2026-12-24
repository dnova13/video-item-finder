import time

import pytest
from fastapi.testclient import TestClient

from app.config import HOST, Config, SceneSettings, load_config
from app.main import create_app
from tests.video_factory import five_scenes, write_video


@pytest.fixture
def config(tmp_path):
    return Config(data_dir=tmp_path / "data")


def open_client(config, models=None, open_camera=None):
    return TestClient(create_app(config, models, open_camera), base_url=f"http://{HOST}")


def upload(client, path, name):
    with path.open("rb") as file:
        response = client.post("/api/videos", files={"file": (name, file)})
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    deadline = time.time() + 30
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError("작업이 끝나지 않았습니다.")


def files_in(folder):
    return [path for path in folder.rglob("*") if path.is_file()]


def test_업로드부터_재시작_삭제까지(config, tmp_path):
    video = write_video(tmp_path / "source.mp4", five_scenes())
    with open_client(config) as client:
        job = upload(client, video, "거실 영상.mp4")
        assert (job["status"], job["progress"]) == ("done", 1.0)

    # 서버를 다시 켜도 남아 있어야 한다.
    with open_client(config) as client:
        [saved] = client.get("/api/videos").json()
        assert saved["file_name"] == "거실 영상.mp4"
        assert saved["scene_count"] == 5
        assert saved["duration"] == pytest.approx(14, abs=0.1)

        scenes = client.get(f"/api/videos/{saved['id']}/scenes").json()
        assert len(scenes) == 5
        assert [s["time"] for s in scenes] == sorted(s["time"] for s in scenes)
        image = client.get(scenes[0]["image_url"])
        assert image.headers["content-type"] == "image/jpeg"
        assert image.content.startswith(b"\xff\xd8")

        assert client.delete(f"/api/videos/{saved['id']}").status_code == 204
        assert client.get("/api/videos").json() == []
        assert client.get(scenes[0]["image_url"]).status_code == 404
        assert files_in(config.data_dir / "videos") == []
        assert client.delete(f"/api/videos/{saved['id']}").status_code == 404


def test_깨진_영상은_실패하고_파일을_남기지_않는다(config, tmp_path):
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    with open_client(config) as client:
        job = upload(client, broken, "broken.mp4")
        assert job["status"] == "failed"
        assert "동영상을 열 수 없습니다" in job["error"]
        assert client.get("/api/videos").json() == []
    assert files_in(config.data_dir / "incoming") == []
    assert files_in(config.data_dir / "videos") == []


def test_지원하지_않는_확장자는_거절(config):
    with open_client(config) as client:
        response = client.post("/api/videos", files={"file": ("memo.txt", b"hi")})
        assert response.status_code == 415


def test_없는_자원은_404(config):
    with open_client(config) as client:
        for url in ("/api/jobs/none", "/api/videos/none/scenes", "/api/scenes/1/image"):
            assert client.get(url).status_code == 404


def test_다른_호스트_이름은_거절(config):
    with open_client(config) as client:
        assert client.get("/api/videos", headers={"host": "evil.example"}).status_code == 400


def test_웹_화면을_제공한다(config):
    with open_client(config) as client:
        assert "영상 속 물건 찾기" in client.get("/").text


def test_기본_설정과_잘못된_설정():
    assert HOST == "127.0.0.1"
    assert load_config().scenes == SceneSettings()
    with pytest.raises(ValueError):
        SceneSettings(stable_threshold=0.5)
