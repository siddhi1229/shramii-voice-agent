
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

SUPPORTED_AUDIO_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
}

MAX_AUDIO_SIZE = 20 * 1024 * 1024  # 20 MB


def transcribe_audio_file(audio_path: str) -> str:
    """
    Transcribe a Hindi, English, or mixed-language audio file.
    Returns the original spoken words as text.
    """

    path = Path(audio_path)

    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    mime_type = SUPPORTED_AUDIO_TYPES.get(path.suffix.lower())
    if not mime_type:
        raise ValueError("Unsupported audio format.")

    if path.stat().st_size == 0:
        raise ValueError("Audio file is empty.")

    if path.stat().st_size > MAX_AUDIO_SIZE:
        raise ValueError("Audio file exceeds the 20 MB limit.")

    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("GOOGLE_API_KEY is missing.")

    model = os.getenv(
        "AUDIO_TRANSCRIPTION_MODEL",
        "gemini-3.5-flash-lite"
    )

    client = genai.Client(api_key=api_key)

    try:
        audio_bytes = path.read_bytes()

        response = client.models.generate_content(
            model=model,
            contents=[
                types.Part.from_text(
                    text=(
                        "Transcribe the customer's speech accurately. "
                        "The speaker may use Hindi, English, or both. "
                        "Preserve the original spoken language and words. "
                        "Do not translate, summarize, or invent missing words. "
                        "Return only the transcription."
                    )
                ),
                types.Part.from_bytes(
                    data=audio_bytes,
                    mime_type=mime_type,
                ),
            ],
        )

        transcript = (response.text or "").strip()

        if not transcript:
            raise ValueError("Gemini returned an empty transcription.")

        return transcript

    finally:
        client.close()
