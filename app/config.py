"""config.yaml을 읽어 검증된 설정으로 바꾼다."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from app.search.links import Shop, parse_shops

# 외부 접속을 막기 위해 설정으로 바꿀 수 없게 고정한다.
HOST = "127.0.0.1"
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"
BACKENDS = ("fake", "claude-cli", "cloud-api", "ollama")
# .env와 환경 변수에서 읽는 항목
ENV_NAMES = {
    "CLOUD_API_BASE_URL": "cloud_base_url",
    "CLOUD_API_KEY": "cloud_api_key",
    "OLLAMA_BASE_URL": "ollama_base_url",
    "OLLAMA_API_KEY": "ollama_api_key",
}


def is_loopback(url: str) -> bool:
    return urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}


def local_path(path: Path) -> Path:
    """이 컴퓨터에서만 쓰는 설정 파일. (config.yaml → config.local.yaml)"""
    return path.with_name(f"{path.stem}.local{path.suffix}")


@dataclass(frozen=True)
class SceneSettings:
    sample_fps: float = 5
    change_threshold: float = 0.08
    stable_threshold: float = 0.03
    max_transition_seconds: float = 2
    blank_std: float = 4
    jpeg_quality: int = 92

    def __post_init__(self) -> None:
        if self.sample_fps <= 0:
            raise ValueError("scenes.sample_fps는 0보다 커야 합니다.")
        if not 0 < self.stable_threshold <= self.change_threshold < 1:
            raise ValueError(
                "scenes 기준값은 0 < stable_threshold <= change_threshold < 1 이어야 합니다."
            )
        if self.max_transition_seconds <= 0:
            raise ValueError("scenes.max_transition_seconds는 0보다 커야 합니다.")
        if not 1 <= self.jpeg_quality <= 100:
            raise ValueError("scenes.jpeg_quality는 1~100이어야 합니다.")


@dataclass(frozen=True)
class ModelSettings:
    # fake: GPU 없이 동작하는 테스트용 모델
    # 아래 세 가지는 클릭한 곳 주변 이미지를 바깥으로 보낸다.
    # claude-cli: 로그인된 Claude CLI / cloud-api: OpenRouter 등 / ollama: Ollama 서버
    backend: str = "fake"
    claude_model: str = "sonnet"
    claude_timeout_seconds: float = 90
    cloud_model: str = "anthropic/claude-sonnet-5.5"
    cloud_timeout_seconds: float = 90
    ollama_model: str = "qwen3.5:9b"
    ollama_timeout_seconds: float = 120
    # 주소와 키는 .env 또는 환경 변수에서 읽는다. 키가 로그에 찍히지 않게 repr에서 뺀다.
    cloud_base_url: str = "https://openrouter.ai/api/v1"
    cloud_api_key: str = field(default="", repr=False)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_api_key: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if self.backend not in BACKENDS:
            raise ValueError(
                f"models.backend는 {', '.join(BACKENDS)} 중 하나여야 합니다: {self.backend}"
            )
        timeouts = (
            self.claude_timeout_seconds, self.cloud_timeout_seconds, self.ollama_timeout_seconds
        )  # fmt: skip
        if min(timeouts) <= 0:
            raise ValueError("models의 제한 시간은 0보다 커야 합니다.")
        for name, address in (("클라우드 API", self.cloud_base_url), ("Ollama", self.ollama_base_url)):
            url = urlsplit(address)
            if url.scheme not in {"http", "https"} or not url.hostname:
                raise ValueError(f"{name} 주소는 http:// 또는 https://로 시작해야 합니다.")
            if url.scheme == "http" and not is_loopback(address):
                raise ValueError(f"다른 컴퓨터의 {name} 서버는 https 주소만 쓸 수 있습니다.")


@dataclass(frozen=True)
class WebcamSettings:
    device: int = 0
    preview_fps: float = 15

    def __post_init__(self) -> None:
        if self.preview_fps <= 0:
            raise ValueError("webcam.preview_fps는 0보다 커야 합니다.")


@dataclass(frozen=True)
class Config:
    data_dir: Path
    port: int = 8000
    scenes: SceneSettings = field(default_factory=SceneSettings)
    models: ModelSettings = field(default_factory=ModelSettings)
    webcam: WebcamSettings = field(default_factory=WebcamSettings)
    shops: tuple[Shop, ...] = ()
    # 설정 화면에서 바꾼 값을 저장할 위치. 없으면 서버가 켜져 있는 동안만 쓴다.
    path: Path | None = None


def _read_env(folder: Path) -> dict[str, str]:
    """설정 파일과 같은 폴더의 .env를 읽는다. 환경 변수가 있으면 그 값이 우선한다."""
    values: dict[str, str] = {}
    path = folder / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and not key.lstrip().startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    merged = {name: os.environ.get(name) or values.get(name) for name in ENV_NAMES}
    return {ENV_NAMES[name]: value for name, value in merged.items() if value}


def _read(path: Path) -> dict[str, Any]:
    """설정을 읽고, 같은 폴더의 config.local.yaml이 있으면 그 값을 덮어쓴다."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    local = local_path(path)
    if local.is_file():
        for section, values in (yaml.safe_load(local.read_text(encoding="utf-8")) or {}).items():
            base = raw.get(section)
            both_maps = isinstance(base, dict) and isinstance(values, dict)
            raw[section] = {**base, **values} if both_maps else values
    return raw


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> Config:
    raw = _read(path)
    data_dir = Path((raw.get("storage") or {}).get("data_dir", "data"))
    return Config(
        data_dir=(path.resolve().parent / data_dir).resolve(),
        port=int((raw.get("server") or {}).get("port", 8000)),
        scenes=SceneSettings(**(raw.get("scenes") or {})),
        models=ModelSettings(**{**(raw.get("models") or {}), **_read_env(path.resolve().parent)}),
        webcam=WebcamSettings(**(raw.get("webcam") or {})),
        shops=parse_shops(raw.get("shops")),
        path=path.resolve(),
    )
