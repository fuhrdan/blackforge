# openai_compat.py  (also used for llama.cpp, vLLM, LM Studio, Ollama /v1)
from __future__ import annotations
import httpx
from .base import LLMError, LLMProvider


class OpenAICompatProvider(LLMProvider):
    name = "openai"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 120) -> None:
        self.base_url, self.api_key, self.model, self.timeout = (
            base_url.rstrip("/"), api_key, model, timeout)

    async def available(self) -> bool:
        if not self.base_url:
            return False
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get(f"{self.base_url}/models",
                                headers={"Authorization": f"Bearer {self.api_key}"})
                return r.status_code < 500
        except Exception:
            return False

    async def complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        payload = {"model": self.model, "temperature": 0.2,
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": user}]}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as c:
                r = await c.post(f"{self.base_url}/chat/completions", json=payload,
                                 headers={"Authorization": f"Bearer {self.api_key}"})
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            raise LLMError(f"openai-compat: {e}") from e