"""Ollama 서버의 이미지 모델로 물건을 설명한다.

서버가 다른 컴퓨터에 있으면 클릭한 곳 주변 이미지가 그 서버로 전송된다.
"""

import numpy as np

from app.models.describer import Describer, ModelError
from app.models.http import post_json
from app.models.pointing import SYSTEM, marked_jpeg, prompt


class OllamaDescriber(Describer):
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float) -> None:
        self._url = f"{base_url.rstrip('/')}/api/chat"
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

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
        answer = post_json(self._url, self._api_key, body, self._timeout, "Ollama 서버")
        try:
            return str(answer["message"]["content"])
        except (KeyError, TypeError) as error:
            raise ModelError("Ollama 서버의 응답을 읽지 못했습니다. 주소를 확인해 주세요.") from error
