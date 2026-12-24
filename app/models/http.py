"""AI 서버에 요청을 보내고, 실패하면 사용자에게 보여줄 안내로 바꾼다."""

import json
import logging
import urllib.error
import urllib.request
from typing import Any

from app.models.describer import ModelError

logger = logging.getLogger(__name__)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """다른 주소로 넘기면 API 키와 이미지가 그쪽으로 새므로 따라가지 않는다."""

    def redirect_request(self, *_args, **_kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def post_json(
    url: str, api_key: str, body: dict[str, Any], timeout: float, server: str
) -> dict[str, Any]:
    """server는 안내 문구에 쓰는 이름이다. (예: Ollama 서버)"""
    headers = {"Content-Type": "application/json", "User-Agent": "video-item-finder"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    unusable = f"{server}에서 이 모델을 쓸 수 없습니다. 모델 이름과 이미지 지원 여부를 확인해 주세요."
    try:
        with _opener.open(request, timeout=timeout) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        logger.error("%s 오류 %s: %s", server, error.code, error.read(500))
        rejected = f"{server}가 API 키를 거절했습니다. 설정에서 키를 확인해 주세요."
        message = {
            400: unusable,
            401: rejected,
            402: f"{server}의 잔액이나 한도가 부족합니다.",
            403: rejected,
            404: unusable,
            429: f"{server}의 사용 한도를 넘었습니다. 잠시 뒤 다시 시도해 주세요.",
        }.get(error.code, f"{server}에서 오류가 났습니다. ({error.code})")
        raise ModelError(message) from error
    except ValueError as error:
        raise ModelError(f"{server}의 응답을 읽지 못했습니다. 주소를 확인해 주세요.") from error
    except OSError as error:
        if isinstance(error, TimeoutError) or isinstance(
            getattr(error, "reason", None), TimeoutError
        ):
            raise ModelError(f"{server}의 응답이 너무 늦습니다. 다시 시도해 주세요.") from error
        logger.error("%s 연결 실패: %r", server, error)
        raise ModelError(f"{server}에 연결하지 못했습니다. 주소를 확인해 주세요.") from error
    if not isinstance(answer, dict):
        raise ModelError(f"{server}의 응답을 읽지 못했습니다. 주소를 확인해 주세요.")
    return answer
