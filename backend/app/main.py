from pathlib import Path
from app.config import settings
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from app.database.connection import Base, engine, get_db
from app.database.migrations import (
    migrate_lecture_ownership,
    migrate_lecture_youtube_video_id,
)
from app.models.lecture import Lecture
from app.models.user import User
from app.models.transcript import Transcript
from app.models.slide import SlideEvent
from app.models.artifact import LectureArtifact
from app.models.live_transcript import LiveTranscriptChunk
from app.models.retry_job import RetryJob
from app.models.processing_metric import ProcessingMetric
from app.models.google_connection import GoogleConnection
from app.models.google_oauth_state import GoogleOAuthState
from app.api.lectures import router as lecture_router
from app.api.live import router as live_router
from app.workers.retry_worker import router as retry_router
from app.api.metrics import router as metrics_router
from app.api.providers import router as providers_router
from app.api.auth import get_current_user, router as auth_router
from sqlalchemy.orm import Session

Base.metadata.create_all(bind=engine)
migrate_lecture_ownership(engine)
migrate_lecture_youtube_video_id(engine)

app = FastAPI(title="Real-Time Lecture Companion API", version="0.1.0")
STORAGE_DIR = Path("storage")
STORAGE_DIR.mkdir(exist_ok=True)
cors_origins = [
    origin.strip()
    if origin.strip().startswith(("http://", "https://"))
    else f"https://{origin.strip()}"
    for origin in settings.frontend_origins.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(providers_router)
app.include_router(lecture_router)
app.include_router(live_router)
app.include_router(retry_router)
app.include_router(metrics_router)


@app.get("/storage/{asset_path:path}", response_class=FileResponse)
def get_storage_asset(
    asset_path: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    storage_root = STORAGE_DIR.resolve()
    file_path = (storage_root / asset_path).resolve()
    if storage_root not in file_path.parents or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    owned_paths = (
        db.query(Lecture.video_path, Lecture.slides_path, Lecture.audio_path)
        .filter(Lecture.owner_id == current_user.id)
        .all()
    )
    is_owned = any(
        stored_path and Path(stored_path).resolve() == file_path
        for lecture_paths in owned_paths
        for stored_path in lecture_paths
    )
    if not is_owned:
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        file_path,
        headers={"Cache-Control": "private, no-store"},
    )

@app.get("/")
def root():
    return {
        "name": "Real-Time Lecture Companion API",
        "status": "running",
        "docs": "/docs",
        "health": "/health",
    }

@app.get("/health")
def health():
    return {"status": "ok"}
