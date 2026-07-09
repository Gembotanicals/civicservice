"""Transcribe meeting audio/video to text with Whisper (OPTIONAL, heavy).

Reads data/meetings.json and, for each meeting that has a video_url (or an
audio_url) and no transcript yet, extracts the audio and runs speech-to-text.
Transcripts are written to data/transcripts/<slug>.txt and the meeting record
is updated with "transcript_file": "transcripts/<slug>.txt".

This is the one heavy pipeline. It is entirely optional and degrades cleanly:
  - Speech-to-text: faster-whisper if installed, else openai-whisper.
    If neither is present it prints a pip hint and exits without error.
  - Audio extraction: yt-dlp (for video URLs) + ffmpeg. Checked via
    shutil.which; a clear message is printed if missing.

Every meeting is wrapped in try/except so one bad URL never stops the run.

Run:
    python pipelines/transcribe_meetings.py examples/miami-ok/city.config.json
    python pipelines/transcribe_meetings.py <config> --limit 1 --model tiny

Needs (optional):  pip install faster-whisper   (or: pip install openai-whisper)
                   plus system ffmpeg and:  pip install yt-dlp
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path

from common import data_dir_for, load_config


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:80]


def load_meetings(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  could not read meetings.json: {exc}")
        return []
    return data if isinstance(data, list) else []


def get_transcriber(model_name: str):
    """Return a callable(audio_path) -> text, or None with a printed hint."""
    try:
        from faster_whisper import WhisperModel
        print(f"  using faster-whisper (model={model_name})")
        model = WhisperModel(model_name, device="cpu", compute_type="int8")

        def _transcribe(audio_path: str) -> str:
            segments, _info = model.transcribe(audio_path)
            return " ".join(seg.text.strip() for seg in segments).strip()

        return _transcribe
    except ImportError:
        pass

    try:
        import whisper  # openai-whisper
        print(f"  using openai-whisper (model={model_name})")
        model = whisper.load_model(model_name)

        def _transcribe(audio_path: str) -> str:
            result = model.transcribe(audio_path)
            return (result.get("text") or "").strip()

        return _transcribe
    except ImportError:
        pass

    print("Speech-to-text engine not installed.")
    print("  Install one of:  pip install faster-whisper")
    print("               or:  pip install openai-whisper")
    return None


def extract_audio(url: str, out_dir: Path, slug: str) -> str | None:
    """Download/extract audio to a wav/m4a file. Returns path or None."""
    if not shutil.which("yt-dlp"):
        print("  yt-dlp not found — install it to extract audio:  pip install yt-dlp")
        return None
    if not shutil.which("ffmpeg"):
        print("  ffmpeg not found on PATH — required for audio extraction.")
        return None

    import subprocess

    target = out_dir / f"{slug}.m4a"
    cmd = [
        "yt-dlp", "-x", "--audio-format", "m4a",
        "-o", str(out_dir / f"{slug}.%(ext)s"),
        url,
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=1800)
    except Exception as exc:  # noqa: BLE001
        print(f"  audio extraction failed: {exc}")
        return None
    if target.exists():
        return str(target)
    # yt-dlp may pick a different extension; grab whatever it made.
    for cand in out_dir.glob(f"{slug}.*"):
        if cand.suffix.lower() in {".m4a", ".mp3", ".wav", ".opus", ".webm"}:
            return str(cand)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--limit", type=int, default=3, help="Max meetings to process this run")
    ap.add_argument("--model", default="base", help="Whisper model size (tiny/base/small/...)")
    args = ap.parse_args()

    load_config(args.config)  # validate it parses
    ddir = data_dir_for(args.config)
    meetings_path = ddir / "meetings.json"
    meetings = load_meetings(meetings_path)
    if not meetings:
        print("No meetings.json (or it is empty). Run collect_meetings.py first.")
        return

    todo = [m for m in meetings if (m.get("video_url") or m.get("audio_url"))
            and not m.get("transcript_file")]
    if not todo:
        print("  nothing to transcribe (all meetings already have transcripts).")
        return

    transcribe = get_transcriber(args.model)
    if transcribe is None:
        return  # helpful message already printed; graceful exit

    tr_dir = ddir / "transcripts"
    tr_dir.mkdir(exist_ok=True)

    processed = 0
    for mt in todo:
        if processed >= args.limit:
            print(f"  reached --limit {args.limit}; stopping.")
            break
        title = mt.get("title") or "meeting"
        date = mt.get("date") or ""
        slug = slugify(f"{date}-{title}") or slugify(title) or "meeting"
        url = mt.get("audio_url") or mt.get("video_url")
        try:
            print(f"  transcribing: {title} ({date or 'no date'})")
            with tempfile.TemporaryDirectory() as tmp:
                audio = extract_audio(url, Path(tmp), slug)
                if not audio:
                    print("    skipped (no audio extracted).")
                    continue
                text = transcribe(audio)
            if not text:
                print("    skipped (empty transcript).")
                continue
            (tr_dir / f"{slug}.txt").write_text(text, encoding="utf-8")
            mt["transcript_file"] = f"transcripts/{slug}.txt"
            processed += 1
            print(f"    wrote transcripts/{slug}.txt ({len(text)} chars)")
        except Exception as exc:  # noqa: BLE001
            print(f"    failed on {title}: {exc}")
            continue

    # Re-save meetings.json with any new transcript_file fields.
    meetings_path.write_text(
        json.dumps(meetings, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  transcribed {processed} meeting(s); updated meetings.json")


if __name__ == "__main__":
    main()
