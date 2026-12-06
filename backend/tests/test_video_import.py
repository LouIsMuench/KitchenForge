"""Phase 8 DoD (SPEC.md section 12): video import as an asynchronous job.

LLM and transcription are mocked through `llm._open` (conftest `calls`).
ffmpeg is mocked in the API tests; `test_real_ffmpeg_60s_video` uses the real
binary and is skipped where none is installed (run it in the container).
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import tempfile
import urllib.error
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, func, select

from app.models import Recipe
from app.services import keystore, video

KEY, T_KEY = "sk-chat-key-abcd1234", "sk-transcribe-key-7777"
MP4_HEAD = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
DRAFT = {
    "title": "Video-Pfanne", "description": None, "servings": 2,
    "ingredients": [{"name": "Zwiebel", "amount": 100, "unit": "g", "amount_g_estimate": None, "optional": False}],
    "steps": ["Anbraten."], "notes": ["Gesagt 2 EL, eingeblendet 1 EL"],
}


def _answer(content: dict) -> bytes:
    return json.dumps({"choices": [{"message": {"content": json.dumps(content)}}]}).encode()


@pytest.fixture(autouse=True)
def configured():
    keystore.save(keystore.AiSettings(
        model="m", api_key=KEY, transcribe_model="openai/whisper-1", transcribe_api_key=T_KEY))
    yield
    keystore.clear()


@pytest.fixture
def workdirs(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    made: list[Path] = []
    real = tempfile.mkdtemp

    def record(*args, **kwargs):
        made.append(Path(real(*args, **kwargs)))
        return str(made[-1])

    monkeypatch.setattr(tempfile, "mkdtemp", record)
    return made


@pytest.fixture
def fake_ffmpeg(monkeypatch: pytest.MonkeyPatch):
    state = {"duration": 60.0, "audio": True}
    monkeypatch.setattr(video, "probe", lambda path, fmt: (state["duration"], state["audio"]))
    monkeypatch.setattr(video, "extract_audio", lambda path, fmt, out: b"RIFF-wav")
    monkeypatch.setattr(video, "extract_frames", lambda path, fmt, out: [])
    return state


def _post(client: TestClient, clip: bytes = MP4_HEAD, **extra):
    return client.post("/api/recipe-import/video", files={"video": ("x.mp4", clip, "video/mp4")}, **extra)


def _job(client: TestClient, job_id: int) -> dict:
    response = client.get(f"/api/recipe-import/jobs/{job_id}")
    assert response.status_code == 200, response.text
    return response.json()


# ------------------------------------------------------------------ pure


def test_spread_keeps_ends_and_caps() -> None:
    assert video.spread(list(range(5)), 8) == [0, 1, 2, 3, 4]
    picked = video.spread(list(range(100)), 8)
    assert len(picked) == 8 and picked[0] == 0 and picked[-1] == 99
    assert picked == sorted(set(picked))


def test_sniff_format() -> None:
    assert video.sniff_format(MP4_HEAD) == "mov"
    assert video.sniff_format(b"\x1a\x45\xdf\xa3" + b"\x00" * 8) == "matroska"
    assert video.sniff_format(b"#EXTM3U\nhttp://evil/") is None


# ------------------------------------------------------------- API, mocked


def test_job_done_with_transcript_and_temp_files_gone(
    client: TestClient, session: Session, calls, workdirs, fake_ffmpeg
) -> None:
    calls.reply = [json.dumps({"text": "Zwei Esslöffel Öl"}).encode(), _answer(DRAFT)]
    response = _post(client, data={"text": "Beschreibung"})
    assert response.status_code == 202, response.text
    job = _job(client, response.json()["job_id"])
    assert job["status"] == "done" and job["error"] is None
    assert job["draft"]["title"] == "Video-Pfanne"
    assert job["draft"]["ingredients"][0]["status"] == "matched"
    assert session.exec(select(func.count()).select_from(Recipe)).one() == 3  # seed only

    transcription, chat = calls
    assert transcription.full_url.endswith("/audio/transcriptions")
    assert transcription.get_header("Authorization") == f"Bearer {T_KEY}"
    assert b'name="model"\r\n\r\nopenai/whisper-1' in transcription.data
    assert chat.get_header("Authorization") == f"Bearer {KEY}"
    texts = [part["text"] for part in json.loads(chat.data)["messages"][0]["content"] if part["type"] == "text"]
    assert any("Zwei Esslöffel Öl" in t and "eingeblendete Text" in t for t in texts)
    assert workdirs and not any(path.exists() for path in workdirs)


def test_job_without_transcription_settings_notes_it(client: TestClient, calls, fake_ffmpeg) -> None:
    keystore.save(keystore.AiSettings(model="m", api_key=KEY))
    calls.reply = _answer(DRAFT)
    job = _job(client, _post(client).json()["job_id"])
    assert job["status"] == "done" and len(calls) == 1
    assert job["draft"]["notes"][0] == video.NO_TRANSCRIPTION


def test_failed_job_reports_error_and_cleans_up(client: TestClient, calls, workdirs, fake_ffmpeg) -> None:
    calls.reply = urllib.error.HTTPError("https://x", 401, "no", {}, io.BytesIO(T_KEY.encode()))
    job = _job(client, _post(client).json()["job_id"])
    assert job == {"id": job["id"], "status": "failed", "error": "Transkription: API-Key ungültig.", "draft": None}
    assert not any(path.exists() for path in workdirs)


@pytest.mark.parametrize("data,duration,detail", [
    (b"#EXTM3U\nfile:///etc/passwd", 60.0, "Bitte ein MP4- oder WebM-Video wählen."),
    (MP4_HEAD, 181.0, "Das Video darf höchstens 3 Minuten lang sein."),
])
def test_rejected_video_is_422_and_cleaned_up(
    client: TestClient, calls, workdirs, fake_ffmpeg, data, duration, detail
) -> None:
    fake_ffmpeg["duration"] = duration
    response = _post(client, clip=data)
    assert (response.status_code, response.json()["detail"]) == (422, detail)
    assert workdirs and not any(path.exists() for path in workdirs)
    assert calls == []


def test_not_configured_is_409(client: TestClient, calls, workdirs) -> None:
    keystore.clear()
    assert _post(client).status_code == 409
    assert workdirs == [] and calls == []


def test_unknown_job_is_404(client: TestClient) -> None:
    assert client.get("/api/recipe-import/jobs/999").status_code == 404


def test_restart_fails_unfinished_jobs(client: TestClient, session: Session) -> None:
    job = video.create_job(session)
    video.fail_unfinished_jobs(session)
    assert _job(client, job.id)["status"] == "failed"


# ------------------------------------------------------------ real ffmpeg


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed (runs in the container)")
def test_real_ffmpeg_60s_video(client: TestClient, calls, workdirs, tmp_path: Path) -> None:
    clip = tmp_path / "clip.mp4"
    # 60 s, six hard colour cuts plus a sine tone: scene changes and an audio track.
    colours = ["red", "green", "blue", "white", "black", "yellow"]
    inputs = [arg for c in colours for arg in ("-f", "lavfi", "-i", f"color={c}:s=320x240:d=10:r=10")]
    concat = "".join(f"[{i}:v]" for i in range(6)) + "concat=n=6:v=1:a=0[v]"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *inputs, "-f", "lavfi", "-i", "sine=f=440:d=60",
         "-filter_complex", concat, "-map", "[v]", "-map", "6:a", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(clip)],
        check=True, timeout=120,
    )
    calls.reply = [json.dumps({"text": "Hallo"}).encode(), _answer(DRAFT)]
    response = _post(client, clip=clip.read_bytes())
    assert response.status_code == 202, response.text
    job = _job(client, response.json()["job_id"])
    assert job["status"] == "done", job

    assert calls[0].data.count(b"RIFF") == 1  # a real WAV went to transcription
    frames = [p for p in json.loads(calls[1].data)["messages"][0]["content"] if p["type"] == "image_url"]
    assert 2 <= len(frames) <= video.MAX_FRAMES
    assert all(f["image_url"]["url"].startswith("data:image/webp;base64,") for f in frames)
    assert not any(path.exists() for path in workdirs)
