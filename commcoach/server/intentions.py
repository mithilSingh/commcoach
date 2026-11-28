GENERAL_ADVICE: list[str] = [
    "Pick one to three goals. Focused goals make later feedback clearer.",
    "Keep your device close and the room reasonably quiet for the best audio.",
    "Tell people you are recording, and only record where that is allowed.",
]

INTENTIONS: list[dict[str, str]] = [
    {
        "key": "clarity",
        "title": "Speak more clearly",
        "tip": "Use short sentences and pause instead of filling silence.",
    },
    {
        "key": "listening",
        "title": "Listen better",
        "tip": "Let the other person finish, then take a breath before you answer.",
    },
    {
        "key": "confidence",
        "title": "Sound more confident",
        "tip": "Trim hedges like \"I guess\" or \"sort of\" and state your point first.",
    },
    {
        "key": "calm",
        "title": "Stay calm in hard conversations",
        "tip": "Slow down, lower your voice and name the issue before reacting.",
    },
    {
        "key": "language",
        "title": "Improve grammar and vocabulary",
        "tip": "Work on one repeated mistake at a time; it sticks better.",
    },
    {
        "key": "professional",
        "title": "Prepare for interviews and meetings",
        "tip": "Lead with the answer, add one example, then stop.",
    },
]

INTENTION_KEYS: set[str] = {item["key"] for item in INTENTIONS}
