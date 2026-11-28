"""Asks an AI model (any OpenAI-compatible API: Groq, Ollama, ...) to rewrite code."""

import os
import re

import requests


def rewrite_code(instructions, code):
    """Send code + instructions to the AI; return the AI's new version of the code."""
    url = os.environ.get("FLAGBUDDY_AI_URL", "https://api.groq.com/openai/v1").rstrip("/")
    model = os.environ.get("FLAGBUDDY_AI_MODEL", "openai/gpt-oss-120b")
    key = os.environ.get("FLAGBUDDY_AI_KEY", "")

    response = requests.post(
        f"{url}/chat/completions",
        headers={"Authorization": f"Bearer {key}"} if key else {},
        json={
            "model": model,
            "temperature": 0,                       # same input → (almost) same answer, less surprise
            "messages": [
                {"role": "system", "content":
                    "You edit Python files. Follow the instructions exactly. Change nothing else. "
                    "Reply with ONLY the complete new file inside one ```python code block."},
                {"role": "user", "content": f"Instructions:\n{instructions}\n\nCurrent file:\n```python\n{code}\n```"},
            ],
        },
        timeout=120,
    )
    if not response.ok:
        raise SystemExit(f"❌ The AI request failed ({response.status_code}): {response.text[:300]}")

    answer = response.json()["choices"][0]["message"]["content"]
    match = re.search(r"```(?:python)?\n(.*?)```", answer, re.DOTALL)   # pull the code out of the reply
    if not match:
        raise SystemExit("❌ The AI didn't return a code block. Try again.")
    return match.group(1)
