import html
import re


MAX_SUBTITLE_BYTES = 5 * 1024 * 1024
MAX_SUBTITLE_SEGMENTS = 50000
_TIME_RANGE = re.compile(r"^\s*(\S+)\s+-->\s+(\S+)")
_TAG = re.compile(r"<[^>]*>")


def _timestamp_seconds(value: str) -> float:
    parts = re.split(r"[:,.]", value)
    if len(parts) == 4:
        hours, minutes, seconds, milliseconds = map(int, parts)
    elif len(parts) == 3:
        hours = 0
        minutes, seconds, milliseconds = map(int, parts)
    else:
        raise ValueError("Invalid subtitle timestamp")
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000


def parse_subtitles(filename: str, content: bytes) -> list[dict]:
    if not filename.lower().endswith((".vtt", ".srt")):
        raise ValueError("YouTube captions must be a VTT or SRT file.")
    if len(content) > MAX_SUBTITLE_BYTES:
        raise ValueError("The subtitle file exceeds 5 MB.")
    try:
        lines = content.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError as exc:
        raise ValueError("The subtitle file must use UTF-8 encoding.") from exc

    segments = []
    index = 0
    while index < len(lines):
        match = _TIME_RANGE.match(lines[index])
        if not match:
            index += 1
            continue

        try:
            start = _timestamp_seconds(match.group(1))
            end = _timestamp_seconds(match.group(2))
        except ValueError as exc:
            raise ValueError("The subtitle file contains an invalid timestamp.") from exc
        index += 1
        text_lines = []
        while index < len(lines) and lines[index].strip():
            text = html.unescape(_TAG.sub("", lines[index])).strip()
            if text:
                text_lines.append(text)
            index += 1

        text = " ".join(text_lines).strip()
        if text and end > start:
            segments.append({"start": start, "end": end, "text": text})
            if len(segments) > MAX_SUBTITLE_SEGMENTS:
                raise ValueError("The subtitle file contains too many captions.")

    if not segments:
        raise ValueError("No subtitle captions were found in the VTT or SRT file.")
    return segments
