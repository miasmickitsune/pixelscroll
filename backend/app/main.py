from __future__ import annotations

import importlib.util
import logging
import uuid
import re
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles

from .backups import cleanup_backup, create_project_backup, restore_project_backup
from .legacy_import import import_legacy_project
from .config import APP_NAME, APP_VERSION, get_data_root, get_log_root, get_ffmpeg_executable, get_ffprobe_executable
from .db import initialize_catalog
from .jobs import get_job, latest_job, mark_interrupted_jobs, pause_job, start_job
from .runtime_manager import mark_runtime_install_interrupted, runtime_status, start_runtime_install
from .webview2 import get_webview2_version
from .pipelines.audio import generate_project_audio, get_audio_path, list_audio_assets, audition_voice
from .pipelines.assemble import assemble_project_video, get_video_info, get_video_path
from .schemas import (
    BeatCreate, BeatSheetIngest, BeatUpdate, CharacterCreate, CharacterUpdate, GenerateRequest, VoiceAuditionRequest,
    BeatOrderUpdate, GroupingUpdate, ImageStyleUpdate, SavedStylePayload, ImageVersionSelect, ProjectCreate, ProjectDetail, ProjectSettingsUpdate, ProjectSummary,
)
from .services import (create_project, delete_project, get_project, list_projects, update_project_settings,
                       project_thumbnail_path, save_project_thumbnail, remove_project_thumbnail)
from .style_library import (
    list_art_styles, create_art_style, update_art_style, duplicate_art_style, delete_art_style, import_art_styles,
)
from .image_services import (
    bulk_upload_images, get_image_plan, get_unit_image_path, list_unit_versions,
    save_image_style, select_unit_version, upload_unit_image,
)
from .story_services import (
    apply_grouping, character_sheet_path, create_beat, create_character, delete_beat,
    delete_character, get_prompt_text, ingest_beat_json, list_beats, list_characters,
    reorder_beats, save_character_sheet, update_beat, update_character,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_data_root()
    get_log_root()
    initialize_catalog()
    mark_interrupted_jobs()
    mark_runtime_install_interrupted()
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)


@app.exception_handler(Exception)
async def log_unexpected_failure(request: Request, exc: Exception) -> JSONResponse:
    incident_id = uuid.uuid4().hex[:8]
    logger = logging.getLogger("pixelscroll.api")
    logger.error(
        "Unhandled API failure [%s] %s %s: %s",
        incident_id, request.method, request.url.path, exc,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": (
            f"An internal Pixelscroll operation failed ({incident_id}). "
            f"See the log at {get_log_root() / 'pixelscroll.log'} for details."
        )},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, object]:
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@app.get("/api/system/diagnostics")
def diagnostics() -> dict[str, object]:
    ffmpeg = get_ffmpeg_executable()
    ffprobe = get_ffprobe_executable()
    ffmpeg_filters = ""
    ffmpeg_encoders = ""
    if ffmpeg:
        try:
            filters_result = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            encoders_result = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ffmpeg_filters = filters_result.stdout + filters_result.stderr
            ffmpeg_encoders = encoders_result.stdout + encoders_result.stderr
        except (OSError, subprocess.TimeoutExpired):
            pass
    webview2_version = get_webview2_version()
    managed_narration = bool(runtime_status().get("components", {}).get("narration", {}).get("installed"))
    return {
        "app_version": APP_VERSION,
        "executable_path": str(Path(sys.executable).resolve()),
        "python_version": sys.version.split()[0],
        "python_supported_for_release": sys.version_info[:2] == (3, 11),
        "platform": sys.platform,
        "ffmpeg_available": bool(ffmpeg),
        "ffmpeg_path": ffmpeg,
        "ffmpeg_subtitles_available": bool(re.search(r"\bsubtitles\b", ffmpeg_filters)),
        "ffmpeg_libx264_available": "libx264" in ffmpeg_encoders,
        "ffprobe_available": bool(ffprobe),
        "ffprobe_path": ffprobe,
        "numpy_available": managed_narration or importlib.util.find_spec("numpy") is not None,
        "soundfile_available": managed_narration or importlib.util.find_spec("soundfile") is not None,
        "kokoro_available": managed_narration or importlib.util.find_spec("kokoro") is not None,
        "webview2_platform_check_required": bool(sys.platform == "win32" and not webview2_version),
        "webview2_available": bool(webview2_version),
        "webview2_version": webview2_version,
        "data_root": str(get_data_root()),
    }


@app.get("/api/system/runtime")
def system_runtime():
    return runtime_status()


@app.post("/api/system/runtime/install", status_code=202)
def system_runtime_install():
    return start_runtime_install()


@app.get("/api/projects", response_model=list[ProjectSummary])
def projects_list():
    return list_projects()


@app.post("/api/projects", response_model=ProjectDetail, status_code=201)
def projects_create(payload: ProjectCreate):
    return create_project(payload)


@app.get("/api/projects/{project_id}", response_model=ProjectDetail)
def projects_get(project_id: str):
    return get_project(project_id)


@app.patch("/api/projects/{project_id}/settings", response_model=ProjectDetail)
def projects_settings(project_id: str, payload: ProjectSettingsUpdate):
    return update_project_settings(project_id, payload)



@app.post("/api/projects/{project_id}/thumbnail", response_model=ProjectDetail)
def projects_upload_thumbnail(project_id: str, file: UploadFile = File(...)):
    return save_project_thumbnail(project_id, file)


@app.get("/api/projects/{project_id}/thumbnail")
def projects_get_thumbnail(project_id: str):
    path = project_thumbnail_path(project_id)
    if not path.is_file() or path.is_symlink():
        raise HTTPException(status_code=404, detail="Project thumbnail not found")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "no-store"})


@app.delete("/api/projects/{project_id}/thumbnail", response_model=ProjectDetail)
def projects_delete_thumbnail(project_id: str):
    return remove_project_thumbnail(project_id)



@app.get("/api/projects/{project_id}/characters")
def characters_list(project_id: str):
    return list_characters(project_id)


@app.post("/api/projects/{project_id}/characters", status_code=201)
def characters_create(project_id: str, payload: CharacterCreate):
    return create_character(project_id, payload)


@app.patch("/api/projects/{project_id}/characters/{character_id}")
def characters_update(project_id: str, character_id: str, payload: CharacterUpdate):
    return update_character(project_id, character_id, payload)


@app.delete("/api/projects/{project_id}/characters/{character_id}")
def characters_delete(project_id: str, character_id: str):
    return delete_character(project_id, character_id)


@app.post("/api/projects/{project_id}/characters/{character_id}/reference-image")
def characters_upload_sheet(project_id: str, character_id: str, file: UploadFile = File(...)):
    try:
        return save_character_sheet(project_id, character_id, file)
    finally:
        file.file.close()


@app.get("/api/projects/{project_id}/characters/{character_id}/reference-image")
def characters_get_sheet(project_id: str, character_id: str):
    path = character_sheet_path(project_id, character_id)
    return FileResponse(path, media_type="image/png", filename=path.name)


@app.get("/api/projects/{project_id}/beats")
def beats_list(project_id: str):
    return list_beats(project_id)


@app.post("/api/projects/{project_id}/beats", status_code=201)
def beats_create(project_id: str, payload: BeatCreate):
    return create_beat(project_id, payload)


@app.patch("/api/projects/{project_id}/beats/{beat_id}")
def beats_update(project_id: str, beat_id: str, payload: BeatUpdate):
    return update_beat(project_id, beat_id, payload)


@app.delete("/api/projects/{project_id}/beats/{beat_id}")
def beats_delete(project_id: str, beat_id: str):
    return delete_beat(project_id, beat_id)


@app.put("/api/projects/{project_id}/beats/order")
def beats_reorder(project_id: str, payload: BeatOrderUpdate):
    return reorder_beats(project_id, payload.beat_ids)


@app.post("/api/projects/{project_id}/beats/ingest-json")
def beats_ingest_json(project_id: str, payload: BeatSheetIngest):
    return ingest_beat_json(project_id, payload.raw_json)


@app.post("/api/projects/{project_id}/grouping")
def beats_apply_grouping(project_id: str, payload: GroupingUpdate):
    return apply_grouping(project_id, payload)


@app.get("/api/prompts/script-to-json")
def prompt_script_to_json(genre: str = Query(...)):
    return {"prompt": get_prompt_text(genre)}




@app.get("/api/art-styles")
def art_styles_list():
    return list_art_styles()


@app.post("/api/art-styles", status_code=201)
def art_styles_create(payload: SavedStylePayload):
    return create_art_style(payload.name, payload.style)


@app.post("/api/art-styles/import")
def art_styles_import(payload: object = Body(...)):
    return import_art_styles(payload)


@app.put("/api/art-styles/{style_id}")
def art_styles_update(style_id: str, payload: SavedStylePayload):
    return update_art_style(style_id, payload.name, payload.style)


@app.post("/api/art-styles/{style_id}/duplicate", status_code=201)
def art_styles_duplicate(style_id: str):
    return duplicate_art_style(style_id)


@app.delete("/api/art-styles/{style_id}")
def art_styles_delete(style_id: str):
    return delete_art_style(style_id)


@app.get("/api/projects/{project_id}/images/plan")
def images_plan(project_id: str):
    return get_image_plan(project_id)


@app.put("/api/projects/{project_id}/images/style")
def images_style_update(project_id: str, payload: ImageStyleUpdate):
    return save_image_style(project_id, payload.style)


@app.post("/api/projects/{project_id}/image-units/{unit_id}/image")
def images_upload(project_id: str, unit_id: str, file: UploadFile = File(...), missing_only: bool = False):
    try:
        return upload_unit_image(project_id, unit_id, file, missing_only=missing_only)
    finally:
        file.file.close()


@app.get("/api/projects/{project_id}/image-units/{unit_id}/image")
def images_get(project_id: str, unit_id: str):
    path = get_unit_image_path(project_id, unit_id)
    return FileResponse(path, media_type="image/png", filename=path.name)


@app.get("/api/projects/{project_id}/image-units/{unit_id}/versions")
def images_versions(project_id: str, unit_id: str):
    return list_unit_versions(project_id, unit_id)


@app.post("/api/projects/{project_id}/image-units/{unit_id}/select-version")
def images_select_version(project_id: str, unit_id: str, payload: ImageVersionSelect):
    return select_unit_version(project_id, unit_id, payload.version)


@app.post("/api/projects/{project_id}/images/bulk")
def images_bulk_upload(
    project_id: str,
    start_unit_id: str | None = None,
    files: list[UploadFile] = File(...),
):
    return bulk_upload_images(project_id, start_unit_id, files)


@app.get("/api/projects/{project_id}/backup")
def projects_backup(project_id: str, include_exports: bool = Query(default=True)):
    archive_path = create_project_backup(project_id, include_exports=include_exports)
    return FileResponse(
        archive_path,
        media_type="application/zip",
        filename=archive_path.name,
        background=BackgroundTask(cleanup_backup, archive_path),
    )


@app.post("/api/projects/import-legacy", response_model=ProjectDetail, status_code=201)
def projects_import_legacy(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Choose a ZIP archive of a previous Pixelscroll project folder")
    try:
        return import_legacy_project(file)
    finally:
        file.file.close()


@app.post("/api/projects/restore", response_model=ProjectDetail, status_code=201)
def projects_restore(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pixelscroll"):
        raise HTTPException(status_code=400, detail="Choose a .pixelscroll backup file")
    try:
        restored = restore_project_backup(file)
        project = get_project(str(restored["id"]))
        project["restored_with_new_id"] = bool(restored.get("restored_with_new_id"))
        return project
    finally:
        file.file.close()


@app.post("/api/narration/audition")
def narration_audition(payload: VoiceAuditionRequest):
    return Response(audition_voice(payload.text, payload.voice_id, payload.speed), media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.get("/api/projects/{project_id}/audio")
def audio_assets(project_id: str):
    return list_audio_assets(project_id)


@app.get("/api/projects/{project_id}/beats/{beat_id}/audio")
def audio_asset(project_id: str, beat_id: str):
    path = get_audio_path(project_id, beat_id)
    return FileResponse(path, media_type="audio/wav", filename=path.name)


@app.get("/api/projects/{project_id}/video")
def video_info(project_id: str):
    return get_video_info(project_id)


@app.get("/api/projects/{project_id}/video/preview")
def video_preview(project_id: str):
    path = get_video_path(project_id)
    return FileResponse(path, media_type="video/mp4", headers={
        "Cache-Control": "no-store, max-age=0",
        "Pragma": "no-cache",
    })


@app.get("/api/projects/{project_id}/video/download")
def video_download(project_id: str):
    project = get_project(project_id)
    path = get_video_path(project_id)
    safe_title = "".join(ch for ch in str(project["title"]) if ch.isalnum() or ch in " -_").strip() or "Pixelscroll"
    return FileResponse(path, media_type="video/mp4", filename=f"{safe_title}.mp4")


@app.post("/api/projects/{project_id}/generate/audio", status_code=202)
def generate_audio(project_id: str, payload: GenerateRequest = GenerateRequest()):
    return start_job(
        project_id,
        "audio",
        lambda context: generate_project_audio(
            project_id, context, force=payload.force,
            beat_ids=set(payload.beat_ids) if payload.beat_ids else None,
        ),
    )


@app.post("/api/projects/{project_id}/generate/video", status_code=202)
def generate_video(project_id: str, payload: GenerateRequest = GenerateRequest()):
    return start_job(
        project_id,
        "video",
        lambda context: assemble_project_video(project_id, context, force=payload.force),
    )


@app.post("/api/projects/{project_id}/generate/full", status_code=202)
def generate_full(project_id: str, payload: GenerateRequest = GenerateRequest()):
    from .jobs import JobContext

    class StageContext:
        def __init__(self, parent: JobContext, offset: float, scale: float, label: str):
            self.parent, self.offset, self.scale, self.label = parent, offset, scale, label

        def __getattr__(self, name: str):
            # Audio jobs also read job_id and pause_event directly. Keep every
            # normal JobContext attribute available while scaling progress.
            return getattr(self.parent, name)

        def check_pause(self):
            self.parent.check_pause()

        def log(self, message: str, level: str = "info"):
            self.parent.log(message, level)

        def report(self, progress: float, message: str):
            self.parent.report(self.offset + max(0.0, min(1.0, progress)) * self.scale, f"{self.label}: {message}")

    def worker(context: JobContext):
        generate_project_audio(project_id, StageContext(context, 0.0, 0.45, "Narration"), force=payload.force)
        context.check_pause()
        assemble_project_video(project_id, StageContext(context, 0.45, 0.55, "Video"), force=payload.force)

    return start_job(project_id, "full_pipeline", worker)


@app.get("/api/projects/{project_id}/jobs/latest")
def jobs_latest(project_id: str):
    return latest_job(project_id)


@app.get("/api/projects/{project_id}/jobs/{job_id}")
def jobs_get(project_id: str, job_id: str):
    return get_job(project_id, job_id)


@app.post("/api/projects/{project_id}/jobs/{job_id}/pause")
def jobs_pause(project_id: str, job_id: str):
    return pause_job(project_id, job_id)


@app.delete("/api/projects/{project_id}")
def projects_delete(project_id: str):
    return delete_project(project_id)


# The built frontend is mounted last so it cannot shadow API routes.
BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
FRONTEND_DIST = BUNDLE_ROOT / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIST / "app"), name="app-assets")

    @app.get("/{full_path:path}")
    def serve_frontend(full_path: str):
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file() and FRONTEND_DIST in candidate.resolve().parents:
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-store, max-age=0"})
