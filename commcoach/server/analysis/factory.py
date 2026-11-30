"""Builds the analysis pipeline from the environment settings."""

import logging

from server.analysis.feedback import (
    AnthropicFeedback,
    FeedbackProvider,
    GeminiFeedback,
    OpenAIChatFeedback,
)
from server.analysis.pipeline import AnalysisPipeline
from server.analysis.transcribe import GeminiLiveTranslateTranscriber
from server.core.config import LLM_KEY_ENVS, Settings, settings

log = logging.getLogger("commcoach.analysis")


def build_pipeline(cfg: Settings = settings) -> AnalysisPipeline | None:
    """The pipeline, or None when API keys are missing.

    Without keys the server still receives and stores recordings. They wait with status
    "pending" and are analysed the next time the server starts with keys set.
    """
    if cfg.llm_provider not in LLM_KEY_ENVS:
        raise ValueError(
            f"LLM_PROVIDER must be 'gemini', 'anthropic' or 'openai', not '{cfg.llm_provider}'"
        )

    missing = []
    if not cfg.translation_api_key:
        missing.append("GEMINI_API_KEY or GOOGLE_API_KEY (Gemini Live Translate)")
    if not cfg.llm_api_key:
        key = LLM_KEY_ENVS[cfg.llm_provider][0]
        missing.append(f"LLM_API_KEY or {key} (feedback)")
    if missing:
        log.warning(
            "Recording analysis is switched off. Set %s. Recordings are still saved and will be "
            "analysed once the keys are set and the server is restarted.",
            "; ".join(missing),
        )
        return None

    feedback: FeedbackProvider
    if cfg.llm_provider == "gemini":
        feedback = GeminiFeedback(
            base_url=cfg.llm_base_url, api_key=cfg.llm_api_key, model=cfg.llm_model
        )
    elif cfg.llm_provider == "anthropic":
        feedback = AnthropicFeedback(
            base_url=cfg.llm_base_url, api_key=cfg.llm_api_key, model=cfg.llm_model
        )
    else:
        feedback = OpenAIChatFeedback(
            base_url=cfg.llm_base_url, api_key=cfg.llm_api_key, model=cfg.llm_model
        )
    transcriber = GeminiLiveTranslateTranscriber(
        api_key=cfg.translation_api_key,
        target_language=cfg.translation_target_language,
        ffmpeg_path=cfg.ffmpeg_path,
    )
    return AnalysisPipeline(
        transcriber,
        feedback,
        ffmpeg_path=cfg.ffmpeg_path,
        segment_seconds=cfg.segment_seconds,
    )