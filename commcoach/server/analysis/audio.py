"""Extract the speech from a recording and shrink it for speech-to-text."""

import subprocess
from pathlib import Path

from server.analysis.errors import AnalysisError

FFMPEG_TIMEOUT_SECONDS = 900


def extract_speech_audio(
    source: Path, out_dir: Path, *, ffmpeg_path: str = "ffmpeg", segment_seconds: int = 600
) -> list[Path]:
    """Decode `source` (audio, or a video with an audio track) into mono 16 kHz mp3 pieces.

    Speech-to-text services accept files up to about 25 MB and slow requests time out, so a
    long recording is cut into pieces of `segment_seconds`. At 32 kbit/s a five-minute piece
    is about 1.2 MB. Returns the pieces in order.
    """
    command = [
        ffmpeg_path, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source),
        "-vn",  # drop any video stream, keep only the audio
        "-ac", "1", "-ar", "16000",
        "-c:a", "libmp3lame", "-b:a", "32k",
        "-f", "segment", "-segment_time", str(segment_seconds), "-reset_timestamps", "1",
        str(out_dir / "part_%03d.mp3"),
    ]  # fmt: skip
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_SECONDS, check=False
        )
    except FileNotFoundError:
        raise AnalysisError(
            f"ffmpeg was not found ('{ffmpeg_path}'). Install it (macOS: brew install ffmpeg) "
            "or set FFMPEG_PATH."
        ) from None
    except subprocess.TimeoutExpired:
        raise AnalysisError("ffmpeg took too long to convert the recording") from None

    if result.returncode != 0:
        tail = result.stderr.strip()[-300:]
        raise AnalysisError(f"ffmpeg could not read the recording: {tail}")
    parts = sorted(p for p in out_dir.glob("part_*.mp3") if p.stat().st_size > 0)
    if not parts:
        raise AnalysisError("The recording contains no audio")
    return parts
