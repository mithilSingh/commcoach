"""Translate recorded speech using Google's Gemini Live Translate model."""

import asyncio
import subprocess
from collections.abc import Sequence
from typing import Protocol
from pathlib import Path

from server.analysis.errors import AnalysisError

# Intentionally fixed: translation never switches to another model or provider.
GEMINI_LIVE_TRANSLATE_MODEL = "gemini-3.5-live-translate-preview"
# Live Translate is served by the public Gemini Developer API on v1beta (see Google's
# "Live translation with Gemini Live API" guide). No trailing slash on the base URL.
GEMINI_API_VERSION = "v1beta"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com"
SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2  # signed 16-bit PCM
CHUNK_MILLISECONDS = 100
CHUNK_BYTES = SAMPLE_RATE * BYTES_PER_SAMPLE * CHUNK_MILLISECONDS // 1000


class Transcriber(Protocol):
    """Audio-to-text interface used by the analysis pipeline."""

    def transcribe(self, audio_files: Sequence[Path]) -> str:
        """Return translated text for the supplied audio segments."""


class GeminiLiveTranslateTranscriber:
    """Convert recorded audio to text translated into the configured target language.

    Gemini Live Translate accepts streaming 16 kHz mono PCM audio, not MP3 files or text
    prompts. Existing MP3 segments are decoded with ffmpeg, streamed to the Live API, and
    the model's output transcription is returned. There is deliberately no OpenAI fallback.
    """

    def __init__(
        self,
        *,
        api_key: str,
        target_language: str = "en",
        ffmpeg_path: str = "ffmpeg",
    ) -> None:
        self._api_key = api_key
        self._target_language = target_language
        self._ffmpeg_path = ffmpeg_path

    def transcribe(self, audio_files: Sequence[Path]) -> str:
        translations: list[str] = []
        for path in audio_files:
            pcm_audio = self._decode_to_pcm(path)
            translated_text = asyncio.run(self._translate_pcm(pcm_audio))
            if translated_text.strip():
                translations.append(translated_text.strip())

        if not translations:
            raise AnalysisError(
                "Gemini Live Translate returned no translated text. Check the audio and target language."
            )
        return "\n".join(translations)

    def _decode_to_pcm(self, audio_path: Path) -> bytes:
        """Decode an extracted MP3 segment to raw 16 kHz, mono, signed 16-bit PCM."""
        command = [
            self._ffmpeg_path,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(audio_path),
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "pipe:1",
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                timeout=300,
                check=False,
            )
        except FileNotFoundError:
            raise AnalysisError(
                f"ffmpeg was not found ('{self._ffmpeg_path}'). Install ffmpeg or set FFMPEG_PATH."
            ) from None
        except subprocess.TimeoutExpired:
            raise AnalysisError("ffmpeg took too long to decode an audio segment") from None

        if result.returncode != 0 or not result.stdout:
            detail = result.stderr.decode("utf-8", "replace")[-300:].strip()
            raise AnalysisError(f"Could not decode audio for Gemini Live Translate: {detail}")
        return result.stdout

    async def _translate_pcm(self, pcm_audio: bytes) -> str:
        """Stream one audio segment and collect the model's translated-text transcript."""
        try:
            from google import genai
            from google.genai import types
        except ImportError:
            raise AnalysisError(
                "The Gemini SDK is not installed. Activate the project environment and run "
                "python -m pip install -r server/gemini-live-requirements.txt."
            ) from None

        # Pin the endpoint explicitly. Without this the SDK silently honours environment
        # variables such as GOOGLE_GEMINI_BASE_URL or GOOGLE_GENAI_USE_VERTEXAI, which can
        # send the WebSocket handshake to a URL that does not exist (HTTP 404).
        client = genai.Client(
            api_key=self._api_key,
            vertexai=False,
            http_options=types.HttpOptions(
                api_version=GEMINI_API_VERSION,
                base_url=GEMINI_BASE_URL,
            ),
        )
        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            # Both are enabled in Google's documented Live Translate setup. The output
            # transcript is what this application stores as translated text.
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            translation_config=types.TranslationConfig(
                target_language_code=self._target_language,
                # Preserve translated output even when the speaker already uses the target language.
                echo_target_language=True,
            ),
        )
        transcript = ""
        audio_duration_seconds = len(pcm_audio) / (SAMPLE_RATE * BYTES_PER_SAMPLE)
        # Gemini Live Translate is a continuous stream, not a turn-based agent. Some
        # successful translations never send turn_complete, so use transcript output and
        # an inactivity window after audio_stream_end instead of waiting forever for a turn.
        quiet_period_seconds = 3.0
        max_wait_after_audio_seconds = max(60.0, min(90.0, audio_duration_seconds + 60.0))

        try:
            async with client.aio.live.connect(
                model=GEMINI_LIVE_TRANSLATE_MODEL,
                config=config,
            ) as session:
                response_queue: asyncio.Queue[object] = asyncio.Queue()
                stream_ended = object()

                async def pump_responses() -> None:
                    """Continuously drain the Live API so its WebSocket stays serviced."""
                    try:
                        async for response in session.receive():
                            await response_queue.put(response)
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:  # surface transport errors to the consumer
                        await response_queue.put(exc)
                    finally:
                        await response_queue.put(stream_ended)

                receiver = asyncio.create_task(pump_responses())
                try:
                    # 100 ms chunks match Google's recommended Live API streaming size.
                    for offset in range(0, len(pcm_audio), CHUNK_BYTES):
                        chunk = pcm_audio[offset : offset + CHUNK_BYTES]
                        await session.send_realtime_input(
                            audio=types.Blob(
                                data=chunk,
                                mime_type=f"audio/pcm;rate={SAMPLE_RATE}",
                            )
                        )
                        await asyncio.sleep(CHUNK_MILLISECONDS / 1000)

                    await session.send_realtime_input(audio_stream_end=True)
                    audio_finished_at = asyncio.get_running_loop().time()
                    last_output_at = audio_finished_at
                    accumulated = ""

                    while True:
                        try:
                            # Use a queue timeout instead of cancelling session.receive().__anext__;
                            # cancelling an async iterator read can close the receiver itself.
                            response = await asyncio.wait_for(response_queue.get(), timeout=0.5)
                        except asyncio.TimeoutError:
                            now = asyncio.get_running_loop().time()
                            if (
                                accumulated.strip()
                                and now - last_output_at >= quiet_period_seconds
                            ):
                                break
                            if now - audio_finished_at >= max_wait_after_audio_seconds:
                                break
                            continue

                        if response is stream_ended:
                            break
                        if isinstance(response, Exception):
                            raise response

                        content = getattr(response, "server_content", None)
                        if content is None:
                            continue

                        relevant_activity = False
                        input_transcription = getattr(content, "input_transcription", None)
                        if input_transcription and getattr(input_transcription, "text", None):
                            relevant_activity = True

                        output_transcription = getattr(content, "output_transcription", None)
                        if output_transcription and output_transcription.text:
                            accumulated = _append_text_delta(
                                accumulated, output_transcription.text
                            )
                            relevant_activity = True

                        model_turn = getattr(content, "model_turn", None)
                        if model_turn and getattr(model_turn, "parts", None):
                            relevant_activity = True

                        if relevant_activity:
                            last_output_at = asyncio.get_running_loop().time()

                        # Honor this signal if the model sends it, but don't require it for
                        # Live Translate because the documented protocol is continuous-stream.
                        if getattr(content, "turn_complete", False) and accumulated.strip():
                            break

                    transcript = accumulated
                finally:
                    if not receiver.done():
                        receiver.cancel()
                    await asyncio.gather(receiver, return_exceptions=True)
        except asyncio.TimeoutError:
            raise AnalysisError(
                "Gemini Live Translate timed out while translating an audio segment."
            ) from None
        except AnalysisError:
            raise
        except Exception as exc:  # noqa: BLE001 - retain useful API/transport diagnostics
            # InvalidStatus is raised when the Live API rejects the WebSocket handshake.
            # Preserve the HTTP status and response body so model-access, quota, API-version,
            # and credential issues can be distinguished. Do not print request headers or keys.
            detail = _live_api_error_detail(exc)
            raise AnalysisError(
                f"Gemini Live Translate failed ({type(exc).__name__}): {detail}"
            ) from None
        finally:
            await client.aio.aclose()

        return transcript.strip()


def _library_versions() -> str:
    """Installed SDK/WebSocket versions; an unpinned SDK upgrade is a common source of drift."""
    from importlib import metadata

    found = []
    for package in ("google-genai", "websockets"):
        try:
            found.append(f"{package}=={metadata.version(package)}")
        except metadata.PackageNotFoundError:
            found.append(f"{package} not installed")
    return "installed: " + ", ".join(found)


def _live_api_error_detail(exc: Exception) -> str:
    """Return safe, actionable details from a failed Gemini Live API handshake."""
    response = getattr(exc, "response", None)
    if response is not None:
        status = getattr(response, "status_code", None)
        reason = getattr(response, "reason_phrase", None)
        body = getattr(response, "body", None)
        # websockets hands back a bytearray on some versions; it is not an instance of bytes.
        if isinstance(body, (bytes, bytearray)):
            body = bytes(body).decode("utf-8", "replace")
        elif body is not None:
            body = str(body)

        # Keep error rows readable and avoid dumping unexpectedly large server payloads.
        body = (body or "").strip().replace("\x00", "")[:1000]
        parts: list[str] = []
        if status is not None:
            parts.append(f"HTTP {status}")
        if reason:
            parts.append(str(reason))
        parts.append(body if body else "empty response body")

        # Response headers show WHO answered: Google ("Server: ESF"/"GSE") or a proxy/VPN.
        # Only response headers are read here; request headers (which carry the key) never are.
        headers = getattr(response, "headers", None)
        if headers is not None:
            seen = []
            for name in ("Server", "Via", "Content-Type", "X-Cache"):
                try:
                    value = headers.get(name)
                except Exception:  # noqa: BLE001
                    value = None
                if value:
                    seen.append(f"{name}={value}")
            if seen:
                parts.append("headers: " + ", ".join(seen))
        parts.append(_library_versions())
        return " — ".join(parts)

    status = getattr(exc, "status_code", None)
    message = str(exc).strip().replace("\x00", "")[:1000]
    if status is not None:
        return f"HTTP {status}: {message}" if message else f"HTTP {status}"
    return message or "No additional error details were provided by the SDK."


def _append_text_delta(current: str, fragment: str) -> str:
    """Append incremental transcript text while removing duplicated overlap if present."""
    fragment = fragment.strip() if not current else fragment
    if not fragment:
        return current
    if not current:
        return fragment
    if fragment.startswith(current):
        return fragment
    if current.endswith(fragment):
        return current

    max_overlap = min(len(current), len(fragment))
    for overlap in range(max_overlap, 0, -1):
        if current.endswith(fragment[:overlap]):
            return current + fragment[overlap:]
    return current + fragment