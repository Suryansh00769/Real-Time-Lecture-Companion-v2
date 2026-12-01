import base64
from datetime import datetime, timedelta, timezone
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal, get_db
from app.api.auth import get_current_user
from app.models.lecture import Lecture
from app.models.live_transcript import LiveTranscriptChunk
from app.models.retry_job import RetryJob
from app.models.user import User
from app.services.live_transcription import transcribe_live_chunk


BACKOFF_SECONDS = (5, 30, 120)
router = APIRouter(
    prefix="/retry-jobs",
    tags=["Retry Jobs"],
    dependencies=[Depends(get_current_user)],
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _owned_lecture_ids(db: Session, user: User) -> set[int]:
    return {
        lecture_id
        for (lecture_id,) in db.query(Lecture.id)
        .filter(Lecture.owner_id == user.id)
        .all()
    }


@router.get("")
def list_retry_jobs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture_ids = _owned_lecture_ids(db, current_user)
    jobs = db.query(RetryJob).order_by(RetryJob.created_at.desc()).all()
    jobs = [
        job
        for job in jobs
        if job.payload.get("lecture_id") in lecture_ids
    ]
    return [
        {
            "id": job.id,
            "kind": job.kind,
            "status": job.status,
            "attempts": job.attempts,
            "max_attempts": job.max_attempts,
            "next_retry_at": job.next_retry_at,
            "last_error": job.last_error,
            "created_at": job.created_at,
            "updated_at": job.updated_at,
        }
        for job in jobs
    ]


@router.post("/process")
def process_retry_jobs(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    processed = process_due_jobs(
        db=db,
        limit=limit,
        lecture_ids=_owned_lecture_ids(db, current_user),
    )
    return {"processed": processed}


@router.post("/{job_id}/retry")
def retry_job_now(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.query(RetryJob).filter(RetryJob.id == job_id).first()
    if job is None or job.payload.get("lecture_id") not in _owned_lecture_ids(
        db,
        current_user,
    ):
        raise HTTPException(status_code=404, detail="Retry job not found")
    job = retry_failed_job(job_id, db=db)
    return {
        "id": job.id,
        "status": job.status,
        "attempts": job.attempts,
        "next_retry_at": job.next_retry_at,
        "last_error": job.last_error,
    }


def retry_failed_job(
    job_id: int,
    db: Session | None = None,
    transcriber: Callable[[bytes, str], str] = transcribe_live_chunk,
) -> RetryJob:
    owns_session = db is None
    if db is None:
        db = SessionLocal()

    job = db.query(RetryJob).filter(RetryJob.id == job_id).first()
    if job is None:
        if owns_session:
            db.close()
        raise LookupError(f"Retry job {job_id} not found")

    if job.status in {"completed", "permanently_failed"}:
        if owns_session:
            db.close()
        return job

    job.status = "processing"
    job.attempts += 1
    db.commit()

    try:
        if job.kind != "live_transcription":
            raise ValueError(f"Unsupported retry job kind: {job.kind}")

        audio_bytes = base64.b64decode(job.payload["audio_base64"])
        text = transcriber(audio_bytes, job.payload["mime_type"]).strip()
        if not text:
            raise ValueError("The retry produced an empty transcript")

        if job.payload.get("replace_chunk_id"):
            chunk = (
                db.query(LiveTranscriptChunk)
                .filter(
                    LiveTranscriptChunk.id == job.payload["replace_chunk_id"],
                )
                .first()
            )
            if chunk is not None:
                chunk.text = text
        else:
            db.add(
                LiveTranscriptChunk(
                    lecture_id=job.payload["lecture_id"],
                    session_id=job.payload["session_id"],
                    start_time=job.payload["start_time"],
                    end_time=job.payload["end_time"],
                    text=text,
                )
            )

        job.status = "completed"
        job.last_error = None
        job.next_retry_at = None
        db.commit()
        db.refresh(job)
    except Exception as exc:
        db.rollback()
        job.last_error = str(exc)
        if job.attempts >= job.max_attempts:
            job.status = "permanently_failed"
            job.next_retry_at = None
        else:
            job.status = "queued"
            delay_index = min(job.attempts - 1, len(BACKOFF_SECONDS) - 1)
            job.next_retry_at = utcnow() + timedelta(
                seconds=BACKOFF_SECONDS[delay_index]
            )
        db.commit()
        db.refresh(job)
    finally:
        if owns_session:
            db.close()

    return job


def process_due_jobs(
    db: Session | None = None,
    limit: int = 50,
    transcriber: Callable[[bytes, str], str] = transcribe_live_chunk,
    lecture_ids: set[int] | None = None,
) -> int:
    owns_session = db is None
    if db is None:
        db = SessionLocal()

    now = utcnow()
    query = db.query(RetryJob).filter(
            RetryJob.status == "queued",
            or_(RetryJob.next_retry_at.is_(None), RetryJob.next_retry_at <= now),
        )
    if lecture_ids is not None:
        if not lecture_ids:
            if owns_session:
                db.close()
            return 0
        query = query.filter(RetryJob.payload["lecture_id"].as_integer().in_(lecture_ids))
    jobs = query.order_by(RetryJob.created_at).limit(limit).all()
    for job in jobs:
        retry_failed_job(job.id, db=db, transcriber=transcriber)

    if owns_session:
        db.close()
    return len(jobs)
