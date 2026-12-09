import logging
import subprocess
import time
from pathlib import Path

from groq import APIError
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.models.lecture import Lecture
from app.models.processing_metric import ProcessingMetric
from app.services.audio import extract_audio
from app.services.transcription import transcribe_audio
from app.services.youtube_transcription import transcribe_youtube

logger = logging.getLogger(__name__)


def process_lecture(
    lecture_id: int,
    session_factory=None,
    audio_extractor=None,
    transcriber=None,
) -> None:
    db: Session = (session_factory or SessionLocal)()
    audio_extractor = audio_extractor or extract_audio
    transcriber = transcriber or transcribe_audio
    started_at = time.perf_counter()
    try:
        lecture = db.query(Lecture).filter(Lecture.id == lecture_id).first()
        if lecture is None:
            logger.error("Cannot process missing lecture %s", lecture_id)
            return

        if lecture.status != "queued":
            logger.info(
                "Skipping lecture %s processing from status %s",
                lecture_id,
                lecture.status,
            )
            return

        lecture.status = "processing"
        db.commit()

        try:
            if lecture.youtube_video_id:
                segments = transcribe_youtube(lecture.youtube_video_id)
                lecture.transcript_segments = segments
                lecture.transcript_text = " ".join(segment["text"] for segment in segments)
            else:
                audio_path = lecture.audio_path
                if not audio_path or not Path(audio_path).is_file():
                    if not lecture.video_path:
                        raise FileNotFoundError("The uploaded video could not be found")
                    audio_path = audio_extractor(lecture.video_path)
                    lecture.audio_path = audio_path
                    db.commit()

                transcription = transcriber(audio_path)
                lecture.transcript_text = transcription.text
                lecture.transcript_segments = transcription.model_dump().get("segments", [])
            lecture.status = "uploaded"
            metric_status = "completed"
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            logger.warning("Lecture %s audio processing failed: %s", lecture_id, exc)
            lecture.status = "failed"
            lecture.transcript_text = (
                "Audio extraction failed. Check FFmpeg and the uploaded video, "
                "then retry processing."
            )
            metric_status = "failed"
        except (APIError, ValueError, RuntimeError) as exc:
            logger.warning("Lecture %s transcription failed: %s", lecture_id, type(exc).__name__)
            lecture.status = "failed"
            lecture.transcript_text = (
                "Automatic transcription failed. Check the Groq API key and "
                "service availability, then retry processing."
            )
            if lecture.youtube_video_id:
                lecture.transcript_text = (
                    "Automatic transcription failed. Check that the video is public "
                    "and that the server's Gemini API key and quota are available."
                )
            metric_status = "failed"

        db.add(
            ProcessingMetric(
                operation="lecture_upload",
                status=metric_status,
                duration_ms=(time.perf_counter() - started_at) * 1000,
                metadata_json={"lecture_id": lecture_id},
            )
        )
        db.commit()
    finally:
        db.close()
