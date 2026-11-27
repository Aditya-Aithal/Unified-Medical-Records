import requests

from backend.config import settings


def generate_json(prompt: str, temperature: float = 0.1) -> str:
    """Call the configured hosted LLM API and return raw JSON text."""
    if not settings.LLM_API_KEY:
        raise RuntimeError("LLM_API_KEY is not configured")
    if not settings.LLM_MODEL:
        raise RuntimeError("LLM_MODEL is not configured")

    clamped_temp = max(0.0, min(0.2, temperature))
    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": settings.LLM_MODEL,
            "temperature": clamped_temp,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]
