import asyncio
import base64
import logging
import subprocess
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from groq import APIError
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db
from app.api.auth import user_from_token
from app.models.lecture import Lecture
from app.models.live_transcript import LiveTranscriptChunk
from app.models.retry_job import RetryJob
from app.models.processing_metric import ProcessingMetric
from app.services.live_transcription import transcribe_live_chunk

logger = logging.getLogger(__name__)
router = APIRouter()
MAX_CHUNK_BYTES = 8 * 1024 * 1024


class AudioChunkMetadata(BaseModel):
    type: str
    start_time: float = Field(ge=0)
    end_time: float = Field(ge=0)
    mime_type: str

    @model_validator(mode="after")
    def validate_chunk(self):
        if self.type != "audio_chunk":
            raise ValueError("Unsupported live transcription message")
        if self.end_time < self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


@router.websocket("/live/transcription/{lecture_id}")
async def live_transcription(
    websocket: WebSocket,
    lecture_id: int,
    db: Session = Depends(get_db),
):
    await websocket.accept()
    try:
        auth_message = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=10,
        )
        if (
            not isinstance(auth_message, dict)
            or auth_message.get("type") != "authenticate"
        ):
            raise ValueError("Authentication message required")
        user = user_from_token(str(auth_message.get("token", "")), db)
    except (asyncio.TimeoutError, ValueError):
        await websocket.send_json(
            {"type": "error", "message": "Authentication required"}
        )
        await websocket.close(code=4401)
        return
    except HTTPException:
        await websocket.send_json(
            {"type": "error", "message": "Authentication required"}
        )
        await websocket.close(code=4401)
        return
    except WebSocketDisconnect:
        return

    lecture = (
        db.query(Lecture)
        .filter(
            Lecture.id == lecture_id,
            Lecture.owner_id == user.id,
        )
        .first()
    )
    if lecture is None:
        await websocket.send_json(
            {"type": "error", "message": "Lecture not found or access denied"}
        )
        await websocket.close(code=4404)
        return
    if not settings.groq_api_key:
        await websocket.send_json(
            {"type": "error", "message": "Live transcription is not configured"}
        )
        await websocket.close(code=1011)
        return

    session_id = str(uuid4())
    try:
        await websocket.send_json(
            {"type": "session_started", "session_id": session_id}
        )
        while True:
            metadata = await websocket.receive_json()
            if not isinstance(metadata, dict):
                await websocket.send_json(
                    {"type": "error", "message": "Invalid audio chunk metadata"}
                )
                continue
            if metadata.get("type") == "stop":
                await websocket.send_json({"type": "stopped"})
                break

            try:
                chunk = AudioChunkMetadata.model_validate(metadata)
            except (ValidationError, AttributeError):
                await websocket.send_json(
                    {"type": "error", "message": "Invalid audio chunk metadata"}
                )
                continue

            audio_bytes = await websocket.receive_bytes()
            if len(audio_bytes) > MAX_CHUNK_BYTES:
                await websocket.send_json(
                    {
                        "type": "error",
                        "start_time": chunk.start_time,
                        "message": "Audio chunks must be 8 MB or smaller",
                    }
                )
                continue

            try:
                started_at = time.perf_counter()
                text = await asyncio.to_thread(
                    transcribe_live_chunk,
                    audio_bytes,
                    chunk.mime_type,
                )
                duration_ms = (time.perf_counter() - started_at) * 1000
                db.add(
                    ProcessingMetric(
                        operation="live_transcription",
                        status="completed",
                        duration_ms=duration_ms,
                        metadata_json={
                            "lecture_id": lecture_id,
                            "audio_bytes": len(audio_bytes),
                        },
                    )
                )
                db.commit()
            except (
                APIError,
                FileNotFoundError,
                subprocess.CalledProcessError,
                ValueError,
            ) as exc:
                logger.warning("Live audio chunk transcription failed: %s", exc)
                db.add(
                    ProcessingMetric(
                        operation="live_transcription",
                        status="failed",
                        duration_ms=(time.perf_counter() - started_at) * 1000,
                        metadata_json={
                            "lecture_id": lecture_id,
                            "audio_bytes": len(audio_bytes),
                        },
                    )
                )
                retry_job = RetryJob(
                    kind="live_transcription",
                    payload={
                        "lecture_id": lecture_id,
                        "session_id": session_id,
                        "start_time": chunk.start_time,
                        "end_time": chunk.end_time,
                        "mime_type": chunk.mime_type,
                        "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
                    },
                    status="queued",
                    attempts=0,
                    max_attempts=3,
                )
                db.add(retry_job)
                try:
                    db.commit()
                    db.refresh(retry_job)
                except SQLAlchemyError:
                    db.rollback()
                    logger.exception("Could not save live transcription retry job")
                await websocket.send_json(
                    {
                        "type": "error",
                        "start_time": chunk.start_time,
                        "message": "This audio chunk could not be transcribed",
                        "retry_job_id": retry_job.id if retry_job.id else None,
                    }
                )
                continue

            response = {
                "type": "transcript",
                "start_time": chunk.start_time,
                "end_time": chunk.end_time,
                "text": text,
                "session_id": session_id,
            }
            if text:
                transcript_chunk = LiveTranscriptChunk(
                    lecture_id=lecture_id,
                    session_id=session_id,
                    start_time=chunk.start_time,
                    end_time=chunk.end_time,
                    text=text,
                )
                db.add(transcript_chunk)
                try:
                    db.commit()
                    db.refresh(transcript_chunk)
                except SQLAlchemyError:
                    db.rollback()
                    logger.exception("Could not save live transcript chunk")
                    await websocket.send_json(
                        {
                            "type": "error",
                            "start_time": chunk.start_time,
                            "message": "The transcript chunk could not be saved",
                        }
                    )
                    continue
                response["id"] = transcript_chunk.id
            await websocket.send_json(response)
    except WebSocketDisconnect:
        return
    finally:
        if websocket.client_state.name != "DISCONNECTED":
            await websocket.close()
