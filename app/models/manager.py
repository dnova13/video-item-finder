"""모델을 처음 필요할 때 불러오고, 한 번에 한 요청만 모델을 쓰게 한다.

메모리가 부족할 때 두 모델을 번갈아 올리는 기능은 3단계에서 실제 모델과 함께 추가한다.
"""

import threading
from collections.abc import Callable
from urllib.parse import urlsplit

from app.config import ModelSettings
from app.models.describer import Describer
from app.models.segmenter import Segmenter


class ModelManager:
    def __init__(
        self,
        settings: ModelSettings,
        segmenter_factory: Callable[[], Segmenter] | None = None,
        describer_factory: Callable[[], Describer] | None = None,
    ) -> None:
        if settings.backend == "fake":
            from app.models.fake import FakeDescriber, FakeSegmenter

            segmenter_factory = segmenter_factory or FakeSegmenter
            describer_factory = describer_factory or FakeDescriber
        elif settings.backend == "claude-cli":
            from app.models.claude_cli import ClaudeCliDescriber
            from app.models.pointing import WindowSegmenter

            segmenter_factory = segmenter_factory or WindowSegmenter
            describer_factory = describer_factory or (
                lambda: ClaudeCliDescriber(settings.claude_model, settings.claude_timeout_seconds)
            )
        elif settings.backend == "ollama":
            from app.models.ollama import OllamaDescriber
            from app.models.pointing import WindowSegmenter

            segmenter_factory = segmenter_factory or WindowSegmenter
            describer_factory = describer_factory or (
                lambda: OllamaDescriber(
                    settings.ollama_base_url,
                    settings.ollama_api_key,
                    settings.ollama_model,
                    settings.ollama_timeout_seconds,
                )
            )
        if segmenter_factory is None or describer_factory is None:
            raise ValueError(f"지원하지 않는 모델 설정입니다: {settings.backend}")
        self.backend = settings.backend
        # 이미지를 받는 서버. 화면에서 사용자에게 알린다.
        self.host = (
            urlsplit(settings.ollama_base_url).hostname if settings.backend == "ollama" else None
        )
        self._segmenter_factory = segmenter_factory
        self._describer_factory = describer_factory
        self._segmenter: Segmenter | None = None
        self._describer: Describer | None = None
        # 모델은 메모리를 많이 써서 동시에 여러 요청을 처리하지 않는다.
        self.lock = threading.Lock()

    def segmenter(self) -> Segmenter:
        if self._segmenter is None:
            self._segmenter = self._segmenter_factory()
        return self._segmenter

    def describer(self) -> Describer:
        if self._describer is None:
            self._describer = self._describer_factory()
        return self._describer
