
from groq import Groq
from pathlib import Path
from app.config import settings


def transcribe_audio(audio_path: str):
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is missing")

    client = Groq(api_key=settings.groq_api_key)

    audio_file_path = Path(audio_path)

    with audio_file_path.open("rb") as audio_file:
        transcription = client.audio.transcriptions.create(
            file=(audio_file_path.name, audio_file.read()),
            model="whisper-large-v3-turbo",
            response_format="verbose_json",
            timestamp_granularities=["segment"],
        )

    return transcription
