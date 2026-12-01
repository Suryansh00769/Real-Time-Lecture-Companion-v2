from pathlib import Path
import tempfile

from app.services.audio import extract_audio
from app.services.transcription import transcribe_audio

AUDIO_EXTENSIONS = {
    "audio/webm": ".webm",
    "audio/mp4": ".mp4",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
}


def transcribe_live_chunk(audio_bytes: bytes, mime_type: str) -> str:
    extension = AUDIO_EXTENSIONS.get(mime_type.split(";", 1)[0].lower())
    if extension is None:
        raise ValueError("Unsupported live audio format")
    if not audio_bytes:
        raise ValueError("The live audio chunk is empty")

    with tempfile.TemporaryDirectory(prefix="lecture-live-") as temp_dir:
        source_path = Path(temp_dir) / f"chunk{extension}"
        source_path.write_bytes(audio_bytes)
        audio_path = extract_audio(str(source_path))
        transcription = transcribe_audio(audio_path)
        return transcription.text.strip()
