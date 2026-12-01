from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.connection import Base
from app.models.lecture import Lecture
from app.models.processing_metric import ProcessingMetric
from app.workers.lecture_worker import process_lecture


@pytest.fixture
def worker_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = testing_session()
    yield db, testing_session
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_process_lecture_saves_transcript_and_marks_upload_complete(
    worker_db,
    tmp_path,
):
    db, session_factory = worker_db
    video_path = tmp_path / "lecture.mp4"
    video_path.write_bytes(b"video")
    lecture = Lecture(
        title="Worker Test",
        video_path=str(video_path),
        status="queued",
    )
    db.add(lecture)
    db.commit()
    lecture_id = lecture.id

    process_lecture(
        lecture_id,
        session_factory=session_factory,
        audio_extractor=lambda path: path,
        transcriber=lambda path: SimpleNamespace(
            text="Processed transcript",
            model_dump=lambda: {
                "segments": [
                    {"start": 0.0, "end": 1.0, "text": "Processed transcript"}
                ]
            },
        ),
    )

    db.expire_all()
    result = db.query(Lecture).filter(Lecture.id == lecture_id).one()
    metric = db.query(ProcessingMetric).one()
    assert result.status == "uploaded"
    assert result.transcript_text == "Processed transcript"
    assert result.transcript_segments[0]["text"] == "Processed transcript"
    assert metric.operation == "lecture_upload"
    assert metric.status == "completed"


def test_process_lecture_marks_audio_extraction_failure_retryable(worker_db):
    db, session_factory = worker_db
    lecture = Lecture(
        title="Failed Worker Test",
        video_path="missing.mp4",
        status="queued",
    )
    db.add(lecture)
    db.commit()
    lecture_id = lecture.id

    def fail_extract(path):
        raise FileNotFoundError("FFmpeg missing")

    process_lecture(
        lecture_id,
        session_factory=session_factory,
        audio_extractor=fail_extract,
        transcriber=lambda path: None,
    )

    db.expire_all()
    result = db.query(Lecture).filter(Lecture.id == lecture_id).one()
    metric = db.query(ProcessingMetric).one()
    assert result.status == "failed"
    assert "retry processing" in result.transcript_text
    assert metric.status == "failed"
