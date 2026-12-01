from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.database.connection import get_db
from app.models.lecture import Lecture
from app.models.live_transcript import LiveTranscriptChunk
from app.models.processing_metric import ProcessingMetric
from app.models.retry_job import RetryJob
from app.models.user import User


router = APIRouter(
    prefix="/metrics",
    tags=["Metrics"],
    dependencies=[Depends(get_current_user)],
)


@router.get("")
def get_metrics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    lecture_ids = [
        lecture_id
        for (lecture_id,) in db.query(Lecture.id)
        .filter(Lecture.owner_id == current_user.id)
        .all()
    ]
    metric_query = db.query(ProcessingMetric)
    if lecture_ids:
        metric_query = metric_query.filter(
            ProcessingMetric.metadata_json["lecture_id"]
            .as_integer()
            .in_(lecture_ids)
        )
    else:
        metric_query = metric_query.filter(False)

    metrics = metric_query.all()
    successful = sum(metric.status == "completed" for metric in metrics)
    failed = sum(metric.status == "failed" for metric in metrics)
    average_ms = (
        sum(metric.duration_ms for metric in metrics) / len(metrics)
        if metrics
        else 0
    )
    grouped_metrics: dict[str, list[ProcessingMetric]] = {}
    for metric in metrics:
        grouped_metrics.setdefault(metric.operation, []).append(metric)
    operations = [
        {
            "operation": operation,
            "count": len(group),
            "average_duration_ms": round(
                sum(item.duration_ms for item in group) / len(group),
                2,
            ),
        }
        for operation, group in grouped_metrics.items()
    ]
    retry_jobs = db.query(RetryJob).all()
    retry_counts: dict[str, int] = {}
    for job in retry_jobs:
        if job.payload.get("lecture_id") in lecture_ids:
            retry_counts[job.status] = retry_counts.get(job.status, 0) + 1
    live_chunks = (
        db.query(func.count(LiveTranscriptChunk.id))
        .filter(LiveTranscriptChunk.lecture_id.in_(lecture_ids))
        .scalar()
        or 0
    )
    recent = sorted(
        metrics,
        key=lambda metric: metric.created_at,
        reverse=True,
    )[:20]

    return {
        "total_operations": successful + failed,
        "successful_operations": successful,
        "failed_operations": failed,
        "average_duration_ms": round(float(average_ms), 2),
        "live_transcript_chunks": live_chunks,
        "retry_jobs": retry_counts,
        "operations": operations,
        "recent": [
            {
                "id": metric.id,
                "operation": metric.operation,
                "status": metric.status,
                "duration_ms": round(float(metric.duration_ms), 2),
                "metadata": metric.metadata_json,
                "created_at": metric.created_at,
            }
            for metric in recent
        ],
    }
