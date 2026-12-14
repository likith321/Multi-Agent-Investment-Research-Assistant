"""Multi-provider doorway to LLMs (Groq, Google Gemini, OpenAI).
Automatically detects API keys from .env and routes calls seamlessly with model fallback.
"""
import os
import time
from pathlib import Path

import requests
from dotenv import dotenv_values, load_dotenv

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(ENV_PATH)


def _get_provider_and_key():
    """Use the configured key; Groq takes priority when both keys are filled.

    Read the project's .env explicitly so clearing a key takes effect even if
    a previous Streamlit run left its old value in the process environment.
    """
    has_env_file = ENV_PATH.is_file()
    config = dotenv_values(ENV_PATH)
    load_dotenv(ENV_PATH, override=True)

    def key(name):
        value = config.get(name) if has_env_file else os.getenv(name)
        return (value or "").strip()

    groq_key = key("GROQ_API_KEY")
    gemini_key = key("GEMINI_API_KEY")
    if "GEMINI_API_KEY" not in config:
        gemini_key = gemini_key or key("GOOGLE_API_KEY")
    openai_key = key("OPENAI_API_KEY")
    if groq_key:
        return "groq", groq_key
    if gemini_key:
        return "gemini", gemini_key
    if openai_key:
        return "openai", openai_key
    raise RuntimeError("AI service is not configured. Contact the application administrator.")


def ask_gemini(prompt: str, api_key: str, temperature: float = 0.3):
    """Call Google Gemini using official SDK or REST API with model fallback."""
    last_error = None
    models = [
        os.getenv("GEMINI_MODEL", ""),
        "gemini-flash-latest",
        "gemini-3.8-flash",
        "gemma-4-26b-a4b-it",
        "gemma-4-31b-it",
        "gemini-flash-lite-latest",
        "gemini-pro-latest",
    ]
    models = [m for m in models if m]

    resource_exhausted_msg = None

    # 1. Try official google-genai SDK first
    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        for model in models:
            for attempt in range(2):
                try:
                    res = client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config={"temperature": temperature, "max_output_tokens": 4096},
                    )
                    if res and res.text:
                        return res.text
                except Exception as e:
                    err_str = str(e)
                    last_error = e
                    if "402" in err_str or "prepayment credits" in err_str:
                        resource_exhausted_msg = (
                            "Google Gemini API error (402 RESOURCE_EXHAUSTED): Prepayment credits are depleted for this API Key. "
                            "Please create a fresh free key at https://aistudio.google.com/ or add billing credits to your project."
                        )
                        break
                    elif "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
                        # Daily quota exceeded for THIS specific model -> try next model in loop!
                        break
                    elif "503" in err_str or "UNAVAILABLE" in err_str or "Overloaded" in err_str or "capacity" in err_str.lower():
                        # Server overloaded / no capacity for this model -> break attempt loop and try next model!
                        last_error = e
                        break
                    elif "404" in err_str or "NOT_FOUND" in err_str:
                        last_error = e
                        break
                    else:
                        break
            if resource_exhausted_msg:
                break
    except Exception as e:
        last_error = e

    if resource_exhausted_msg:
        raise RuntimeError(resource_exhausted_msg)

    # 2. Fallback to direct REST API call if SDK fails
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": 2500,
            },
        }
        for attempt in range(2):
            try:
                res = requests.post(url, headers={"x-goog-api-key": api_key}, json=payload, timeout=30)
                if res.status_code == 200:
                    data = res.json()
                    candidates = data.get("candidates", [])
                    if candidates and "content" in candidates[0]:
                        parts = candidates[0]["content"].get("parts", [])
                        if parts:
                            return parts[0].get("text", "")
                elif res.status_code == 402 or "prepayment credits" in res.text:
                    raise RuntimeError(
                        "Google Gemini API error (402 RESOURCE_EXHAUSTED): Prepayment credits are depleted for this API Key. "
                        "Please create a fresh free key at https://aistudio.google.com/ or add billing credits."
                    )
                elif res.status_code == 429 or "RESOURCE_EXHAUSTED" in res.text:
                    break
                elif res.status_code in (503, 500, 502, 504):
                    time.sleep(2)
                    continue
                elif res.status_code in (404, 403, 400):
                    break
                else:
                    res.raise_for_status()
            except Exception as e:
                last_error = e
                time.sleep(1)

    if resource_exhausted_msg:
        raise RuntimeError(resource_exhausted_msg)

    raise last_error or RuntimeError("Gemini API request failed across all models.")


def ask_groq(prompt: str, api_key: str, temperature: float = 0.3):
    """Call Groq with bounded SDK retries and reject incomplete responses."""
    from groq import Groq

    model_name = (os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b").strip()
    options = {}
    if model_name.startswith("openai/gpt-oss-"):
        options = {"reasoning_effort": "low", "include_reasoning": False}
    with Groq(api_key=api_key, timeout=30, max_retries=1) as client:
        response = client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            max_completion_tokens=4096,
            **options,
        )
    if not response.choices:
        raise RuntimeError("AI service returned no response. Please try again.")
    choice = response.choices[0]
    if choice.finish_reason == "length":
        raise RuntimeError("AI response exceeded the output limit. Please try again with less input.")
    text = (choice.message.content or "").strip()
    if not text:
        raise RuntimeError("AI service returned an empty response. Please try again.")
    return text


def _ask_llm(prompt: str, temperature: float = 0.3):
    """Send prompt to active provider (Gemini, Groq, or OpenAI)."""
    provider, key = _get_provider_and_key()
    if provider == "gemini":
        return ask_gemini(prompt, key, temperature)
    elif provider == "groq":
        return ask_groq(prompt, key, temperature)
    elif provider == "openai":
        import openai

        client = openai.OpenAI(api_key=key)
        res = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
        )
        return res.choices[0].message.content
    else:
        raise RuntimeError(f"Unsupported provider: {provider}")


def ask_llm(prompt: str, temperature: float = 0.3):
    """Return analysis without exposing credentials or provider details to users."""
    try:
        text = _ask_llm(prompt, temperature)
        if not text or not text.strip():
            raise RuntimeError("AI service returned an empty response. Please try again.")
        return text.strip()
    except Exception as error:
        status = getattr(error, "status_code", None)
        if status is None:
            status = getattr(getattr(error, "response", None), "status_code", None)
        message = str(error).lower()
        if status in (401, 403) or "consumer_suspended" in message:
            safe = "AI service authentication failed. Contact the application administrator."
        elif status in (402, 429) or "resource_exhausted" in message:
            safe = "AI service usage limit reached. Please try again later."
        elif status == 404:
            safe = "AI service model is unavailable. Contact the application administrator."
        elif "timeout" in message or "timed out" in message:
            safe = "AI service timed out. Please try again."
        elif isinstance(error, RuntimeError) and str(error).startswith("AI "):
            safe = str(error)
        else:
            safe = "AI service request failed. Please try again or contact the application administrator."
        raise RuntimeError(safe) from None
