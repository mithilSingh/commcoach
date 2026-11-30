"""Make the app's own log lines (logger "commcoach") visible when running under uvicorn."""

import logging


def configure_logging() -> None:
    logger = logging.getLogger("commcoach")
    if logger.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
