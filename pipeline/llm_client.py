import os
import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def generate_text(prompt: str) -> str:
    """Wrapper that calls the hosted LLM API using LLM_API_KEY and LLM_MODEL from env.

    Uses temperature 0. Returns response text.
    Raises ValueError if LLM_API_KEY or LLM_MODEL is missing.
    Raises RuntimeError if the API call fails.
    """
    api_key = os.environ.get("LLM_API_KEY")
    model = os.environ.get("LLM_MODEL")

    if not api_key:
        raise ValueError("LLM_API_KEY environment variable is not set")
    if not model:
        raise ValueError("LLM_MODEL environment variable is not set")

    base_url = os.environ.get("LLM_BASE_URL", "")
    model_lower = model.lower()

    # 1. Google Gemini API
    if "gemini" in model_lower and not base_url:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.0},
        }
        resp = requests.post(endpoint, json=payload, timeout=60)
        if not resp.ok:
            raise RuntimeError(f"Gemini API request failed ({resp.status_code}): {resp.text}")
        data = resp.json()
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise RuntimeError(f"Unexpected Gemini API response structure: {data}") from exc

    # 2. OpenAI or custom OpenAI-compatible endpoint
    endpoint = base_url if base_url else "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
    }

    resp = requests.post(endpoint, headers=headers, json=payload, timeout=60)
    if not resp.ok:
        raise RuntimeError(f"LLM API request failed ({resp.status_code}): {resp.text}")

    data = resp.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise RuntimeError(f"Unexpected LLM API response structure: {data}") from exc
