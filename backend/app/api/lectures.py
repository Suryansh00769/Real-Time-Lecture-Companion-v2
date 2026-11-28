from pathlib import Path
from uuid import uuid4
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    UploadFile,
    HTTPException,
)
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.models.lecture import Lecture
from app.services.audio import extract_audio
from app.services.transcription import transcribe_audio

router = APIRouter(prefix="/lectures", tags=["Lectures"])
STORAGE = Path("storage")
STORAGE.mkdir(exist_ok=True)

@router.post("/upload")
async def upload_lecture(
    title: str = Form(...),
    video: UploadFile = File(...),
    slides: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    lecture_dir = STORAGE / str(uuid4())
    lecture_dir.mkdir(parents=True, exist_ok=True)

    video_path = lecture_dir / (video.filename or "lecture.mp4")
    slides_path = lecture_dir / (slides.filename or "slides.pdf")

    video_path.write_bytes(await video.read())
    slides_path.write_bytes(await slides.read())

    audio_path = extract_audio(str(video_path))
    transcription = transcribe_audio(audio_path)

    lecture = Lecture(
        title=title,
        video_path=str(video_path),
        slides_path=str(slides_path),
        audio_path=audio_path,
        transcript_text=transcription.text,
        transcript_segments=transcription.model_dump().get("segments", []),
        status="uploaded",
    )
    db.add(lecture)
    db.commit()
    db.refresh(lecture)

    return {
    "id": lecture.id,
    "title": lecture.title,
    "status": lecture.status,
    "transcript": lecture.transcript_text,
    "segments": lecture.transcript_segments,
    }

@router.get("/{lecture_id}")
def get_lecture(
    lecture_id: int,
    db: Session = Depends(get_db),
):
    lecture = db.query(Lecture).filter(
        Lecture.id == lecture_id
    ).first()

    if lecture is None:
        raise HTTPException(
            status_code=404,
            detail="Lecture not found"
        )

    return {
        "id": lecture.id,
        "title": lecture.title,
        "status": lecture.status,
        "video_path": lecture.video_path,
        "slides_path": lecture.slides_path,
        "audio_path": lecture.audio_path,
        "transcript": lecture.transcript_text,
        "segments": lecture.transcript_segments,
        "created_at": lecture.created_at,
    }