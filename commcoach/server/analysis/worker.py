"""Background threads that run analyses, so receiving audio never waits for them."""

import logging
import queue
import threading
from collections.abc import Callable

log = logging.getLogger("commcoach.analysis")


class AnalysisWorker:
    """A fixed number of threads taking recording ids off a queue.

    `submit` returns immediately. The threads are daemons: if the server stops, a job that
    is still running is simply cut off. Its row stays "processing" and the next start-up
    requeues it (see services/suggestion.py: recover_unfinished).
    """

    def __init__(self, process: Callable[[int], None], workers: int = 2) -> None:
        self._process = process
        self._jobs: queue.Queue[int | None] = queue.Queue()
        self._waiting: set[int] = set()
        self._lock = threading.Lock()
        self._threads = [
            threading.Thread(target=self._loop, name=f"analysis-{n}", daemon=True)
            for n in range(1, workers + 1)
        ]
        for thread in self._threads:
            thread.start()

    def submit(self, session_id: int) -> bool:
        """Queue a recording. False if it is already queued or running."""
        with self._lock:
            if session_id in self._waiting:
                return False
            self._waiting.add(session_id)
        self._jobs.put(session_id)
        return True

    def stop(self) -> None:
        """Let idle threads exit. Threads in the middle of a job are not waited for."""
        for _ in self._threads:
            self._jobs.put(None)

    def _loop(self) -> None:
        while (session_id := self._jobs.get()) is not None:
            try:
                self._process(session_id)
            except Exception:  # noqa: BLE001 - one bad job must not kill the thread
                log.exception("Unexpected error while analysing session %s", session_id)
            finally:
                with self._lock:
                    self._waiting.discard(session_id)
