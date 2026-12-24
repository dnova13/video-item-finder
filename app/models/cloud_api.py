"""클라우드 API로 물건을 설명한다.

OpenRouter, OpenAI, Gemini 등이 함께 쓰는 chat/completions 형식을 사용한다.
클릭한 곳 주변 이미지가 설정한 서비스로 전송된다.
"""

import logging

import numpy as np

from app.models.describer import Describer, ModelError
from app.models.http import post_json
from app.models.pointing import SYSTEM, marked_jpeg, prompt

logger = logging.getLogger(__name__)


class CloudApiDescriber(Describer):
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float) -> None:
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def generate(self, image: np.ndarray, point: tuple[int, int], retry: bool) -> str:
        # 서비스마다 받는 옵션이 달라 공통으로 되는 항목만 보낸다.
        image_url = f"data:image/jpeg;base64,{marked_jpeg(image, point)}"
        body = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt(retry)},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                },
            ],
        }
        answer = post_json(self._url, self._api_key, body, self._timeout, "클라우드 API")
        try:
            return str(answer["choices"][0]["message"]["content"] or "")
        except (KeyError, IndexError, TypeError) as error:
            # 상태 코드 200으로 오류를 알리는 서비스도 있다.
            logger.error("클라우드 API의 알 수 없는 응답: %s", str(answer)[:500])
            raise ModelError("클라우드 API가 답을 만들지 못했습니다. 다시 시도해 주세요.") from error
