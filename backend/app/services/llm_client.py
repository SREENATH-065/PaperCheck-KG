"""Groq LLM client helper (OpenAI-compatible chat completions)."""

from __future__ import annotations

import logging
from typing import Any

import requests

from app.config import current_settings

logger = logging.getLogger(__name__)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


def groq_chat(
    prompt: str,
    system_instruction: str = "",
    json_mode: bool = False,
    temperature: float = 0.1,
    timeout: float = 45.0,
) -> str:
    """Call Groq OpenAI-compatible chat completions endpoint."""
    if not current_settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    messages: list[dict[str, str]] = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": prompt})

    payload: dict[str, Any] = {
        "model": current_settings.groq_model,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {current_settings.groq_api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(GROQ_CHAT_URL, json=payload, headers=headers, timeout=timeout)
    if resp.status_code != 200:
        raise RuntimeError(f"Groq API error {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    return str(data["choices"][0]["message"]["content"]).strip()
