"""Ollama 서버의 이미지 모델로 물건을 설명한다.

서버가 다른 컴퓨터에 있으면 클릭한 곳 주변 이미지가 그 서버로 전송된다.
"""

import json
import logging
import urllib.error
import urllib.request

import numpy as np

from app.models.describer import Describer, ModelError
from app.models.pointing import SYSTEM, marked_jpeg, prompt

logger = logging.getLogger(__name__)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """다른 주소로 넘기면 API 키와 이미지가 그쪽으로 새므로 따라가지 않는다."""

    def redirect_request(self, *_args, **_kwargs):
        return None


class OllamaDescriber(Describer):
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float) -> None:
        self._url = f"{base_url.rstrip('/')}/api/chat"
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def generate(self, image: np.ndarray, point: tuple[int, int], retry: bool) -> str:
        body = {
            "model": self._model,
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt(retry), "images": [marked_jpeg(image, point)]},
            ],
        }
        headers = {"Content-Type": "application/json", "User-Agent": "video-item-finder"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        request = urllib.request.Request(self._url, json.dumps(body).encode(), headers)
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                content = json.load(response)["message"]["content"]
        except urllib.error.HTTPError as error:
            logger.error("Ollama 오류 %s: %s", error.code, error.read(500))
            message = {
                401: "Ollama 서버가 API 키를 거절했습니다. .env의 키를 확인해 주세요.",
                403: "Ollama 서버가 API 키를 거절했습니다. .env의 키를 확인해 주세요.",
                404: f"Ollama 서버에 {self._model} 모델이 없습니다.",
            }.get(error.code, f"Ollama 서버에서 오류가 났습니다. ({error.code})")
            raise ModelError(message) from error
        except TimeoutError as error:
            raise ModelError("Ollama 서버의 응답이 너무 늦습니다. 다시 시도해 주세요.") from error
        except (OSError, ValueError, KeyError, TypeError) as error:
            if isinstance(getattr(error, "reason", None), TimeoutError):
                raise ModelError("Ollama 서버의 응답이 너무 늦습니다. 다시 시도해 주세요.") from error
            logger.error("Ollama 연결 실패: %r", error)
            raise ModelError("Ollama 서버에 연결하지 못했습니다. 주소를 확인해 주세요.") from error
        return str(content)
