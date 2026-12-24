"""실제 서버 대신 같은 형식으로 답하는 로컬 서버로 확인한다."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from app.config import ModelSettings, load_config
from app.models.describer import ModelError, PersonSelected, describe
from app.models.manager import ModelManager
from app.models.ollama import OllamaDescriber
from tests.test_models import VALID

IMAGE = np.full((100, 100, 3), 120, np.uint8)
KEY = "test-key"


@pytest.fixture
def server():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        answers = []

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, self.headers.get("Authorization"), body))
            status, content = self.answers.pop(0)
            if status == "slow":
                time.sleep(0.6)
                status = 200
            self.send_response(status)
            if status == 307:
                self.send_header("Location", content)
            self.end_headers()
            message = {"content": content}  # Ollama와 클라우드 API 형식을 함께 담는다
            try:
                self.wfile.write(json.dumps({"message": message, "choices": [{"message": message}]}).encode())
            except BrokenPipeError:
                pass

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    http.calls, http.answers = calls, Handler.answers
    http.url = f"http://127.0.0.1:{http.server_port}"
    yield http
    http.shutdown()
    http.server_close()


def model(server, timeout=5):
    return OllamaDescriber(server.url + "/", KEY, "qwen3.5:9b", timeout)


def test_이미지와_키를_보내고_설명을_받는다(server):
    server.answers += [(200, "형식이 틀린 답"), (200, json.dumps(VALID, ensure_ascii=False))]
    assert describe(model(server), IMAGE, (50, 50)).to_dict() == VALID
    assert len(server.calls) == 2  # 형식이 틀리면 한 번만 다시 요청한다
    path, authorization, body = server.calls[0]
    assert (path, authorization) == ("/api/chat", f"Bearer {KEY}")
    assert body["model"] == "qwen3.5:9b" and body["messages"][1]["images"]


def test_사람이면_설명하지_않는다(server):
    server.answers.append((200, '{"is_person": true}'))
    with pytest.raises(PersonSelected):
        describe(model(server), IMAGE, (50, 50))


@pytest.mark.parametrize(
    ("status", "message"), [(401, "API 키"), (404, "모델 이름"), (500, "500")]
)
def test_서버_오류를_안내한다(server, status, message):
    server.answers.append((status, ""))
    with pytest.raises(ModelError, match=message):
        describe(model(server), IMAGE, (50, 50))


def test_다른_주소로_넘겨도_키를_보내지_않는다(server):
    server.answers.append((307, server.url + "/other"))
    with pytest.raises(ModelError):
        describe(model(server), IMAGE, (50, 50))
    assert len(server.calls) == 1


def test_늦거나_꺼져_있으면_안내한다(server):
    server.answers.append(("slow", ""))
    with pytest.raises(ModelError, match="늦습니다"):
        describe(model(server, timeout=0.2), IMAGE, (50, 50))
    with pytest.raises(ModelError, match="연결하지"):
        describe(OllamaDescriber("http://127.0.0.1:1", KEY, "m", 2), IMAGE, (50, 50))


def test_주소와_키는_env에서_읽고_드러내지_않는다(tmp_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    path = tmp_path / "config.yaml"
    path.write_text("models:\n  backend: ollama\n", encoding="utf-8")
    (tmp_path / ".env").write_text(
        f'# 설명\nOLLAMA_BASE_URL=https://ollama.example\nOLLAMA_API_KEY="{KEY}"\n', encoding="utf-8"
    )
    models = load_config(path).models
    assert (models.ollama_base_url, models.ollama_api_key) == ("https://ollama.example", KEY)
    assert KEY not in repr(models)
    assert ModelManager(models).host == "ollama.example"
    monkeypatch.setenv("OLLAMA_API_KEY", "from-env")
    assert load_config(path).models.ollama_api_key == "from-env"


def test_암호화되지_않은_외부_주소는_거절():
    with pytest.raises(ValueError, match="https"):
        ModelSettings(backend="ollama", ollama_base_url="http://ollama.example")
