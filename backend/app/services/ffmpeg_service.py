from pathlib import Path
import subprocess

def extract_audio(video_path: str, output_path: str) -> str:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", video_path, "-vn",
            "-ac", "1", "-ar", "16000", output_path
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return output_path
