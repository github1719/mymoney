"""100% offline local speech-to-text (faster-whisper) and deterministic INR phrase parser.

Audio is written to a short-lived temp file solely for decoding and deleted immediately.
No audio or transcript ever leaves the local laptop.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import re
import tempfile
import threading
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services import transaction_service

_model_lock = threading.Lock()
_whisper_model: Any = None


def is_faster_whisper_installed() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def is_model_downloaded() -> bool:
    settings = get_settings()
    model_dir = settings.resolved_whisper_model_dir
    if not model_dir.is_dir():
        return False
    # faster-whisper caches HF repos as models--Systran--faster-whisper-<name>
    target = f"faster-whisper-{settings.whisper_model}".lower()
    return any(target in p.name.lower() for p in model_dir.iterdir() if p.is_dir())


def _get_whisper_model():
    global _whisper_model
    with _model_lock:
        if _whisper_model is not None:
            return _whisper_model
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from faster_whisper import WhisperModel

        settings = get_settings()
        model_dir = settings.resolved_whisper_model_dir
        model_dir.mkdir(parents=True, exist_ok=True)
        local_only = is_model_downloaded()
        _whisper_model = WhisperModel(
            settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
            download_root=str(model_dir),
            local_files_only=local_only,
        )
        return _whisper_model


def _decode_to_16k_mono_float32(audio_path: str):
    """Decode browser audio (WebM/OGG/M4A/MP4/WAV) to 16 kHz mono float32 numpy array.

    Avoids faster-whisper's decode_audio() call to av.open(..., metadata_errors="ignore"),
    which fails on PyAV 19+.
    """
    import av
    import numpy as np

    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks: list[np.ndarray] = []

    with av.open(audio_path, mode="r") as container:
        audio_stream = next((s for s in container.streams if s.type == "audio"), None)
        if audio_stream is None:
            raise ValueError("No audio stream found in recording.")
        for frame in container.decode(audio_stream):
            for resampled in resampler.resample(frame):
                arr = resampled.to_ndarray()
                chunks.append(arr.reshape(-1))
        for resampled in resampler.resample(None):
            arr = resampled.to_ndarray()
            chunks.append(arr.reshape(-1))

    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32, copy=False)


def transcribe_audio_bytes(audio_bytes: bytes, suffix: str = ".webm") -> str:
    """Transcribe short audio bytes locally using faster-whisper; temp file always deleted."""
    safe_suffix = suffix if suffix in {".webm", ".ogg", ".wav", ".m4a", ".mp4", ".mp3"} else ".webm"
    fd, tmp_path = tempfile.mkstemp(prefix="mymoney_voice_", suffix=safe_suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(audio_bytes)
        audio_np = _decode_to_16k_mono_float32(tmp_path)
        if audio_np.size == 0:
            return ""
        model = _get_whisper_model()
        segments, _info = model.transcribe(
            audio_np,
            language="en",
            vad_filter=True,
            beam_size=1,
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
        return text
    finally:
        try:
            Path(tmp_path).unlink(missing_ok=True)
        except OSError:
            pass


_INCOME_KEYWORDS = (
    "salary",
    "received",
    "bonus",
    "freelance",
    "freelancing",
    "rental income",
    "earned",
    "got paid",
    "interest received",
    "dividend",
)
_INVESTMENT_KEYWORDS = (
    "sip",
    "mutual fund",
    "invest",
    "invested",
    "investment",
    "stocks",
    "stock",
    "shares",
    "ppf",
    "epf",
    "fixed deposit",
    "fd ",
)
_REFUND_KEYWORDS = ("refund", "refunded", "cashback")
_REIMBURSE_KEYWORDS = ("reimburse", "reimbursed", "reimbursement")
_TRANSFER_KEYWORDS = ("transfer", "transferred", "credit card bill", "cc bill")

_PAYMENT_MAP: list[tuple[tuple[str, ...], str]] = [
    (("credit card", "cc ", "visa", "mastercard"), "credit_card"),
    (("debit card",), "debit_card"),
    (("upi", "gpay", "google pay", "phonepe", "phone pe", "paytm", "bhim"), "upi"),
    (("net banking", "netbanking", "neft", "imps", "rtgs"), "net_banking"),
    (("auto debit", "autodebit", "ecs", "mandate"), "auto_debit"),
    (("cash",), "cash"),
]

_AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr|rupees?)?\s*(\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d{1,2})?)\s*(k|thousand|lakh|lakhs)?\b",
    re.IGNORECASE,
)

_FILLER_RE = re.compile(
    r"\b(?:spent|paid|pay|bought|purchased|received|got|added|add|invested|invest|transferred|transfer|"
    r"refunded|refund|reimbursed|for|on|to|from|of|by|via|using|through|with|in|the|a|an|my|"
    r"rs|rupees|rupee|inr|bucks|today|yesterday|"
    r"upi|gpay|google\s+pay|phonepe|phone\s+pe|paytm|cash|credit\s+card|debit\s+card|net\s+banking|auto\s+debit)\b",
    re.IGNORECASE,
)


def parse_voice_transcript(db: Session, user_id: str, transcript: str) -> dict[str, Any]:
    """Deterministically parse a spoken transaction phrase into pre-filled form fields."""
    raw = " ".join(transcript.strip().split())
    lower = f" {raw.lower()} "

    # 1. Transaction type
    if any(k in lower for k in _REFUND_KEYWORDS):
        tx_type = "refund"
    elif any(k in lower for k in _REIMBURSE_KEYWORDS):
        tx_type = "reimbursement"
    elif any(k in lower for k in _TRANSFER_KEYWORDS):
        tx_type = "transfer"
    elif any(k in lower for k in _INVESTMENT_KEYWORDS):
        tx_type = "investment"
    elif any(k in lower for k in _INCOME_KEYWORDS):
        tx_type = "income"
    else:
        tx_type = "expense"

    # 2. Payment method (optional)
    payment_method: str | None = None
    for keywords, pm in _PAYMENT_MAP:
        if any(k in lower for k in keywords):
            payment_method = pm
            break

    # 3. Date (today / yesterday in IST)
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    if "yesterday" in lower:
        tx_date = (now_ist - timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        tx_date = now_ist.strftime("%Y-%m-%d")

    # 4. Amount extraction (supports 300, 1,200, 1.5k, 5 thousand, 2 lakh)
    amount_str: str | None = None
    cleaned_for_desc = raw
    match = _AMOUNT_RE.search(raw)
    if match:
        num_text = match.group(1).replace(",", "")
        mult_text = (match.group(2) or "").lower()
        dec = Decimal(num_text)
        if mult_text in {"k", "thousand"}:
            dec *= Decimal("1000")
        elif mult_text in {"lakh", "lakhs"}:
            dec *= Decimal("100000")
        if dec > 0:
            amount_str = format(dec.quantize(Decimal("0.01")), "f")
            if amount_str.endswith(".00"):
                amount_str = amount_str[:-3]
            cleaned_for_desc = (raw[: match.start()] + " " + raw[match.end() :]).strip()

    # 5. Clean description
    desc = cleaned_for_desc.replace("₹", " ")
    desc = _FILLER_RE.sub(" ", desc)
    desc = re.sub(r"[,.;:!?]+", " ", desc)
    desc = " ".join(desc.split()).strip()
    if desc:
        desc = desc[0].upper() + desc[1:]
    else:
        desc = raw[:100]

    # 6. Match category using existing offline alias engine!
    suggestion = transaction_service.quick_suggest(db, user_id, f"{desc} {raw}", tx_type)

    return {
        "transcript": raw,
        "transaction_type": tx_type,
        "amount": amount_str,
        "description": desc[:200],
        "tx_date": tx_date,
        "payment_method": payment_method or suggestion.last_used_payment_method or "upi",
        "category_id": suggestion.suggested_category_id,
        "category_name": suggestion.suggested_category_name,
        "account_id": suggestion.last_used_account_id,
    }
