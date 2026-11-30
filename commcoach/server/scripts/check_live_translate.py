"""Find out why the Gemini Live Translate connection fails, without needing the app.

    python -m server.scripts.check_live_translate

Run it from the project root (the folder that contains `server/`), in the same environment
and on the same network as the server. It makes four small checks and prints PASS/FAIL for
each. It never prints your API key.

Reading the result:
  * Step 3 (REST model lookup) FAIL  -> the key/project cannot see the model (access problem).
  * Step 3 PASS, step 4 FAIL, step 5 PASS -> an environment variable was redirecting the SDK;
    the pinned client in transcribe.py fixes it.
  * Steps 4 and 5 both FAIL with HTTP 404 -> something between this machine and Google is
    answering (proxy, VPN, campus/corporate firewall) or the SDK is too new/old. The
    "headers:" and "installed:" details in the message say which.
"""

import asyncio
import os
import sys

from server.analysis.transcribe import (
    GEMINI_API_VERSION,
    GEMINI_BASE_URL,
    GEMINI_LIVE_TRANSLATE_MODEL,
    _library_versions,
    _live_api_error_detail,
)
from server.core.config import settings

# Variables that can silently change where the SDK connects. Only these names are inspected.
SUSPECT_ENV = (
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_GEMINI_BASE_URL",
    "GOOGLE_VERTEX_BASE_URL",
    "HTTPS_PROXY",
    "https_proxy",
    "HTTP_PROXY",
    "http_proxy",
    "ALL_PROXY",
    "all_proxy",
    "NO_PROXY",
)


def _line(ok: bool, text: str) -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {text}")


async def _connect_once(client, types) -> None:
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        output_audio_transcription=types.AudioTranscriptionConfig(),
        translation_config=types.TranslationConfig(
            target_language_code=settings.translation_target_language,
            echo_target_language=True,
        ),
    )
    async with client.aio.live.connect(model=GEMINI_LIVE_TRANSLATE_MODEL, config=config):
        pass  # reaching this line means the handshake and setup both succeeded


async def _try_connect(label: str, client, types) -> bool:
    try:
        await asyncio.wait_for(_connect_once(client, types), timeout=30)
    except Exception as exc:  # noqa: BLE001
        _line(False, f"{label}: {type(exc).__name__}: {_live_api_error_detail(exc)}")
        return False
    finally:
        await client.aio.aclose()
    _line(True, f"{label}: connected")
    return True


async def main() -> int:
    print("Step 1: environment")
    print(f"  python {sys.version.split()[0]}; {_library_versions()}")
    for name in SUSPECT_ENV:
        if name in os.environ:
            value = os.environ[name]
            # Proxy URLs can contain credentials; show only that they are set.
            shown = value if name.endswith("BASE_URL") or name.startswith("GOOGLE_GENAI") else "<set>"
            print(f"  {name} = {shown}")
    if not settings.translation_api_key:
        _line(False, "No GEMINI_API_KEY / GOOGLE_API_KEY found in .env or the environment")
        return 1
    print(f"  model = {GEMINI_LIVE_TRANSLATE_MODEL}; target language = {settings.translation_target_language}")

    try:
        from google import genai
        from google.genai import types
    except ImportError:
        _line(False, "google-genai is not installed (pip install -r server/gemini-live-requirements.txt)")
        return 1

    key = settings.translation_api_key

    print("\nStep 2: pinned client settings")
    print(f"  {GEMINI_BASE_URL} / {GEMINI_API_VERSION}")

    print("\nStep 3: can this key see the model? (plain HTTPS request, no WebSocket)")
    pinned = genai.Client(
        api_key=key,
        vertexai=False,
        http_options=types.HttpOptions(api_version=GEMINI_API_VERSION, base_url=GEMINI_BASE_URL),
    )
    try:
        info = pinned.models.get(model=GEMINI_LIVE_TRANSLATE_MODEL)
        actions = getattr(info, "supported_actions", None)
        _line(True, f"model found: {getattr(info, 'name', GEMINI_LIVE_TRANSLATE_MODEL)}; supported actions: {actions}")
    except Exception as exc:  # noqa: BLE001
        _line(False, f"models.get failed: {type(exc).__name__}: {str(exc)[:300]}")

    print("\nStep 4: WebSocket with the SDK's default settings (what the server did before)")
    default_ok = await _try_connect("default client", genai.Client(api_key=key), types)

    print("\nStep 5: WebSocket with the pinned settings (what the server does now)")
    pinned_ok = await _try_connect(
        "pinned client",
        genai.Client(
            api_key=key,
            vertexai=False,
            http_options=types.HttpOptions(api_version=GEMINI_API_VERSION, base_url=GEMINI_BASE_URL),
        ),
        types,
    )

    print()
    if pinned_ok:
        print("Live Translate works with the pinned client. Restart the server and retry.")
        if not default_ok:
            print("The default client failed, so an environment setting was redirecting the SDK.")
        return 0
    print("The pinned client also failed; see the messages above (headers / installed versions).")
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))