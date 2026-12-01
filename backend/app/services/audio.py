from app.config import settings
import subprocess
from pathlib import Path

def extract_audio(video_path: str) -> str:
    video = Path(video_path)
    audio_path = video.with_suffix(".wav")
    ffmpeg_path = settings.ffmpeg_path or "ffmpeg"

    command = [
        ffmpeg_path,
        "-y",
        "-i", str(video),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(audio_path)
    ]

    subprocess.run(command, check=True)

    return str(audio_path)