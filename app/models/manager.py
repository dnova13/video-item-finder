"""모델을 처음 필요할 때 불러오고, 한 번에 한 요청만 모델을 쓰게 한다."""

import threading
from collections.abc import Callable
from urllib.parse import urlsplit

from app.config import ModelSettings
from app.models.describer import Describer
from app.models.segmenter import Segmenter


def create_segmenter(settings: ModelSettings) -> Segmenter:
    if settings.backend == "fake":
        from app.models.fake import FakeSegmenter

        return FakeSegmenter()
    from app.models.pointing import WindowSegmenter

    return WindowSegmenter()


def create_describer(settings: ModelSettings) -> Describer:
    if settings.backend == "claude-cli":
        from app.models.claude_cli import ClaudeCliDescriber

        return ClaudeCliDescriber(settings.claude_model, settings.claude_timeout_seconds)
    if settings.backend == "cloud-api":
        from app.models.cloud_api import CloudApiDescriber

        return CloudApiDescriber(
            settings.cloud_base_url,
            settings.cloud_api_key,
            settings.cloud_model,
            settings.cloud_timeout_seconds,
        )
    if settings.backend == "ollama":
        from app.models.ollama import OllamaDescriber

        return OllamaDescriber(
            settings.ollama_base_url,
            settings.ollama_api_key,
            settings.ollama_model,
            settings.ollama_timeout_seconds,
        )
    from app.models.fake import FakeDescriber

    return FakeDescriber()


class ModelManager:
    def __init__(
        self,
        settings: ModelSettings,
        segmenter_factory: Callable[[], Segmenter] | None = None,
        describer_factory: Callable[[], Describer] | None = None,
    ) -> None:
        self.settings = settings
        self._segmenter_factory = segmenter_factory or (lambda: create_segmenter(settings))
        self._describer_factory = describer_factory or (lambda: create_describer(settings))
        self._segmenter: Segmenter | None = None
        self._describer: Describer | None = None
        # 모델은 메모리를 많이 써서 동시에 여러 요청을 처리하지 않는다.
        self.lock = threading.Lock()

    @property
    def host(self) -> str | None:
        """이미지를 받는 서버. 화면에서 사용자에게 알린다."""
        url = {
            "ollama": self.settings.ollama_base_url,
            "cloud-api": self.settings.cloud_base_url,
        }.get(self.settings.backend)
        return urlsplit(url).hostname if url else None

    def change(self, settings: ModelSettings) -> None:
        """다음 요청부터 새 설정을 쓴다. 진행 중인 요청이 있으면 끝날 때까지 기다린다."""
        with self.lock:
            self.settings = settings
            self._segmenter_factory = lambda: create_segmenter(settings)
            self._describer_factory = lambda: create_describer(settings)
            self._segmenter = self._describer = None

    def segmenter(self) -> Segmenter:
        if self._segmenter is None:
            self._segmenter = self._segmenter_factory()
        return self._segmenter

    def describer(self) -> Describer:
        if self._describer is None:
            self._describer = self._describer_factory()
        return self._describer
