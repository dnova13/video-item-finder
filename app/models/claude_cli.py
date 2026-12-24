"""Claude CLI로 물건을 설명하는 임시 모델.

다른 모델과 달리 클릭한 곳 주변 이미지를 Anthropic 서버로 전송한다.
사용자가 설정에서 켰을 때만 쓴다. 로그인은 사용자의 Claude CLI를 그대로 사용한다.
"""

import json
import logging
import subprocess
import tempfile

import numpy as np

from app.models.describer import Describer, ModelError
from app.models.pointing import SYSTEM, marked_jpeg, prompt

logger = logging.getLogger(__name__)


class ClaudeCliDescriber(Describer):
    def __init__(self, model: str, timeout: float, command: str = "claude") -> None:
        self._model = model
        self._timeout = timeout
        self._command = command

    def generate(self, image: np.ndarray, point: tuple[int, int], retry: bool) -> str:
        message = {
            "type": "user",
            "message": {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": marked_jpeg(image, point),
                        },
                    },
                    {"type": "text", "text": prompt(retry)},
                ],
            },
        }
        # 도구와 개인 설정을 모두 꺼서, 사진 속 글자가 다른 동작을 일으키지 못하게 한다.
        args = [
            self._command, "-p",
            "--model", self._model,
            "--safe-mode",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--tools", "",
            "--system-prompt", SYSTEM,
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose",
        ]  # fmt: skip
        try:
            done = subprocess.run(
                args,
                input=json.dumps(message) + "\n",
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=self._timeout,
                cwd=tempfile.gettempdir(),
            )
        except FileNotFoundError as error:
            raise ModelError("Claude CLI를 찾을 수 없습니다. 설치 후 다시 시도해 주세요.") from error
        except subprocess.TimeoutExpired as error:
            raise ModelError("Claude의 응답이 너무 늦습니다. 다시 시도해 주세요.") from error
        return self._result(done)

    @staticmethod
    def _result(done: subprocess.CompletedProcess[str]) -> str:
        for line in reversed(done.stdout.splitlines()):
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                if not event.get("is_error") and isinstance(event.get("result"), str):
                    return event["result"]
                break
        logger.error("Claude CLI 실패 (%s): %s", done.returncode, (done.stderr or done.stdout)[-500:])
        raise ModelError("Claude CLI 실행에 실패했습니다. 로그인과 사용량을 확인해 주세요.")
