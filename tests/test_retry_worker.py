from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.connection import Base
from app.models.live_transcript import LiveTranscriptChunk
from app.models.retry_job import RetryJob
from app.workers.retry_worker import process_due_jobs, retry_failed_job


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    session = TestingSession()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def make_job(db):
    job = RetryJob(
        kind="live_transcription",
        payload={
            "lecture_id": 1,
            "session_id": "session-1",
            "start_time": 0.0,
            "end_time": 5.0,
            "mime_type": "audio/webm",
            "audio_base64": "dGVzdCBhdWRpbw==",
        },
        status="queued",
        attempts=0,
        max_attempts=3,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_retry_job_saves_transcript_on_success(db):
    job = make_job(db)

    retry_failed_job(
        job.id,
        db=db,
        transcriber=lambda audio_bytes, mime_type: "Recovered words",
    )

    db.refresh(job)
    chunk = db.query(LiveTranscriptChunk).one()
    assert job.status == "completed"
    assert job.last_error is None
    assert chunk.text == "Recovered words"


def test_retry_job_marks_permanent_failure_after_max_attempts(db):
    job = make_job(db)

    def fail(audio_bytes, mime_type):
        raise ValueError("provider unavailable")

    for _ in range(3):
        retry_failed_job(job.id, db=db, transcriber=fail)

    db.refresh(job)
    assert job.status == "permanently_failed"
    assert job.attempts == 3
    assert job.last_error == "provider unavailable"
    assert job.next_retry_at is None


def test_process_due_jobs_skips_future_retry(db):
    job = make_job(db)
    job.status = "queued"
    job.next_retry_at = datetime.max
    db.commit()

    processed = process_due_jobs(
        db=db,
        transcriber=lambda audio_bytes, mime_type: "Should not run",
    )

    assert processed == 0
