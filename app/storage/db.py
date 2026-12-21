"""영상과 장면 정보를 SQLite에 저장한다."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    id         TEXT PRIMARY KEY,
    file_name  TEXT NOT NULL,
    duration   REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE TABLE IF NOT EXISTS scenes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id   TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    time       REAL NOT NULL,
    image_path TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scenes_video ON scenes(video_id, time);
"""


class Database:
    """요청마다 연결을 새로 열어 여러 스레드에서 안전하게 쓴다."""

    def __init__(self, path: Path) -> None:
        self._path = path
        with self._connect() as connection:
            connection.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:  # 성공하면 커밋, 예외가 나면 롤백
                yield connection
        finally:
            connection.close()

    def add_video(
        self,
        video_id: str,
        file_name: str,
        duration: float,
        scenes: list[tuple[float, str]],
    ) -> None:
        """영상과 장면을 한 번에 저장한다. scenes는 (시간, 이미지 경로) 목록이다."""
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO videos (id, file_name, duration) VALUES (?, ?, ?)",
                (video_id, file_name, duration),
            )
            connection.executemany(
                "INSERT INTO scenes (video_id, time, image_path) VALUES (?, ?, ?)",
                [(video_id, time, path) for time, path in scenes],
            )

    def list_videos(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT v.*, COUNT(s.id) AS scene_count
                FROM videos v LEFT JOIN scenes s ON s.video_id = v.id
                GROUP BY v.id ORDER BY v.created_at DESC, v.rowid DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def video_exists(self, video_id: str) -> bool:
        with self._connect() as connection:
            row = connection.execute("SELECT 1 FROM videos WHERE id = ?", (video_id,)).fetchone()
        return row is not None

    def list_scenes(self, video_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, video_id, time FROM scenes WHERE video_id = ? ORDER BY time",
                (video_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def scene_image_path(self, scene_id: int) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT image_path FROM scenes WHERE id = ?", (scene_id,)
            ).fetchone()
        return row["image_path"] if row else None

    def delete_video(self, video_id: str) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM videos WHERE id = ?", (video_id,))
