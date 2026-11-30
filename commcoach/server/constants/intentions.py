"""Default communication goals presented by CommCoach.

The keys are stored on user profiles; keep them stable once sessions have been saved.
"""

INTENTIONS: list[dict[str, str]] = [
    {
        "key": "clarity",
        "title": "Communicate clearly",
        "tip": "Use concrete wording and explain your main point before adding detail.",
    },
    {
        "key": "confidence",
        "title": "Sound confident",
        "tip": "State your view directly and support it with a reason or example.",
    },
    {
        "key": "active_listening",
        "title": "Listen actively",
        "tip": "Acknowledge what the other person said and ask relevant follow-up questions.",
    },
    {
        "key": "empathy",
        "title": "Show empathy",
        "tip": "Recognize the other person's perspective before disagreeing or advising.",
    },
    {
        "key": "assertiveness",
        "title": "Be assertive",
        "tip": "Express needs and boundaries respectfully without being aggressive or overly apologetic.",
    },
    {
        "key": "conciseness",
        "title": "Be concise",
        "tip": "Lead with the important point and avoid repeating the same idea.",
    },
    {
        "key": "professionalism",
        "title": "Sound professional",
        "tip": "Use respectful, specific language appropriate to the situation.",
    },
    {
        "key": "small_talk",
        "title": "Make conversation naturally",
        "tip": "Show curiosity, build on what the other person says, and share a little about yourself.",
    },
]
