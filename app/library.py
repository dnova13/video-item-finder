"""영상 파일, 장면과 물건 이미지, DB를 함께 다뤄 서로 어긋나지 않게 한다."""

import re
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

import cv2
import numpy as np

from app.config import Config
from app.jobs import JobError, ReportProgress
from app.storage.db import Database
from app.video.scenes import select_scenes
from app.video.source import FileSource, VideoReadError

VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
_STALE_SECONDS = 24 * 60 * 60


class Library:
    """data/incoming에서 처리하고, 성공한 영상만 data/videos로 옮긴다."""

    def __init__(self, config: Config) -> None:
        self._settings = config.scenes
        self._root = config.data_dir
        self._incoming = self._root / "incoming"
        self._videos = self._root / "videos"
        self._incoming.mkdir(parents=True, exist_ok=True)
        self._videos.mkdir(parents=True, exist_ok=True)
        self.db = Database(self._root / "library.db")
        self._remove_stale_uploads()

    def _remove_stale_uploads(self) -> None:
        """비정상 종료로 남은 임시 파일을 지운다."""
        limit = time.time() - _STALE_SECONDS
        for folder in self._incoming.iterdir():
            if re.fullmatch(r"[0-9a-f]{32}", folder.name) and folder.stat().st_mtime < limit:
                shutil.rmtree(folder, ignore_errors=True)

    def receive(self, video_id: str, file_name: str, stream: BinaryIO) -> Path:
        """업로드한 파일을 임시 폴더에 저장한다."""
        folder = self._incoming / video_id
        folder.mkdir()
        path = folder / f"source{Path(file_name).suffix.lower()}"
        try:
            with path.open("wb") as output:
                shutil.copyfileobj(stream, output, 1024 * 1024)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return path

    def process(self, video_id: str, file_name: str, path: Path, report: ReportProgress) -> None:
        """장면을 골라 저장한다. 실패하면 임시 파일을 모두 지운다."""
        folder = path.parent
        try:
            report(0)
            duration, times = self._extract_scenes(path, folder / "scenes", report)
            final = self._videos / video_id
            folder.rename(final)
            scenes = [
                (scene_time, f"videos/{video_id}/scenes/{name}") for scene_time, name in times
            ]
            try:
                self.db.add_video(video_id, file_name, duration, scenes)
            except BaseException:
                shutil.rmtree(final, ignore_errors=True)
                raise
        except VideoReadError as error:
            raise JobError(str(error)) from error
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def _extract_scenes(
        self, path: Path, output: Path, report: ReportProgress
    ) -> tuple[float, list[tuple[float, str]]]:
        output.mkdir()
        saved: list[tuple[float, str]] = []
        with FileSource(path) as source:

            def frames():
                for frame in source.frames(self._settings.sample_fps):
                    report(frame.time / source.duration if source.duration else 0)
                    yield frame

            quality = [cv2.IMWRITE_JPEG_QUALITY, self._settings.jpeg_quality]
            for scene in select_scenes(frames(), self._settings):
                ok, encoded = cv2.imencode(".jpg", scene.image, quality)
                if not ok:
                    raise JobError("장면 이미지를 저장하지 못했습니다.")
                name = f"{len(saved) + 1:05d}.jpg"
                (output / name).write_bytes(encoded.tobytes())
                saved.append((scene.time, name))
            return source.duration or 0.0, saved

    def add_webcam_scene(
        self, video_id: str | None, time_seconds: float, jpeg: bytes
    ) -> dict[str, Any]:
        """멈춘 웹캠 화면을 장면으로 저장한다. 모아 둘 영상이 없으면 새로 만든다."""
        if video_id is None or not self.db.video_exists(video_id):
            video_id = uuid.uuid4().hex
            self.db.add_video(video_id, f"웹캠 {datetime.now():%Y-%m-%d %H:%M}", 0.0, [])
        folder = self._videos / video_id / "scenes"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{uuid.uuid4().hex}.jpg"
        path.write_bytes(jpeg)
        try:
            scene_id = self.db.add_scene(
                video_id, time_seconds, path.relative_to(self._root).as_posix()
            )
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return {"id": scene_id, "video_id": video_id, "time": time_seconds}

    def _existing(self, relative: str) -> Path | None:
        path = self._root / relative
        return path if path.is_file() else None

    def scene_image(self, scene_id: int) -> Path | None:
        scene = self.db.get_scene(scene_id)
        return self._existing(scene["image_path"]) if scene else None

    def read_scene_image(self, scene_id: int) -> np.ndarray | None:
        path = self.scene_image(scene_id)
        return None if path is None else cv2.imread(str(path), cv2.IMREAD_COLOR)

    def add_item(
        self, scene_id: int, description: str | None, query: str, crop: Path
    ) -> int | None:
        """잘라낸 이미지를 영상 폴더로 옮기고 물건을 저장한다. 장면이 없으면 None."""
        scene = self.db.get_scene(scene_id)
        if scene is None:
            return None
        folder = self._videos / scene["video_id"] / "items"
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}.jpg"
        shutil.move(crop, folder / name)
        try:
            return self.db.add_item(
                scene_id, description, query, f"videos/{scene['video_id']}/items/{name}"
            )
        except BaseException:
            (folder / name).unlink(missing_ok=True)
            raise

    def item_image(self, item_id: int) -> Path | None:
        item = self.db.get_item(item_id)
        return self._existing(item["image_path"]) if item else None

    def delete_item(self, item_id: int) -> bool:
        item = self.db.get_item(item_id)
        if item is None:
            return False
        (self._root / item["image_path"]).unlink(missing_ok=True)
        self.db.delete_item(item_id)
        return True

    def delete(self, video_id: str) -> bool:
        if not self.db.video_exists(video_id):
            return False
        # 파일 삭제가 실패하면 목록에 남겨 다시 지울 수 있게 한다.
        folder = self._videos / video_id
        if folder.exists():
            shutil.rmtree(folder)
        self.db.delete_video(video_id)
        return True
