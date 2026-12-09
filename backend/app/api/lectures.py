import asyncio
import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    UploadFile,
    HTTPException,
)
from groq import APIError
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from app.database.connection import get_db
from app.api.auth import get_current_user
from app.models.lecture import Lecture
from app.models.user import User
from app.models.google_connection import GoogleConnection
from app.models.slide import SlideEvent
from app.models.artifact import LectureArtifact
from app.models.live_transcript import LiveTranscriptChunk
from app.services.rag_service import answer_question, generate_notes
from app.services.quiz_service import generate_quiz
from app.services.media_url import (
    MediaDownloadError,
    MediaLinkError,
    download_public_video,
    extract_youtube_video_id,
)
from app.config import settings
from app.services.subtitles import MAX_SUBTITLE_BYTES, parse_subtitles
from app.services.google_integration import (
    GoogleIntegrationError,
    download_drive_video,
    extract_drive_file_id,
    extract_drive_resource_key,
    get_google_access_token,
    get_youtube_captions,
)
from app.services.slide_service import (
    detect_slide_events,
    detect_visual_slide_events,
)
from app.workers.lecture_worker import process_lecture

router = APIRouter(
    prefix="/lectures",
    tags=["Lectures"],
    dependencies=[Depends(get_current_user)],
)
STORAGE = Path("storage")
STORAGE.mkdir(exist_ok=True)
MAX_VIDEO_BYTES = 500 * 1024 * 1024
MAX_SLIDES_BYTES = 50 * 1024 * 1024


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.get("")
def list_lectures(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lectures = (
        db.query(Lecture)
        .filter(Lecture.owner_id == current_user.id)
        .order_by(Lecture.created_at.desc())
        .all()
    )
    return [
        {
            "id": lecture.id,
            "title": lecture.title,
            "status": lecture.status,
            "created_at": lecture.created_at,
        }
        for lecture in lectures
    ]


class SlideEventCreate(BaseModel):
    slide_number: int = Field(gt=0)
    start_time: float = Field(ge=0)
    end_time: float | None = Field(default=None, ge=0)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def validate_times(self):
        if self.end_time is not None and self.end_time < self.start_time:
            raise ValueError(
                "end_time must be greater than or equal to start_time"
            )
        return self


class SlideEventResponse(SlideEventCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lecture_id: int


class LectureQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    timestamp: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_question(self):
        if not self.question.strip():
            raise ValueError("question must not be blank")
        return self


def _lecture_transcript_segments(lecture: Lecture) -> list[dict]:
    segments = lecture.transcript_segments or []
    if not segments and lecture.transcript_text:
        if lecture.transcript_text.startswith(
            (
                "Automatic transcription is unavailable.",
                "Audio extraction failed.",
                "Automatic transcription failed.",
            )
        ):
            return []
        segments = [{"start": 0, "end": 0, "text": lecture.transcript_text}]
    return [
        segment
        for segment in segments
        if isinstance(segment, dict) and str(segment.get("text", "")).strip()
    ]


def _lecture_temporal_segments(
    segments: list[dict],
    timestamp: float | None,
    window_seconds: float = 120.0,
) -> list[dict]:
    if timestamp is None:
        return segments
    nearby = [
        segment
        for segment in segments
        if float(segment.get("start", 0)) <= timestamp + window_seconds
        and float(segment.get("end", segment.get("start", 0))) >= timestamp - window_seconds
    ]
    if nearby:
        return sorted(
            nearby,
            key=lambda segment: abs(
                (float(segment.get("start", 0)) + float(segment.get("end", 0))) / 2
                - timestamp
            ),
        )
    return segments


def _lecture_pdf_pages(lecture: Lecture) -> list[dict]:
    if not lecture.slides_path:
        return []

    slides_path = Path(lecture.slides_path)
    if not slides_path.is_absolute():
        slides_path = Path.cwd() / slides_path
    if not slides_path.is_file():
        raise HTTPException(
            status_code=422,
            detail="The lecture PDF could not be found",
        )
    try:
        pages = PdfReader(str(slides_path)).pages
        return [
            {
                "page_number": page_number,
                "text": page.extract_text() or "",
            }
            for page_number, page in enumerate(pages, start=1)
        ]
    except (OSError, PdfReadError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail="The lecture PDF text could not be extracted",
        ) from exc


def _lecture_slide_context(
    lecture: Lecture,
    db: Session,
    timestamp: float | None,
    pdf_pages: list[dict],
) -> dict | None:
    if timestamp is None or not lecture.slides_path:
        return None

    slide_event = (
        db.query(SlideEvent)
        .filter(
            SlideEvent.lecture_id == lecture.id,
            SlideEvent.start_time <= timestamp,
            or_(
                SlideEvent.end_time.is_(None),
                SlideEvent.end_time >= timestamp,
            ),
        )
        .order_by(SlideEvent.start_time.desc())
        .first()
    )
    if slide_event is None:
        return None

    if slide_event.slide_number > len(pdf_pages):
        raise HTTPException(
            status_code=422,
            detail="The mapped slide does not exist in the lecture PDF",
        )
    text = pdf_pages[slide_event.slide_number - 1]["text"]

    return {
        "slide_number": slide_event.slide_number,
        "start_time": slide_event.start_time,
        "text": text[:10000],
    }


def _save_lecture_artifact(
    db: Session,
    lecture_id: int,
    kind: str,
    payload: dict,
) -> LectureArtifact:
    artifact = (
        db.query(LectureArtifact)
        .filter(
            LectureArtifact.lecture_id == lecture_id,
            LectureArtifact.kind == kind,
        )
        .first()
    )
    if artifact is None:
        artifact = LectureArtifact(
            lecture_id=lecture_id,
            kind=kind,
            payload=payload,
        )
    else:
        artifact.payload = payload
        artifact.updated_at = utcnow()
    db.add(artifact)
    try:
        db.commit()
        db.refresh(artifact)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Generated {kind} could not be saved",
        ) from exc
    return artifact


def _get_lecture_artifact(
    db: Session,
    lecture_id: int,
    kind: str,
) -> LectureArtifact | None:
    return (
        db.query(LectureArtifact)
        .filter(
            LectureArtifact.lecture_id == lecture_id,
            LectureArtifact.kind == kind,
        )
        .first()
    )


def _get_owned_lecture(
    lecture_id: int,
    db: Session,
    user: User,
) -> Lecture:
    lecture = (
        db.query(Lecture)
        .filter(
            Lecture.id == lecture_id,
            Lecture.owner_id == user.id,
        )
        .first()
    )
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")
    return lecture


@router.post("/upload", status_code=202)
async def upload_lecture(
    background_tasks: BackgroundTasks,
    title: str = Form(...),
    video: UploadFile = File(...),
    slides: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    title = title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="The lecture title is required")
    if len(title) > 200:
        raise HTTPException(status_code=422, detail="The lecture title is too long")

    video_name = (video.filename or "").lower()
    if not video_name.endswith((".mp4", ".mov", ".m4v", ".webm")):
        raise HTTPException(
            status_code=422,
            detail="The lecture video must be an MP4 or other supported video file",
        )

    video_bytes = await video.read(MAX_VIDEO_BYTES + 1)
    if len(video_bytes) > MAX_VIDEO_BYTES:
        raise HTTPException(status_code=413, detail="The lecture video exceeds 500 MB")
    slides_bytes = None
    if slides is not None:
        slides_name = (slides.filename or "").lower()
        if not slides_name.endswith(".pdf"):
            raise HTTPException(
                status_code=422,
                detail="The presentation must be a PDF file",
            )
        slides_bytes = await slides.read(MAX_SLIDES_BYTES + 1)
        if len(slides_bytes) > MAX_SLIDES_BYTES:
            raise HTTPException(status_code=413, detail="The presentation exceeds 50 MB")

    lecture_dir = STORAGE / str(uuid4())
    lecture_dir.mkdir(parents=True, exist_ok=True)

    video_path = lecture_dir / (Path(video.filename or "lecture.mp4").name)
    video_path.write_bytes(video_bytes)
    slides_path = None
    if slides_bytes is not None:
        slides_path = lecture_dir / (Path(slides.filename or "slides.pdf").name)
        slides_path.write_bytes(slides_bytes)

    lecture = Lecture(
        title=title,
        owner_id=current_user.id,
        video_path=str(video_path),
        slides_path=str(slides_path) if slides_path else None,
        status="queued",
    )
    db.add(lecture)
    db.commit()
    db.refresh(lecture)
    background_tasks.add_task(process_lecture, lecture.id)

    return {
        "id": lecture.id,
        "title": lecture.title,
        "status": lecture.status,
        "transcript": lecture.transcript_text,
        "segments": lecture.transcript_segments or [],
    }


@router.post("/upload-link", status_code=202)
async def upload_lecture_link(
    background_tasks: BackgroundTasks,
    title: str = Form(...),
    source_url: str = Form(...),
    slides: UploadFile | None = File(None),
    captions: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    title = title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="The lecture title is required")
    if len(title) > 200:
        raise HTTPException(status_code=422, detail="The lecture title is too long")

    slides_bytes = None
    if slides is not None:
        slides_name = (slides.filename or "").lower()
        if not slides_name.endswith(".pdf"):
            raise HTTPException(
                status_code=422,
                detail="The presentation must be a PDF file",
            )
        slides_bytes = await slides.read(MAX_SLIDES_BYTES + 1)
        if len(slides_bytes) > MAX_SLIDES_BYTES:
            raise HTTPException(status_code=413, detail="The presentation exceeds 50 MB")

    try:
        youtube_video_id = extract_youtube_video_id(source_url)
    except MediaLinkError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    try:
        drive_file_id = extract_drive_file_id(source_url)
        drive_resource_key = extract_drive_resource_key(source_url)
    except GoogleIntegrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    transcript_segments = None
    transcript_text = None
    transcript_warning = None
    if youtube_video_id and captions is not None and captions.filename:
        captions_bytes = await captions.read(MAX_SUBTITLE_BYTES + 1)
        try:
            transcript_segments = parse_subtitles(captions.filename, captions_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        transcript_text = " ".join(
            segment["text"] for segment in transcript_segments
        )
    elif not youtube_video_id and captions is not None and captions.filename:
        raise HTTPException(
            status_code=422,
            detail="Subtitle files are only used with YouTube links.",
        )
    elif youtube_video_id:
        google_connected = (
            db.query(GoogleConnection.id)
            .filter(GoogleConnection.user_id == current_user.id)
            .first()
            is not None
        )
        if google_connected:
            try:
                access_token = await get_google_access_token(db, current_user.id)
                transcript_segments = await get_youtube_captions(
                    youtube_video_id,
                    access_token,
                )
            except GoogleIntegrationError as exc:
                if exc.status_code == 409 or settings.gemini_api_key:
                    transcript_warning = str(exc)
                else:
                    raise HTTPException(
                        status_code=exc.status_code,
                        detail=str(exc),
                    ) from exc
            if transcript_segments:
                transcript_text = " ".join(
                    segment["text"] for segment in transcript_segments
                )
            elif not transcript_warning:
                transcript_warning = (
                    "No editable YouTube captions were available to the connected "
                    "Google account. The video was added as an embed."
                )
        else:
            transcript_warning = (
                "Connect Google to import captions from videos you manage. "
                "The video was added as an embed."
            )

    lecture_dir = STORAGE / str(uuid4())
    saved = False
    try:
        video_path = None
        if not youtube_video_id:
            if drive_file_id:
                try:
                    access_token = await get_google_access_token(db, current_user.id)
                    video_path = await download_drive_video(
                        drive_file_id,
                        access_token,
                        lecture_dir,
                        drive_resource_key,
                    )
                except GoogleIntegrationError as exc:
                    raise HTTPException(
                        status_code=exc.status_code,
                        detail=str(exc),
                    ) from exc
            else:
                try:
                    video_path = await asyncio.to_thread(
                        download_public_video,
                        source_url,
                        lecture_dir,
                    )
                except (MediaLinkError, MediaDownloadError) as exc:
                    raise HTTPException(
                        status_code=exc.status_code,
                        detail=str(exc),
                    ) from exc

        slides_path = None
        if slides_bytes is not None:
            lecture_dir.mkdir(parents=True, exist_ok=True)
            slides_path = lecture_dir / "slides.pdf"
            slides_path.write_bytes(slides_bytes)
        auto_transcribe = bool(
            youtube_video_id and not transcript_segments and settings.gemini_api_key
        )
        if auto_transcribe:
            transcript_warning = None
        lecture = Lecture(
            title=title,
            owner_id=current_user.id,
            video_path=str(video_path) if video_path else None,
            youtube_video_id=youtube_video_id,
            slides_path=str(slides_path) if slides_path else None,
            transcript_text=transcript_text,
            transcript_segments=transcript_segments,
            status="queued" if video_path or auto_transcribe else "uploaded",
        )
        db.add(lecture)
        db.commit()
        db.refresh(lecture)
        saved = True
        if lecture.status == "queued":
            background_tasks.add_task(process_lecture, lecture.id)
        return {
            "id": lecture.id,
            "title": lecture.title,
            "status": lecture.status,
            "transcript": lecture.transcript_text,
            "segments": lecture.transcript_segments or [],
            "youtube_video_id": lecture.youtube_video_id,
            "warning": transcript_warning,
        }
    finally:
        if not saved and lecture_dir.exists():
            shutil.rmtree(lecture_dir, ignore_errors=True)


@router.post("/{lecture_id}/process", status_code=202)
def retry_lecture_processing(
    lecture_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)
    youtube_needs_transcript = bool(
        lecture.youtube_video_id
        and lecture.status == "uploaded"
        and not _lecture_transcript_segments(lecture)
    )
    if lecture.status != "failed" and not youtube_needs_transcript:
        raise HTTPException(
            status_code=409,
            detail="This lecture is already processing or has a transcript.",
        )

    if lecture.youtube_video_id and not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="YouTube transcription is not configured on the server.")
    updated = db.query(Lecture).filter(
        Lecture.id == lecture.id,
        Lecture.status == lecture.status,
        Lecture.transcript_text == lecture.transcript_text,
    ).update({"status": "queued", "transcript_text": None})
    if not updated:
        raise HTTPException(status_code=409, detail="Lecture status changed. Refresh and try again.")
    db.commit()
    background_tasks.add_task(process_lecture, lecture.id)
    return {"id": lecture.id, "status": lecture.status}

@router.get("/{lecture_id}")
def get_lecture(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    return {
        "id": lecture.id,
        "title": lecture.title,
        "status": lecture.status,
        "video_path": lecture.video_path,
        "slides_path": lecture.slides_path,
        "audio_path": lecture.audio_path,
        "youtube_video_id": lecture.youtube_video_id,
        "transcript": lecture.transcript_text,
        "segments": lecture.transcript_segments,
        "created_at": lecture.created_at,
    }


@router.get("/{lecture_id}/live-transcript")
def get_live_transcript(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    chunks = (
        db.query(LiveTranscriptChunk)
        .filter(LiveTranscriptChunk.lecture_id == lecture_id)
        .order_by(LiveTranscriptChunk.created_at, LiveTranscriptChunk.id)
        .all()
    )
    return [
        {
            "id": chunk.id,
            "session_id": chunk.session_id,
            "start_time": chunk.start_time,
            "end_time": chunk.end_time,
            "text": chunk.text,
            "created_at": chunk.created_at,
        }
        for chunk in chunks
    ]


@router.post("/{lecture_id}/captions")
async def add_lecture_captions(
    lecture_id: int,
    captions: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)
    if not lecture.youtube_video_id:
        raise HTTPException(status_code=422, detail="Caption uploads are for YouTube lectures.")
    if lecture.status in {"queued", "processing"}:
        raise HTTPException(status_code=409, detail="Wait for automatic transcription to finish before adding captions.")
    try:
        segments = parse_subtitles(
            captions.filename or "", await captions.read(MAX_SUBTITLE_BYTES + 1)
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    transcript = " ".join(segment["text"] for segment in segments)
    updated = db.query(Lecture).filter(
        Lecture.id == lecture.id, Lecture.status.notin_(["queued", "processing"])
    ).update({
        "transcript_segments": segments,
        "transcript_text": transcript,
        "status": "uploaded",
    })
    if not updated:
        raise HTTPException(status_code=409, detail="Automatic transcription has started.")
    db.commit()
    return {"segments": segments, "transcript": transcript, "status": "uploaded"}


@router.post("/{lecture_id}/ask")
def ask_lecture_question(
    lecture_id: int,
    request: LectureQuestion,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    segments = _lecture_temporal_segments(
        _lecture_transcript_segments(lecture),
        request.timestamp,
    )
    pdf_pages = _lecture_pdf_pages(lecture)
    if not segments and not any(page["text"].strip() for page in pdf_pages):
        raise HTTPException(
            status_code=422,
            detail=(
                "This lecture has no transcript or selectable PDF text to ask "
                "questions about"
            ),
        )

    try:
        slide_source = _lecture_slide_context(
            lecture,
            db,
            request.timestamp,
            pdf_pages,
        )
        result = answer_question(
            segments,
            request.question.strip(),
            slide_text=slide_source["text"] if slide_source else "",
            pdf_pages=pdf_pages,
        )
        if slide_source:
            result["slide_source"] = slide_source
        return result
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except APIError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI question service failed; please try again",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI question service returned an invalid answer",
        ) from exc


@router.post("/{lecture_id}/notes")
def create_lecture_notes(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    segments = _lecture_transcript_segments(lecture)
    if not segments:
        raise HTTPException(
            status_code=422,
            detail="This lecture does not have a transcript for note generation",
        )

    try:
        notes = generate_notes(segments)
        artifact = _save_lecture_artifact(
            db,
            lecture_id,
            "notes",
            {"notes": notes},
        )
        return {
            "notes": artifact.payload["notes"],
            "updated_at": artifact.updated_at,
        }
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except APIError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI notes service failed; please try again",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI notes service returned invalid notes",
        ) from exc


@router.get("/{lecture_id}/notes")
def get_lecture_notes(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)
    artifact = _get_lecture_artifact(db, lecture_id, "notes")
    return {
        "notes": artifact.payload["notes"] if artifact else [],
        "updated_at": artifact.updated_at if artifact else None,
    }


@router.post("/{lecture_id}/quiz")
def create_lecture_quiz(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    segments = _lecture_transcript_segments(lecture)
    if not segments:
        raise HTTPException(
            status_code=422,
            detail="This lecture does not have a transcript for quiz generation",
        )

    try:
        questions = generate_quiz(segments)
        artifact = _save_lecture_artifact(
            db,
            lecture_id,
            "quiz",
            {"questions": questions},
        )
        return {
            "questions": artifact.payload["questions"],
            "updated_at": artifact.updated_at,
        }
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except APIError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI quiz service failed; please try again",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI quiz service returned an invalid quiz",
        ) from exc


@router.get("/{lecture_id}/quiz")
def get_lecture_quiz(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)
    artifact = _get_lecture_artifact(db, lecture_id, "quiz")
    return {
        "questions": artifact.payload["questions"] if artifact else [],
        "updated_at": artifact.updated_at if artifact else None,
    }


@router.get("/{lecture_id}/slides", response_model=list[SlideEventResponse])
def get_slide_events(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    return (
        db.query(SlideEvent)
        .filter(SlideEvent.lecture_id == lecture_id)
        .order_by(SlideEvent.start_time)
        .all()
    )


@router.post(
    "/{lecture_id}/slides/detect",
    response_model=list[SlideEventResponse],
)
def detect_lecture_slide_events(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    segments = _lecture_transcript_segments(lecture)
    pdf_pages = _lecture_pdf_pages(lecture)
    detected = detect_slide_events(segments, pdf_pages)
    if not detected:
        raise HTTPException(
            status_code=422,
            detail="Automatic slide detection found no reliable matches",
        )

    db.query(SlideEvent).filter(SlideEvent.lecture_id == lecture_id).delete()
    slide_events = [
        SlideEvent(
            lecture_id=lecture_id,
            slide_number=item["slide_number"],
            start_time=item["start_time"],
            end_time=item["end_time"],
            confidence=item["confidence"],
        )
        for item in detected
    ]
    db.add_all(slide_events)
    db.commit()
    for event in slide_events:
        db.refresh(event)
    return slide_events


@router.post(
    "/{lecture_id}/slides/detect-visual",
    response_model=list[SlideEventResponse],
)
def detect_visual_lecture_slide_events(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)
    if not lecture.video_path or not lecture.slides_path:
        raise HTTPException(
            status_code=422,
            detail="Visual slide detection requires a lecture video and PDF",
        )

    video_path = Path(lecture.video_path)
    slides_path = Path(lecture.slides_path)
    if not video_path.is_absolute():
        video_path = Path.cwd() / video_path
    if not slides_path.is_absolute():
        slides_path = Path.cwd() / slides_path
    if not video_path.is_file() or not slides_path.is_file():
        raise HTTPException(
            status_code=422,
            detail="The lecture video or PDF could not be found",
        )

    try:
        detected = detect_visual_slide_events(
            str(video_path),
            str(slides_path),
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Visual slide detection could not process the video",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not detected:
        raise HTTPException(
            status_code=422,
            detail="No slide matches were detected in the video",
        )

    db.query(SlideEvent).filter(SlideEvent.lecture_id == lecture_id).delete()
    slide_events = [
        SlideEvent(
            lecture_id=lecture_id,
            slide_number=item["slide_number"],
            start_time=item["start_time"],
            end_time=item["end_time"],
            confidence=item["confidence"],
        )
        for item in detected
    ]
    db.add_all(slide_events)
    db.commit()
    for event in slide_events:
        db.refresh(event)
    return slide_events


@router.post(
    "/{lecture_id}/slides",
    response_model=list[SlideEventResponse],
)
def replace_slide_events(
    lecture_id: int,
    events: list[SlideEventCreate],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture = _get_owned_lecture(lecture_id, db, current_user)

    if lecture.slides_path:
        slides_path = Path(lecture.slides_path)
        if not slides_path.is_absolute():
            slides_path = Path.cwd() / slides_path

        if not slides_path.is_file():
            raise HTTPException(
                status_code=422,
                detail="The lecture PDF could not be found",
            )

        try:
            pdf_page_count = len(PdfReader(str(slides_path)).pages)
        except Exception as exc:
            raise HTTPException(
                status_code=422,
                detail="The lecture slides could not be read as a PDF",
            ) from exc

        for event in events:
            if event.slide_number > pdf_page_count:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Slide {event.slide_number} does not exist; "
                        f"the PDF has {pdf_page_count} "
                        f"{'page' if pdf_page_count == 1 else 'pages'}"
                    ),
                )

    previous_end = -1.0
    normalized_events: list[SlideEventCreate] = []
    for event in sorted(events, key=lambda item: item.start_time):
        if event.end_time is not None and event.end_time < event.start_time:
            raise HTTPException(
                status_code=422,
                detail="A slide end_time must be greater than or equal to its start_time",
            )
        if event.start_time < previous_end:
            raise HTTPException(
                status_code=422,
                detail="Slide event intervals must not overlap",
            )
        previous_end = (
            event.end_time
            if event.end_time is not None
            else float("inf")
        )
        normalized_events.append(event)

    db.query(SlideEvent).filter(SlideEvent.lecture_id == lecture_id).delete()

    slide_events = [
        SlideEvent(
            lecture_id=lecture_id,
            slide_number=event.slide_number,
            start_time=event.start_time,
            end_time=event.end_time,
            confidence=event.confidence,
        )
        for event in normalized_events
    ]
    db.add_all(slide_events)
    db.commit()

    for event in slide_events:
        db.refresh(event)

    return slide_events
