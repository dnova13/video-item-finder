"""클릭한 물건을 잘라내고 설명을 만든다. 저장하기 전의 결과는 임시로 보관한다."""

import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.models.describer import ItemDescription, PersonSelected, describe
from app.models.manager import ModelManager
from app.models.segmenter import crop_segment

# 저장하지 않은 선택 결과를 보관하는 시간
_KEEP_SECONDS = 60 * 60
_STALE_FILE_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class Pick:
    id: str
    scene_id: int
    description: ItemDescription | None
    image_path: Path
    created: float


class Picker:
    def __init__(self, data_dir: Path, models: ModelManager) -> None:
        self._dir = data_dir / "picks"
        self._dir.mkdir(parents=True, exist_ok=True)
        self._models = models
        self._picks: dict[str, Pick] = {}
        self._lock = threading.Lock()
        # 서버가 꺼지면 보관 목록이 사라지므로 예전 임시 이미지를 지운다.
        limit = time.time() - _STALE_FILE_SECONDS
        for path in self._dir.glob("*.jpg"):
            if path.stat().st_mtime < limit:
                path.unlink(missing_ok=True)

    def analyze(self, scene_id: int, image: np.ndarray, x: float, y: float) -> dict[str, Any]:
        """x, y는 이미지 크기에 대한 비율(0~1)이다."""
        height, width = image.shape[:2]
        point = (min(int(x * width), width - 1), min(int(y * height), height - 1))
        with self._models.lock:
            segment = self._models.segmenter().segment(image, *point)
            crop, (left, top) = crop_segment(image, segment)
            crop_point = (point[0] - left, point[1] - top)
            x0, y0, x1, y1 = segment.box
            box = {
                "x": x0 / width,
                "y": y0 / height,
                "width": (x1 - x0) / width,
                "height": (y1 - y0) / height,
            }
            try:
                description = describe(self._models.describer(), crop, crop_point)
            except PersonSelected:
                return {"status": "person", "box": box}

        pick_id = uuid.uuid4().hex
        pick = Pick(pick_id, scene_id, description, self._dir / f"{pick_id}.jpg", time.time())
        ok, encoded = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise RuntimeError("잘라낸 이미지를 저장하지 못했습니다.")
        pick.image_path.write_bytes(encoded.tobytes())
        with self._lock:
            self._expire()
            self._picks[pick.id] = pick
        return {
            "status": "ok" if description else "manual",
            "pick_id": pick.id,
            "box": box,
            "image_url": f"/api/picks/{pick.id}/image",
            "description": description.to_dict() if description else None,
            "query": description.query if description else "",
        }

    def image(self, pick_id: str) -> Path | None:
        with self._lock:
            pick = self._picks.get(pick_id)
        return pick.image_path if pick and pick.image_path.is_file() else None

    def take(self, pick_id: str) -> Pick | None:
        """저장할 결과를 꺼낸다. 같은 결과를 두 번 저장하지 않도록 목록에서 뺀다."""
        with self._lock:
            return self._picks.pop(pick_id, None)

    def discard(self, pick: Pick) -> None:
        pick.image_path.unlink(missing_ok=True)

    def _expire(self) -> None:
        limit = time.time() - _KEEP_SECONDS
        for pick_id in [key for key, pick in self._picks.items() if pick.created < limit]:
            self.discard(self._picks.pop(pick_id))
