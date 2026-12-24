"""2단계 완료 조건: GPU 없이 업로드부터 저장까지 동작하고, 서버를 다시 켜도 목록이 남는다."""

import json

import pytest

from app.config import Config, ModelSettings, load_config
from app.models.describer import Describer
from app.models.fake import FakeDescriber
from app.models.manager import ModelManager
from tests.test_api import files_in, open_client, upload
from tests.video_factory import five_scenes, write_video


class Answer(Describer):
    def __init__(self, text: str) -> None:
        self.text = text

    def generate(self, image, point, retry):
        return self.text


@pytest.fixture
def config(tmp_path):
    return Config(data_dir=tmp_path / "data", shops=load_config().shops)


@pytest.fixture
def video(tmp_path):
    return write_video(tmp_path / "source.mp4", five_scenes())


def first_scene(client, video):
    assert upload(client, video, "거실.mp4")["status"] == "done"
    [saved] = client.get("/api/videos").json()
    return saved, client.get(f"/api/videos/{saved['id']}/scenes").json()


def test_완료조건_업로드부터_저장_재시작까지(config, video):
    with open_client(config) as client:
        assert client.get("/api/info").json()["model_backend"] == "fake"
        saved, scenes = first_scene(client, video)

        picks = []
        for scene in (scenes[3], scenes[1]):  # 시간 순서와 다르게 저장
            picked = client.post(f"/api/scenes/{scene['id']}/pick", json={"x": 0.5, "y": 0.5})
            assert picked.status_code == 200
            body = picked.json()
            assert body["status"] == "ok"
            assert body["query"].endswith("물건")
            assert 0 < body["box"]["width"] <= 1
            assert client.get(body["image_url"]).content.startswith(b"\xff\xd8")
            picks.append(body)

        created = client.post(
            "/api/items", json={"pick_id": picks[0]["pick_id"], "query": "  스탠드 조명  "}
        )
        assert created.status_code == 201
        assert created.json()["query"] == "스탠드 조명"
        assert client.post(
            "/api/items", json={"pick_id": picks[1]["pick_id"], "query": picks[1]["query"]}
        ).status_code == 201
        # 같은 결과는 두 번 저장할 수 없다.
        assert client.post(
            "/api/items", json={"pick_id": picks[0]["pick_id"], "query": "다시"}
        ).status_code == 404
        assert files_in(config.data_dir / "picks") == []

    with open_client(config) as client:
        items = client.get("/api/items", params={"video_id": saved["id"]}).json()
        assert [item["time"] for item in items] == [scenes[1]["time"], scenes[3]["time"]]
        assert items[1]["query"] == "스탠드 조명"
        assert items[1]["description"]["category"] == "물건"
        assert client.get(items[0]["image_url"]).content.startswith(b"\xff\xd8")
        assert client.get("/api/videos").json()[0]["item_count"] == 2

        updated = client.patch(f"/api/items/{items[0]['id']}", json={"query": "검은 조명"})
        assert updated.json()["query"] == "검은 조명"
        assert client.delete(f"/api/items/{items[0]['id']}").status_code == 204
        assert client.get(items[0]["image_url"]).status_code == 404
        assert len(client.get("/api/items").json()) == 1

        # 영상을 지우면 물건과 이미지도 함께 지워진다.
        assert client.delete(f"/api/videos/{saved['id']}").status_code == 204
        assert client.get("/api/items").json() == []
        assert files_in(config.data_dir / "videos") == []


def test_사람을_고르면_다시_선택하게_한다(config, video):
    models = ModelManager(ModelSettings(), describer_factory=lambda: Answer('{"is_person": true}'))
    with open_client(config, models) as client:
        _, scenes = first_scene(client, video)
        body = client.post(f"/api/scenes/{scenes[0]['id']}/pick", json={"x": 0.5, "y": 0.5}).json()
        assert body["status"] == "person"
        assert "pick_id" not in body and "description" not in body
    assert files_in(config.data_dir / "picks") == []


def test_설명을_못_만들면_직접_입력한다(config, video):
    models = ModelManager(ModelSettings(), describer_factory=lambda: Answer("형식이 틀린 답"))
    with open_client(config, models) as client:
        _, scenes = first_scene(client, video)
        body = client.post(f"/api/scenes/{scenes[0]['id']}/pick", json={"x": 0.2, "y": 0.2}).json()
        assert (body["status"], body["query"], body["description"]) == ("manual", "", None)
        assert client.post(
            "/api/items", json={"pick_id": body["pick_id"], "query": " "}
        ).status_code == 422
        item = client.post("/api/items", json={"pick_id": body["pick_id"], "query": "직접 쓴 검색어"})
        assert item.json()["description"] is None


def test_잘못된_요청(config, video):
    with open_client(config) as client:
        assert client.post("/api/scenes/999/pick", json={"x": 0.5, "y": 0.5}).status_code == 404
        _, scenes = first_scene(client, video)
        url = f"/api/scenes/{scenes[0]['id']}/pick"
        assert client.post(url, json={"x": 1.5, "y": 0.5}).status_code == 422
        assert client.post("/api/items", json={"pick_id": "none", "query": "a"}).status_code == 404
        assert client.patch("/api/items/999", json={"query": "a"}).status_code == 404
        assert client.delete("/api/items/999").status_code == 404
        long = {"query": "가" * 201}
        assert client.patch("/api/items/1", json=long).status_code == 422


def test_가짜_설명은_정해진_형식이다():
    import numpy as np

    data = json.loads(FakeDescriber().generate(np.zeros((8, 8, 3), np.uint8), (0, 0), retry=False))
    assert set(data) == {"category", "color", "material", "features", "brand_text", "query"}
