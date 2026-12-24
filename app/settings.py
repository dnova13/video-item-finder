"""설정 화면에서 고른 AI를 확인하고 저장한다.

방식과 모델 이름은 config.local.yaml에, 주소와 키는 .env에 둔다. 두 파일 모두 Git에 올리지 않는다.
"""

import os
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import cv2
import numpy as np
import yaml

from app.config import ENV_NAMES, ModelSettings, is_loopback, local_path
from app.models.describer import ModelError, PersonSelected, describe
from app.models.manager import create_describer

# 설정 화면에서 고를 수 있는 방식과 ModelSettings 항목 이름의 앞부분
PREFIXES = {"claude-cli": "claude", "cloud-api": "cloud", "ollama": "ollama"}


def to_json(settings: ModelSettings) -> dict[str, Any]:
    """화면에 보낼 설정. 키는 보내지 않고 저장되어 있는지만 알린다."""
    choices = {}
    for backend, prefix in PREFIXES.items():
        choices[backend] = {"model": getattr(settings, f"{prefix}_model")}
        if backend != "claude-cli":
            choices[backend]["base_url"] = getattr(settings, f"{prefix}_base_url")
            choices[backend]["has_key"] = bool(getattr(settings, f"{prefix}_api_key"))
    return {"backend": settings.backend, "choices": choices}


def _server(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc.lower()


def choose(
    current: ModelSettings, backend: str, model: str, base_url: str, api_key: str
) -> ModelSettings:
    """고른 방식의 값만 바꾼다. 잘못된 값이면 ValueError."""
    prefix = PREFIXES[backend]
    changes = {"backend": backend, f"{prefix}_model": model}
    if backend != "claude-cli":
        saved_key = getattr(current, f"{prefix}_api_key")
        # 저장된 키가 다른 서버로 전송되지 않도록, 서버가 바뀌면 키를 이어 쓰지 않는다.
        same_server = _server(base_url) == _server(getattr(current, f"{prefix}_base_url"))
        api_key = api_key or (saved_key if same_server else "")
        if backend == "cloud-api" and not api_key and not is_loopback(base_url):
            raise ValueError("API 키를 넣어 주세요.")
        changes |= {f"{prefix}_base_url": base_url, f"{prefix}_api_key": api_key}
    return replace(current, **changes)


def _write(path: Path, text: str) -> None:
    """쓰다가 멈춰도 원래 파일이 깨지지 않게 하고, 다른 사용자가 읽지 못하게 한다."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def save(config_path: Path, settings: ModelSettings) -> None:
    prefix = PREFIXES[settings.backend]
    names = {
        name: getattr(settings, field)
        for name, field in ENV_NAMES.items()
        if field.startswith(f"{prefix}_")
    }
    for name, value in names.items():
        if os.environ.get(name, value) != value:
            raise ValueError(f"환경 변수 {name}이(가) 우선하므로 저장할 수 없습니다. 먼저 지워 주세요.")

    if names:
        path = config_path.parent / ".env"
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        kept = [line for line in lines if line.partition("=")[0].strip() not in names]
        _write(path, "\n".join([*kept, *(f"{k}={v}" for k, v in names.items())]) + "\n")

    path = local_path(config_path)
    raw = (yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None) or {}
    model_name = f"{prefix}_model"
    raw["models"] = {
        **(raw.get("models") or {}),
        "backend": settings.backend,
        model_name: getattr(settings, model_name),
    }
    _write(path, yaml.safe_dump(raw, allow_unicode=True, sort_keys=False))


def check(settings: ModelSettings) -> dict[str, Any]:
    """빨간 공 그림을 실제로 보내 본다. 키, 모델 이름, 이미지 지원 여부를 한 번에 확인한다."""
    image = np.full((320, 320, 3), 225, np.uint8)
    cv2.circle(image, (160, 160), 100, (40, 40, 200), -1)
    started = time.monotonic()
    try:
        description = describe(create_describer(settings), image, (160, 160))
    except PersonSelected:
        description = None
    if description is None:
        raise ModelError("연결은 됐지만 답의 형식이 맞지 않습니다. 다른 모델을 골라 주세요.")
    return {"query": description.query, "seconds": round(time.monotonic() - started, 1)}
