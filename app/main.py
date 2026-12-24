"""JSON API와 웹 화면을 제공한다. 실행: uv run python -m app.main"""

import json
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import settings as model_settings
from app.config import HOST, Config, ModelSettings, load_config
from app.jobs import JobRunner
from app.library import VIDEO_SUFFIXES, Library
from app.models.describer import MAX_QUERY_LENGTH, ModelError
from app.models.manager import ModelManager
from app.models.segmenter import NothingSelected
from app.picker import Picker
from app.video.source import FrameSource, VideoReadError, WebcamSource
from app.webcam import Webcam

STATIC_DIR = Path(__file__).resolve().parent / "static"

Query = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUERY_LENGTH)
]


class PickRequest(BaseModel):
    # 장면 이미지 크기에 대한 비율이라 화면 크기와 관계없다.
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class ItemCreate(BaseModel):
    pick_id: str
    query: Query


class CaptureRequest(BaseModel):
    frame_id: int


class ItemUpdate(BaseModel):
    query: Query


# 키는 요청 머리글과 .env 한 줄에 들어가므로 공백과 줄바꿈을 받지 않는다.
OneWord = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^[!-~]*$")
]


class ModelChoice(BaseModel):
    backend: Literal["claude-cli", "cloud-api", "ollama"]
    # 명령 옵션으로 읽히지 않도록 -로 시작하는 이름은 받지 않는다.
    model: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[A-Za-z0-9~][!-~]*$"),
    ]
    base_url: OneWord = ""
    api_key: OneWord = ""


def _image_response(path: Path | None, message: str) -> FileResponse:
    if path is None:
        raise HTTPException(404, message)
    # 삭제한 이미지가 브라우저 캐시에 남지 않게 한다.
    return FileResponse(path, headers={"Cache-Control": "no-store"})


def _item_json(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "video_id": row["video_id"],
        "file_name": row["file_name"],
        "scene_id": row["scene_id"],
        "time": row["time"],
        "description": json.loads(row["description"]) if row["description"] else None,
        "query": row["query"],
        "image_url": f"/api/items/{row['id']}/image",
    }


def _scene_json(scene: dict[str, Any]) -> dict[str, Any]:
    return {**scene, "image_url": f"/api/scenes/{scene['id']}/image"}


def create_app(
    config: Config,
    models: ModelManager | None = None,
    open_camera: Callable[[], FrameSource] | None = None,
) -> FastAPI:
    library = Library(config)
    jobs = JobRunner()
    models = models or ModelManager(config.models)
    picker = Picker(config.data_dir, models)
    webcam = Webcam(open_camera or (lambda: WebcamSource(config.webcam.device)), config.webcam)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        webcam.stop()
        jobs.close()

    app = FastAPI(title="Video Item Finder", lifespan=lifespan)
    # 다른 사이트가 도메인을 127.0.0.1로 돌려 접근하는 것(DNS 리바인딩)을 막는다.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])

    @app.middleware("http")
    async def reject_other_sites(request: Request, call_next):
        # 다른 사이트의 페이지가 몰래 카메라를 켜거나 Claude 사용량을 쓰지 못하게 한다.
        site = request.headers.get("sec-fetch-site", "none")
        if request.url.path.startswith("/api/") and site not in {"none", "same-origin"}:
            return JSONResponse({"detail": "다른 사이트에서 온 요청입니다."}, status_code=403)
        return await call_next(request)

    @app.get("/api/info")
    def info() -> dict:
        return {
            "model_backend": models.settings.backend,
            "model_host": models.host,
            "shops": [{"id": s.id, "name": s.name, "url": s.url} for s in config.shops],
        }

    def chosen(request: ModelChoice) -> ModelSettings:
        try:
            return model_settings.choose(
                models.settings, request.backend, request.model, request.base_url, request.api_key
            )
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/settings")
    def get_settings() -> dict:
        return model_settings.to_json(models.settings)

    @app.put("/api/settings")
    def save_settings(request: ModelChoice) -> dict:
        settings = chosen(request)
        if config.path:
            try:
                model_settings.save(config.path, settings)
            except ValueError as error:
                raise HTTPException(409, str(error)) from error
        models.change(settings)
        return model_settings.to_json(settings)

    @app.post("/api/settings/check")
    def check_settings(request: ModelChoice) -> dict:
        try:
            return model_settings.check(chosen(request))
        except ModelError as error:
            raise HTTPException(503, str(error)) from error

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
        videos = library.db.list_videos()
        for video in videos:
            poster = video.pop("poster_scene_id")
            video["poster_url"] = f"/api/scenes/{poster}/image" if poster else None
        return videos

    @app.get("/api/videos/{video_id}/scenes")
    def list_scenes(video_id: str) -> list[dict]:
        if not library.db.video_exists(video_id):
            raise HTTPException(404, "영상을 찾을 수 없습니다.")
        return [_scene_json(scene) for scene in library.db.list_scenes(video_id)]

    @app.delete("/api/videos/{video_id}", status_code=204)
    def delete_video(video_id: str) -> Response:
        if not library.delete(video_id):
            raise HTTPException(404, "영상을 찾을 수 없습니다.")
        return Response(status_code=204)

    @app.get("/api/scenes/{scene_id}/image")
    def scene_image(scene_id: int) -> FileResponse:
        return _image_response(library.scene_image(scene_id), "장면 이미지를 찾을 수 없습니다.")

    @app.post("/api/scenes/{scene_id}/pick")
    def pick(scene_id: int, request: PickRequest) -> dict:
        image = library.read_scene_image(scene_id)
        if image is None:
            raise HTTPException(404, "장면을 찾을 수 없습니다.")
        try:
            return picker.analyze(scene_id, image, request.x, request.y)
        except NothingSelected as error:
            raise HTTPException(422, "물건을 찾지 못했습니다. 다른 곳을 눌러 주세요.") from error
        except ModelError as error:
            raise HTTPException(503, str(error)) from error

    @app.get("/api/picks/{pick_id}/image")
    def pick_image(pick_id: str) -> FileResponse:
        return _image_response(picker.image(pick_id), "선택 결과를 찾을 수 없습니다.")

    @app.post("/api/items", status_code=201)
    def create_item(request: ItemCreate) -> dict:
        picked = picker.take(request.pick_id)
        if picked is None:
            raise HTTPException(404, "선택 결과가 없습니다. 물건을 다시 선택해 주세요.")
        description = (
            json.dumps(picked.description.to_dict(), ensure_ascii=False)
            if picked.description
            else None
        )
        try:
            item_id = library.add_item(
                picked.scene_id, description, request.query, picked.image_path
            )
        finally:
            picker.discard(picked)  # 옮겼으면 아무 일도 하지 않는다
        if item_id is None:
            raise HTTPException(404, "장면이 삭제되어 저장할 수 없습니다.")
        return _item_json(library.db.get_item(item_id))

    @app.get("/api/items")
    def list_items(video_id: str | None = None) -> list[dict]:
        return [_item_json(row) for row in library.db.list_items(video_id)]

    @app.patch("/api/items/{item_id}")
    def update_item(item_id: int, request: ItemUpdate) -> dict:
        if not library.db.update_item_query(item_id, request.query):
            raise HTTPException(404, "물건을 찾을 수 없습니다.")
        return _item_json(library.db.get_item(item_id))

    @app.delete("/api/items/{item_id}", status_code=204)
    def delete_item(item_id: int) -> Response:
        if not library.delete_item(item_id):
            raise HTTPException(404, "물건을 찾을 수 없습니다.")
        return Response(status_code=204)

    @app.get("/api/items/{item_id}/image")
    def item_image(item_id: int) -> FileResponse:
        return _image_response(library.item_image(item_id), "물건 이미지를 찾을 수 없습니다.")

    @app.post("/api/webcam/start", status_code=204)
    def start_webcam() -> Response:
        try:
            webcam.start()
        except VideoReadError as error:
            raise HTTPException(503, str(error)) from error
        return Response(status_code=204)

    @app.get("/api/webcam/frame")
    def webcam_frame(after: int = 0) -> Response:
        try:
            frame = webcam.latest()
        except VideoReadError as error:
            raise HTTPException(503, str(error)) from error
        if frame is None:
            raise HTTPException(409, "웹캠이 꺼져 있습니다.")
        if frame.id == after:
            return Response(status_code=204)
        headers = {"X-Frame-Id": str(frame.id), "Cache-Control": "no-store"}
        return Response(frame.jpeg, media_type="image/jpeg", headers=headers)

    @app.post("/api/webcam/capture", status_code=201)
    def capture_webcam(request: CaptureRequest) -> dict:
        frame = webcam.find(request.frame_id)
        if frame is None:
            raise HTTPException(409, "멈춘 화면이 사라졌습니다. 다시 멈춰 주세요.")
        scene = library.add_webcam_scene(webcam.video_id, frame.time, frame.jpeg)
        webcam.video_id = scene["video_id"]
        return _scene_json(scene)

    @app.post("/api/webcam/stop", status_code=204)
    def stop_webcam() -> Response:
        webcam.stop()
        return Response(status_code=204)

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def main() -> None:
    config = load_config()
    uvicorn.run(create_app(config), host=HOST, port=config.port)


if __name__ == "__main__":
    main()
