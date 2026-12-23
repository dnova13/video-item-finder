"""config.yaml을 읽어 검증된 설정으로 바꾼다."""

from dataclasses import dataclass, field
from pathlib import Path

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
    # fake: GPU 없이 동작하는 테스트용 모델. 실제 모델은 3단계에서 추가한다.
    backend: str = "fake"

    def __post_init__(self) -> None:
        if self.backend not in {"fake"}:
            raise ValueError(f"models.backend는 fake만 지원합니다: {self.backend}")


@dataclass(frozen=True)
class Config:
    data_dir: Path
    port: int = 8000
    scenes: SceneSettings = field(default_factory=SceneSettings)
    models: ModelSettings = field(default_factory=ModelSettings)
    shops: tuple[Shop, ...] = ()


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> Config:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    data_dir = Path((raw.get("storage") or {}).get("data_dir", "data"))
    return Config(
        data_dir=(path.resolve().parent / data_dir).resolve(),
        port=int((raw.get("server") or {}).get("port", 8000)),
        scenes=SceneSettings(**(raw.get("scenes") or {})),
        models=ModelSettings(**(raw.get("models") or {})),
        shops=parse_shops(raw.get("shops")),
    )
