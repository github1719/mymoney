"""Tests for offline local voice status and deterministic INR transcript parser."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.security import login_rate_limiter


def _auth_headers(client: TestClient) -> dict[str, str]:
    login_rate_limiter.reset()
    res = client.post(
        "/api/v1/auth/setup",
        json={
            "username": "voiceowner",
            "display_name": "Voice Owner",
            "password": "StrongPassword#2026",
        },
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_voice_requires_auth(client: TestClient):
    assert client.get("/api/v1/voice/status").status_code == 401
    assert client.post("/api/v1/voice/parse-text", json={"transcript": "milk 50"}).status_code == 401


def test_voice_status_and_parse_phrases(client: TestClient):
    h = _auth_headers(client)

    st = client.get("/api/v1/voice/status").json()
    assert st["engine"] == "faster-whisper (local offline)"
    assert "model" in st

    # Expense + alias match
    r1 = client.post(
        "/api/v1/voice/parse-text",
        headers=h,
        json={"transcript": "Spent 300 on milk"},
    ).json()
    assert r1["transaction_type"] == "expense"
    assert r1["amount"] == "300"
    assert r1["category_name"] == "Groceries"

    # Payment method + commas
    r2 = client.post(
        "/api/v1/voice/parse-text",
        headers=h,
        json={"transcript": "Paid 1,200 for electricity bill via GPay"},
    ).json()
    assert r2["transaction_type"] == "expense"
    assert r2["amount"] == "1200"
    assert r2["payment_method"] == "upi"
    assert r2["category_name"] == "Electricity"

    # Investment + "k" shorthand
    r3 = client.post(
        "/api/v1/voice/parse-text",
        headers=h,
        json={"transcript": "SIP contribution 5k"},
    ).json()
    assert r3["transaction_type"] == "investment"
    assert r3["amount"] == "5000"
    assert r3["category_name"] == "SIP"

    # Income
    r4 = client.post(
        "/api/v1/voice/parse-text",
        headers=h,
        json={"transcript": "Received 95000 monthly salary"},
    ).json()
    assert r4["transaction_type"] == "income"
    assert r4["amount"] == "95000"
    assert r4["category_name"] == "Salary"

    # Refund + yesterday
    yesterday_ist = (datetime.now(ZoneInfo("Asia/Kolkata")) - timedelta(days=1)).strftime("%Y-%m-%d")
    r5 = client.post(
        "/api/v1/voice/parse-text",
        headers=h,
        json={"transcript": "Refund 450 Amazon yesterday"},
    ).json()
    assert r5["transaction_type"] == "refund"
    assert r5["amount"] == "450"
    assert r5["tx_date"] == yesterday_ist


def test_audio_decoder_pyav_19_compatible(tmp_path):
    import struct
    import wave

    from app.services.voice_service import _decode_to_16k_mono_float32

    wav_path = tmp_path / "sample.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        wf.writeframes(struct.pack("<" + "h" * 4800, *([0] * 4800)))

    audio = _decode_to_16k_mono_float32(str(wav_path))
    assert str(audio.dtype) == "float32"
    assert audio.ndim == 1
    assert 1500 <= audio.size <= 1700
