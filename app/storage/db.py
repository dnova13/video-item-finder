"""영상, 장면, 찾은 물건 정보를 SQLite에 저장한다."""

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
CREATE TABLE IF NOT EXISTS items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id    INTEGER NOT NULL REFERENCES scenes(id) ON DELETE CASCADE,
    description TEXT,  -- 설명 JSON, 사용자가 직접 입력했으면 NULL
    query       TEXT NOT NULL,
    image_path  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_scene ON items(scene_id);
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

    def add_scene(self, video_id: str, time: float, image_path: str) -> int:
        """이미 있는 영상에 장면을 더한다. 웹캠처럼 길이가 늘어나는 영상에 쓴다."""
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO scenes (video_id, time, image_path) VALUES (?, ?, ?)",
                (video_id, time, image_path),
            )
            connection.execute(
                "UPDATE videos SET duration = MAX(duration, ?) WHERE id = ?", (time, video_id)
            )
        return int(cursor.lastrowid)

    def list_videos(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT v.*, COUNT(s.id) AS scene_count, MIN(s.id) AS poster_scene_id,
                    (SELECT COUNT(*) FROM items i JOIN scenes s2 ON s2.id = i.scene_id
                     WHERE s2.video_id = v.id) AS item_count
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

    def get_scene(self, scene_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, video_id, time, image_path FROM scenes WHERE id = ?", (scene_id,)
            ).fetchone()
        return dict(row) if row else None

    def add_item(
        self, scene_id: int, description: str | None, query: str, image_path: str
    ) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO items (scene_id, description, query, image_path) VALUES (?, ?, ?, ?)",
                (scene_id, description, query, image_path),
            )
        return int(cursor.lastrowid)

    _ITEM_SELECT = """
        SELECT i.id, i.scene_id, i.description, i.query, i.image_path,
               s.time, s.video_id, v.file_name
        FROM items i
        JOIN scenes s ON s.id = i.scene_id
        JOIN videos v ON v.id = s.video_id
    """

    def list_items(self, video_id: str | None = None) -> list[dict[str, Any]]:
        """영상별로, 영상 안에서는 시간 순서로 돌려준다."""
        where, params = ("WHERE s.video_id = ?", (video_id,)) if video_id else ("", ())
        with self._connect() as connection:
            rows = connection.execute(
                f"{self._ITEM_SELECT} {where} "
                "ORDER BY v.created_at DESC, v.rowid DESC, s.time, i.id",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def get_item(self, item_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(f"{self._ITEM_SELECT} WHERE i.id = ?", (item_id,)).fetchone()
        return dict(row) if row else None

    def update_item_query(self, item_id: int, query: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE items SET query = ? WHERE id = ?", (query, item_id)
            )
        return cursor.rowcount > 0

    def delete_item(self, item_id: int) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM items WHERE id = ?", (item_id,))

    def delete_video(self, video_id: str) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM videos WHERE id = ?", (video_id,))
