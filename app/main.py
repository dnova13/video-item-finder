"""JSON API와 웹 화면을 제공한다. 실행: uv run python -m app.main"""

import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import HOST, Config, load_config
from app.jobs import JobRunner
from app.library import VIDEO_SUFFIXES, Library

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(config: Config) -> FastAPI:
    library = Library(config)
    jobs = JobRunner()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        jobs.close()

    app = FastAPI(title="Video Item Finder", lifespan=lifespan)
    # 다른 사이트가 도메인을 127.0.0.1로 돌려 접근하는 것(DNS 리바인딩)을 막는다.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])

    @app.post("/api/videos", status_code=202)
    def upload_video(file: UploadFile) -> dict:
        # 브라우저에 따라 경로가 섞여 올 수 있어 파일 이름만 남긴다.
        file_name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        if Path(file_name).suffix.lower() not in VIDEO_SUFFIXES:
            allowed = ", ".join(sorted(suffix[1:] for suffix in VIDEO_SUFFIXES))
            raise HTTPException(415, f"지원하지 않는 형식입니다. 지원 형식: {allowed}")
        video_id = uuid.uuid4().hex
        path = library.receive(video_id, file_name, file.file)
        # 영상 하나에 작업 하나이므로 같은 id를 쓴다.
        jobs.submit(video_id, lambda report: library.process(video_id, file_name, path, report))
        return {"job_id": video_id, "video_id": video_id}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "작업을 찾을 수 없습니다.")
        return {
            "id": job.id,
            "status": job.status,
            "progress": job.progress,
            "error": job.error,
        }

    @app.get("/api/videos")
    def list_videos() -> list[dict]:
        return library.db.list_videos()

    @app.get("/api/videos/{video_id}/scenes")
    def list_scenes(video_id: str) -> list[dict]:
        if not library.db.video_exists(video_id):
            raise HTTPException(404, "영상을 찾을 수 없습니다.")
        return [
            {**scene, "image_url": f"/api/scenes/{scene['id']}/image"}
            for scene in library.db.list_scenes(video_id)
        ]

    @app.delete("/api/videos/{video_id}", status_code=204)
    def delete_video(video_id: str) -> Response:
        if not library.delete(video_id):
            raise HTTPException(404, "영상을 찾을 수 없습니다.")
        return Response(status_code=204)

    @app.get("/api/scenes/{scene_id}/image")
    def scene_image(scene_id: int) -> FileResponse:
        path = library.scene_image(scene_id)
        if path is None:
            raise HTTPException(404, "장면 이미지를 찾을 수 없습니다.")
        # 삭제한 이미지가 브라우저 캐시에 남지 않게 한다.
        return FileResponse(path, headers={"Cache-Control": "no-store"})

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def main() -> None:
    config = load_config()
    uvicorn.run(create_app(config), host=HOST, port=config.port)


if __name__ == "__main__":
    main()
