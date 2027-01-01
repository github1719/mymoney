"""Local offline voice transcription & parsing REST API (zero cloud APIs)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_csrf
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.session import get_db
from app.services import voice_service

router = APIRouter(prefix="/voice", tags=["voice"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB max (~1-2 min clip)


class ParseTextRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=500)


@router.get("/status")
def voice_status(
    _auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> dict:
    installed = voice_service.is_faster_whisper_installed()
    return {
        "enabled": settings.voice_enabled and installed,
        "installed": installed,
        "model": settings.whisper_model,
        "model_downloaded": voice_service.is_model_downloaded() if installed else False,
        "engine": "faster-whisper (local offline)",
    }


@router.post("/parse-text")
def parse_text(
    payload: ParseTextRequest,
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict:
    """Parse spoken or typed shorthand text into pre-filled transaction fields."""
    return voice_service.parse_voice_transcript(db, auth.user.id, payload.transcript)


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Transcribe a short voice clip locally using faster-whisper and parse into form fields."""
    if not settings.voice_enabled:
        raise AppError("voice_disabled", "Local voice entry is disabled in settings.", status.HTTP_400_BAD_REQUEST)
    if not voice_service.is_faster_whisper_installed():
        raise AppError(
            "voice_not_installed",
            "Local speech engine (faster-whisper) is not installed.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise AppError("empty_audio", "No audio data received.", status.HTTP_400_BAD_REQUEST)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise AppError("audio_too_large", "Voice clip exceeds 10 MB limit.", status.HTTP_400_BAD_REQUEST)

    suffix = Path(file.filename or "clip.webm").suffix.lower() or ".webm"
    try:
        transcript = voice_service.transcribe_audio_bytes(audio_bytes, suffix=suffix)
    except Exception as exc:
        raise AppError(
            "transcription_failed",
            f"Could not transcribe audio locally: {exc}",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc

    if not transcript:
        raise AppError(
            "no_speech_detected",
            "Could not hear any speech. Please try speaking closer to the mic.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    return voice_service.parse_voice_transcript(db, auth.user.id, transcript)
