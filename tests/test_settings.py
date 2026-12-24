"""설정 화면에서 AI를 고르고, 확인하고, 저장한다."""

import json
import stat

import pytest

from app.config import load_config
from tests.test_api import open_client
from tests.test_models import VALID
from tests.test_ollama import KEY, server  # noqa: F401

CLOUD = {"backend": "cloud-api", "model": "some/model"}


@pytest.fixture
def path(tmp_path, monkeypatch):
    for name in ("CLOUD_API_BASE_URL", "CLOUD_API_KEY", "OLLAMA_BASE_URL", "OLLAMA_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "config.yaml"
    path.write_text("models:\n  backend: fake\n", encoding="utf-8")
    return path


def test_저장하면_바로_적용되고_다시_켜도_남는다(path):
    (path.parent / ".env").write_text("# 메모\nOTHER=1\nCLOUD_API_KEY=old\n", encoding="utf-8")
    (path.parent / "config.local.yaml").write_text("server:\n  port: 8001\n", encoding="utf-8")
    choice = {**CLOUD, "base_url": "https://cloud.example/v1", "api_key": f" {KEY} "}
    with open_client(load_config(path)) as client:
        saved = client.put("/api/settings", json=choice)
        assert saved.status_code == 200
        assert KEY not in saved.text  # 키는 화면으로 돌려보내지 않는다
        assert KEY not in client.get("/api/settings").text
        assert saved.json()["choices"]["cloud-api"]["has_key"] is True
        info = client.get("/api/info").json()
        assert (info["model_backend"], info["model_host"]) == ("cloud-api", "cloud.example")

    config = load_config(path)
    assert config.port == 8001  # 직접 적어 둔 다른 설정은 그대로 둔다
    assert (config.models.backend, config.models.cloud_model) == ("cloud-api", "some/model")
    assert (config.models.cloud_base_url, config.models.cloud_api_key) == (choice["base_url"], KEY)
    env = path.parent / ".env"
    assert env.read_text(encoding="utf-8").startswith("# 메모\nOTHER=1\n")
    assert "old" not in env.read_text(encoding="utf-8")
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert KEY not in (path.parent / "config.local.yaml").read_text(encoding="utf-8")


def test_방식을_바꿔도_다른_방식의_키는_남는다(path):
    (path.parent / ".env").write_text(f"OLLAMA_API_KEY={KEY}\n", encoding="utf-8")
    with open_client(load_config(path)) as client:
        choice = {"backend": "claude-cli", "model": "opus"}
        assert client.put("/api/settings", json=choice).status_code == 200
    models = load_config(path).models
    assert (models.backend, models.claude_model, models.ollama_api_key) == ("claude-cli", "opus", KEY)


def test_클라우드_API로_확인한다(path, server):  # noqa: F811
    server.answers.append((200, json.dumps(VALID, ensure_ascii=False)))
    choice = {**CLOUD, "base_url": server.url, "api_key": KEY}
    with open_client(load_config(path)) as client:
        checked = client.post("/api/settings/check", json=choice)
        assert checked.status_code == 200, checked.text
        assert checked.json()["query"] == VALID["query"]
        # 확인만 해서는 저장되지 않는다.
        assert client.get("/api/info").json()["model_backend"] == "fake"
        server.answers.append((401, ""))
        refused = client.post("/api/settings/check", json=choice)
    assert refused.status_code == 503 and "API 키" in refused.json()["detail"]
    sent, authorization, body = server.calls[0]
    assert (sent, authorization) == ("/chat/completions", f"Bearer {KEY}")
    image = body["messages"][1]["content"][1]["image_url"]["url"]
    assert body["model"] == "some/model" and image.startswith("data:image/jpeg;base64,")


def test_저장된_키를_새_주소로_보내지_않는다(path, server):  # noqa: F811
    (path.parent / ".env").write_text(
        f"OLLAMA_BASE_URL=https://mine.example\nOLLAMA_API_KEY={KEY}\n"
        f"CLOUD_API_BASE_URL=https://mine.example/v1\nCLOUD_API_KEY={KEY}\n",
        encoding="utf-8",
    )
    server.answers.append((200, json.dumps(VALID, ensure_ascii=False)))
    with open_client(load_config(path)) as client:
        other = {"backend": "ollama", "model": "m", "base_url": server.url}
        assert client.post("/api/settings/check", json=other).status_code == 200
        assert server.calls[0][1] is None
        moved = client.put("/api/settings", json={**CLOUD, "base_url": "https://other.example/v1"})
        assert moved.status_code == 422 and "API 키" in moved.json()["detail"]


@pytest.mark.parametrize(
    "wrong",
    [
        {"backend": "fake", "model": "m"},
        {"backend": "claude-cli", "model": "--help"},
        {"backend": "ollama", "model": "m", "base_url": "http://other.example"},
        {"backend": "ollama", "model": "m", "base_url": "file:///etc/passwd"},
        {**CLOUD, "base_url": "https://a.example", "api_key": "a\nOTHER=1"},
    ],
)
def test_잘못된_값은_저장하지_않는다(path, wrong):
    with open_client(load_config(path)) as client:
        assert client.put("/api/settings", json=wrong).status_code == 422
    assert not (path.parent / ".env").exists()
    assert load_config(path).models.backend == "fake"


def test_환경_변수가_우선하면_저장하지_않고_알린다(path, monkeypatch):
    monkeypatch.setenv("CLOUD_API_KEY", "from-env")
    choice = {**CLOUD, "base_url": "https://cloud.example/v1", "api_key": KEY}
    with open_client(load_config(path)) as client:
        refused = client.put("/api/settings", json=choice)
        assert refused.status_code == 409 and "CLOUD_API_KEY" in refused.json()["detail"]
        assert client.get("/api/info").json()["model_backend"] == "fake"
