"""config.yaml을 읽어 검증된 설정으로 바꾼다."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.search.links import Shop, parse_shops

# 외부 접속을 막기 위해 설정으로 바꿀 수 없게 고정한다.
HOST = "127.0.0.1"
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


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
    # claude-cli: 클릭한 곳 주변 이미지를 Anthropic으로 보내는 임시 모델
    backend: str = "fake"
    claude_model: str = "sonnet"
    claude_timeout_seconds: float = 90

    def __post_init__(self) -> None:
        if self.backend not in {"fake", "claude-cli"}:
            raise ValueError(f"models.backend는 fake 또는 claude-cli여야 합니다: {self.backend}")
        if self.claude_timeout_seconds <= 0:
            raise ValueError("models.claude_timeout_seconds는 0보다 커야 합니다.")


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


def _read(path: Path) -> dict[str, Any]:
    """설정을 읽고, 같은 폴더의 config.local.yaml이 있으면 그 값을 덮어쓴다."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    local = path.with_name(f"{path.stem}.local{path.suffix}")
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
        models=ModelSettings(**(raw.get("models") or {})),
        webcam=WebcamSettings(**(raw.get("webcam") or {})),
        shops=parse_shops(raw.get("shops")),
    )
