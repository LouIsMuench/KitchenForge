"""Video recipe import (SPEC.md section 6.8, phase 8).

ffmpeg turns a screen recording into a mono 16 kHz audio track and at most 8
key frames; the job then transcribes, asks the chat model once and stores the
unmatched draft on the `ImportJob` row. Matching happens when the draft is
fetched, so it always sees the current ingredient catalogue.

The video is untrusted input: only MP4/MOV and WebM/Matroska are accepted, and
the demuxer is forced from the file's magic bytes, so playlist or concat
formats that reference other files or URLs never get parsed.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
from datetime import timedelta
from pathlib import Path

from sqlmodel import Session, select

from app.db import engine
from app.models import JOB_DONE, JOB_FAILED, JOB_QUEUED, JOB_RUNNING, ImportJob, utcnow
from app.services import images, keystore, llm, recipe_import

log = logging.getLogger(__name__)

MAX_BYTES = 100 * 1024 * 1024  # SPEC.md section 6.8
MAX_SECONDS = 180
MAX_FRAMES = 8
# TODO(ANNahme): SPEC names no scene threshold; 0.3 is ffmpeg's common choice.
SCENE_THRESHOLD = 0.3
# shortcut: only the first 200 scene changes are thinned to 8, so a very
# cut-heavy clip loses its end; spread over time (fps filter) if that happens.
MAX_CANDIDATES = 200
# TODO(ANNahme): timeouts sized for a 3-min 1080p clip on a Pi 4.
PROBE_TIMEOUT, AUDIO_TIMEOUT, FRAMES_TIMEOUT = 30, 120, 300
JOB_RETENTION = timedelta(days=1)
NO_TRANSCRIPTION = "Ton nicht transkribiert – Transkription in den Einstellungen einrichten."

# SPEC.md section 6.8: at most one job at a time on the Pi.
_lock = threading.Lock()


class VideoError(Exception):
    """A German message for the UI (422 in the request, `error` in a job)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def sniff_format(head: bytes) -> str | None:
    """The ffmpeg demuxer for the file's magic bytes, or None."""
    if head[4:8] == b"ftyp":
        return "mov"  # MP4, MOV, 3GP – Android's screen recorder writes MP4
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "matroska"  # WebM / MKV
    return None


def spread(items: list, k: int) -> list:
    """At most `k` items, evenly spread, keeping the first and the last."""
    if len(items) <= k:
        return items
    return [items[round(i * (len(items) - 1) / (k - 1))] for i in range(k)]


def _run(args: list[str], timeout: int) -> str:
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False
        )
    except FileNotFoundError:
        raise VideoError("ffmpeg ist auf dem Server nicht installiert.") from None
    except subprocess.TimeoutExpired:
        raise VideoError("Video-Verarbeitung dauerte zu lange.") from None
    if result.returncode != 0:
        raise VideoError("Video nicht lesbar.")
    return result.stdout


def probe(path: Path, fmt: str) -> tuple[float, bool]:
    """Duration in seconds and whether the file has an audio track."""
    out = _run(
        ["ffprobe", "-v", "error", "-f", fmt, "-show_entries",
         "format=duration:stream=codec_type", "-of", "json", str(path)],
        PROBE_TIMEOUT,
    )
    try:
        data = json.loads(out)
        duration = float(data["format"]["duration"])
    except (ValueError, KeyError, TypeError):
        raise VideoError("Video nicht lesbar.") from None
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return duration, has_audio


def extract_audio(path: Path, fmt: str, out: Path) -> bytes:
    _run(
        ["ffmpeg", "-nostdin", "-v", "error", "-f", fmt, "-i", str(path),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)],
        AUDIO_TIMEOUT,
    )
    return out.read_bytes()


def extract_frames(path: Path, fmt: str, out_dir: Path) -> list[bytes]:
    """Frame 0 plus every scene change, thinned to 8, as WebP."""
    out_dir.mkdir()
    _run(
        ["ffmpeg", "-nostdin", "-v", "error", "-f", fmt, "-i", str(path),
         # Frame 0 always: a static recording has no scene change at all.
         "-vf", f"select='eq(n,0)+gt(scene,{SCENE_THRESHOLD})',scale='min(1200,iw)':-2",
         "-fps_mode", "vfr", "-frames:v", str(MAX_CANDIDATES), "-q:v", "3",
         str(out_dir / "f%03d.jpg")],
        FRAMES_TIMEOUT,
    )
    frames = spread(sorted(out_dir.glob("f*.jpg")), MAX_FRAMES)
    return [images.to_webp(frame.read_bytes()) for frame in frames]


def create_job(session: Session) -> ImportJob:
    """A queued job; finished jobs older than a day are dropped on the way."""
    cutoff = utcnow() - JOB_RETENTION
    for old in session.exec(select(ImportJob).where(ImportJob.status.in_([JOB_DONE, JOB_FAILED]))):
        created = old.created_at if old.created_at.tzinfo else old.created_at.replace(tzinfo=cutoff.tzinfo)
        if created < cutoff:
            session.delete(old)
    job = ImportJob(status=JOB_QUEUED, created_at=utcnow())
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def fail_unfinished_jobs(session: Session) -> None:
    """After a restart no thread runs them any more; stop the UI's polling."""
    for job in session.exec(select(ImportJob).where(ImportJob.status.in_([JOB_QUEUED, JOB_RUNNING]))):
        job.status, job.error = JOB_FAILED, "Server wurde neu gestartet, bitte erneut importieren."
        session.add(job)
    session.commit()


def _update(job_id: int, **fields: object) -> None:
    with Session(engine) as session:
        job = session.get(ImportJob, job_id)
        if job is None:
            return
        for name, value in fields.items():
            setattr(job, name, value)
        session.add(job)
        session.commit()


def run_job(
    job_id: int, workdir: Path, fmt: str, has_audio: bool, text: str, screenshots: list[bytes]
) -> None:
    """The background task (sync, so Starlette runs it in the threadpool).

    The work directory is removed afterwards, on success and on every error.
    """
    try:
        with _lock:
            _update(job_id, status=JOB_RUNNING)
            settings = keystore.load()
            if not settings.api_key or not settings.model:
                raise VideoError("KI-Import nicht eingerichtet.")
            notes, transcript = [], ""
            if has_audio:
                # TODO(ANNahme): without transcription settings the job still runs
                # on frames + text and says so in the notes, instead of a 409.
                if settings.transcribe_model and settings.transcribe_api_key:
                    wav = extract_audio(workdir / "input", fmt, workdir / "audio.wav")
                    try:
                        transcript = llm.transcribe(settings, wav)
                    except llm.LlmError as exc:
                        # Two keys: say which provider failed.
                        raise VideoError(f"Transkription: {exc.message}") from None
                else:
                    notes.append(NO_TRANSCRIPTION)
            frames = extract_frames(workdir / "input", fmt, workdir / "frames")
            draft = recipe_import.request_draft(settings, frames + screenshots, text, transcript)
            if not draft.ingredients and not draft.steps:
                raise VideoError("Kein Rezept erkannt.")
            draft.notes = notes + draft.notes
            _update(job_id, status=JOB_DONE, result_json=draft.model_dump_json())
    except (VideoError, llm.LlmError) as exc:
        _update(job_id, status=JOB_FAILED, error=exc.message)
    except images.ImagePipelineError as exc:
        _update(job_id, status=JOB_FAILED, error=str(exc))
    except Exception:
        log.exception("video import job %s failed", job_id)
        _update(job_id, status=JOB_FAILED, error="Import fehlgeschlagen.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
