"""Turns a finished recording into written feedback, in the background.

    chunks in the database
      -> one audio file                      (pipeline.py)
      -> mono 16 kHz mp3 pieces via ffmpeg   (audio.py)
      -> text                                (transcribe.py)
      -> LLM feedback against the user's goals (feedback.py)
      -> session_suggestions table           (services/suggestion.py)

worker.py runs the whole thing on its own threads, so the endpoints that receive audio
never wait for it. factory.py builds the pipeline from the environment settings.
"""
