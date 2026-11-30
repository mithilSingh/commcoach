"""A small JSON/multipart HTTP client on the standard library, with retries for flaky networks.

Used for the speech-to-text and LLM calls. Only transient problems are retried (timeouts,
dropped connections, 429 and 5xx); anything else, such as a bad API key, fails at once.
"""

import json
import logging
import time
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlsplit

from server.analysis.errors import AnalysisError

log = logging.getLogger("commcoach.analysis")

USER_AGENT = "CommCoach/1.0"
RETRY_STATUSES = {408, 429, 500, 502, 503, 504, 529}
ATTEMPTS = 3

_sleep = time.sleep  # replaced in tests


def post_json(url: str, *, headers: dict[str, str], payload: dict, timeout: float = 180) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    return _send(request, timeout)


def post_multipart(
    url: str,
    *,
    headers: dict[str, str],
    fields: dict[str, str],
    files: dict[str, tuple[str, bytes, str]],
    timeout: float = 300,
) -> dict:
    """`files` maps a form field to (file name, content, content type). Names must be plain ASCII."""
    boundary = uuid.uuid4().hex
    body = bytearray()
    for name, value in fields.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        body += f"{value}\r\n".encode()
    for name, (filename, content, content_type) in files.items():
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
            f'filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'
        ).encode()
        body += content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()

    request = urllib.request.Request(
        url,
        data=bytes(body),
        headers={
            **headers,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    return _send(request, timeout)


def _send(request: urllib.request.Request, timeout: float) -> dict:
    host = urlsplit(request.full_url).netloc
    for attempt in range(1, ATTEMPTS + 1):
        delay = 2.0**attempt
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:300].decode("utf-8", "replace").strip()
            if exc.code not in RETRY_STATUSES or attempt == ATTEMPTS:
                raise AnalysisError(f"{host} answered HTTP {exc.code}: {detail}") from None
            retry_after = exc.headers.get("Retry-After", "")
            if retry_after.isdigit():
                delay = min(float(retry_after), 30.0)
            problem = f"HTTP {exc.code}"
        except OSError as exc:  # timeouts, refused or dropped connections, DNS failures
            if attempt == ATTEMPTS:
                raise AnalysisError(f"Could not reach {host}: {exc}") from None
            problem = type(exc).__name__
        else:
            try:
                reply = json.loads(raw)
            except ValueError:
                raise AnalysisError(f"{host} sent a reply that is not JSON") from None
            if not isinstance(reply, dict):
                raise AnalysisError(f"{host} sent an unexpected reply")
            return reply
        log.warning("%s from %s, retrying in %.0fs (attempt %d of %d)", problem, host, delay, attempt, ATTEMPTS)
        _sleep(delay)
    raise AssertionError("unreachable")  # the loop always returns or raises
