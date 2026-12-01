import os
import re
import subprocess
from typing import Any
from pathlib import Path

from app.config import settings


STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "been",
    "before", "being", "but", "can", "could", "did", "does", "during",
    "for", "from", "have", "its", "lecture", "may", "might", "more",
    "not", "our", "should", "that", "their", "the", "them", "then",
    "there", "these", "they", "this", "those", "through", "what",
    "when", "where", "which", "while", "with", "would", "your",
}


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]{3,}", text.lower())
        if token not in STOP_WORDS
    }


def detect_slide_events(
    segments: list[dict[str, Any]],
    pages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not segments or not pages:
        return []

    candidates: list[dict[str, Any]] = []
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        segment_tokens = _tokens(text)
        if not text or not segment_tokens:
            continue

        best_page: dict[str, Any] | None = None
        best_score = 0.0
        for page in pages:
            page_tokens = _tokens(str(page.get("text", "")))
            if not page_tokens:
                continue
            overlap = len(segment_tokens & page_tokens)
            union = len(segment_tokens | page_tokens)
            score = overlap / union if union else 0.0
            if score > best_score:
                best_score = score
                best_page = page

        if best_page is not None and best_score > 0:
            candidates.append(
                {
                    "slide_number": int(best_page["page_number"]),
                    "start_time": float(segment["start"]),
                    "end_time": float(segment["end"]),
                    "confidence": round(best_score, 3),
                }
            )

    if not candidates:
        return []

    merged: list[dict[str, Any]] = []
    for event in candidates:
        if (
            merged
            and merged[-1]["slide_number"] == event["slide_number"]
            and event["start_time"] <= merged[-1]["end_time"]
        ):
            merged[-1]["end_time"] = event["end_time"]
            merged[-1]["confidence"] = max(
                merged[-1]["confidence"],
                event["confidence"],
            )
        else:
            merged.append(event)
    return merged


def _average_hash(pixels: bytes, width: int, height: int) -> int | None:
    if len(pixels) != width * height:
        raise ValueError("Unexpected grayscale frame dimensions")
    if max(pixels) - min(pixels) < 15:
        return None

    values = []
    for row in range(8):
        y_start = row * height // 8
        y_end = (row + 1) * height // 8
        for column in range(8):
            x_start = column * width // 8
            x_end = (column + 1) * width // 8
            cell_values = [
                pixels[y * width + x]
                for y in range(y_start, y_end)
                for x in range(x_start, x_end)
            ]
            values.append(sum(cell_values) // len(cell_values))

    average = sum(values) / len(values)
    result = 0
    for value in values:
        result = (result << 1) | int(value >= average)
    return result


def _video_duration(video_path: str, ffmpeg_path: str) -> float:
    probe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
    ffprobe_path = Path(ffmpeg_path).with_name(probe_name)
    result = subprocess.run(
        [
            str(ffprobe_path),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            video_path,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration = float(result.stdout.strip())
    if duration <= 0:
        raise ValueError("The uploaded video has no measurable duration")
    return duration


def detect_visual_slide_events(
    video_path: str,
    pdf_path: str,
    max_frames: int = 300,
    max_hamming_distance: int = 12,
) -> list[dict[str, Any]]:
    if max_frames < 1:
        raise ValueError("max_frames must be positive")
    if not 0 <= max_hamming_distance <= 64:
        raise ValueError("max_hamming_distance must be between 0 and 64")

    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("Visual slide matching requires PyMuPDF") from exc

    ffmpeg_path = settings.ffmpeg_path or "ffmpeg"
    duration = _video_duration(video_path, ffmpeg_path)
    interval = max(2.0, duration / max_frames)

    pdf_hashes = []
    with fitz.open(pdf_path) as document:
        for page in document:
            matrix = fitz.Matrix(64 / page.rect.width, 64 / page.rect.height)
            pixmap = page.get_pixmap(
                matrix=matrix,
                colorspace=fitz.csGRAY,
                alpha=False,
            )
            pixels = bytes(pixmap.samples)
            pdf_hashes.append(
                _average_hash(pixels, pixmap.width, pixmap.height)
            )

    if not pdf_hashes:
        return []

    frame_result = subprocess.run(
        [
            ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            video_path,
            "-vf",
            f"fps=1/{interval},scale=64:64:flags=area,format=gray",
            "-frames:v",
            str(max_frames),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "pipe:1",
        ],
        check=True,
        capture_output=True,
    )
    frame_size = 64 * 64
    frames = [
        frame_result.stdout[offset : offset + frame_size]
        for offset in range(0, len(frame_result.stdout), frame_size)
        if len(frame_result.stdout[offset : offset + frame_size]) == frame_size
    ]

    matches: list[tuple[float, int, float] | None] = []
    for frame_index, frame in enumerate(frames):
        frame_hash = _average_hash(frame, 64, 64)
        if frame_hash is None:
            matches.append(None)
            continue
        distances = [
            (bin(frame_hash ^ page_hash).count("1"), page_number)
            for page_number, page_hash in enumerate(pdf_hashes, start=1)
            if page_hash is not None
        ]
        if not distances:
            matches.append(None)
            continue
        distance, slide_number = min(distances)
        if distance > max_hamming_distance:
            matches.append(None)
            continue
        timestamp = min(frame_index * interval, duration)
        matches.append((timestamp, slide_number, 1 - distance / 64))

    events: list[dict[str, Any]] = []
    active_slide: int | None = None
    active_start = 0.0
    active_confidences: list[float] = []

    def finish_event(end_time: float) -> None:
        if active_slide is None or not active_confidences:
            return
        events.append(
            {
                "slide_number": active_slide,
                "start_time": active_start,
                "end_time": max(active_start, end_time),
                "confidence": round(
                    sum(active_confidences) / len(active_confidences),
                    3,
                ),
            }
        )

    for frame_index, match in enumerate(matches):
        timestamp = (
            match[0]
            if match
            else min(frame_index * interval, duration)
        )
        slide_number = match[1] if match else None
        if slide_number == active_slide and slide_number is not None:
            active_confidences.append(match[2])
            continue
        if active_slide is not None:
            finish_event(max(active_start, timestamp - 0.001))
        active_slide = slide_number
        if match:
            active_start = match[0]
            active_confidences = [match[2]]
        else:
            active_confidences = []

    if active_slide is not None:
        last_timestamp = matches[-1][0]
        finish_event(min(duration, last_timestamp + interval))
    return events


def find_slide_for_timestamp(slide_events: list[dict], timestamp: float) -> dict | None:
    for event in slide_events:
        if event["start_time"] <= timestamp:
            end = event.get("end_time")
            if end is None or timestamp <= end:
                return event
    return None
