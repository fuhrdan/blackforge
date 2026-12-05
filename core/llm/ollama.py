# ollama.py
from __future__ import annotations
import httpx
from .base import LLMError, LLMProvider


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, url: str, model: str, timeout: int = 120) -> None:
        self.url, self.model, self.timeout = url.rstrip("/"), model, timeout

    async def available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get(f"{self.url}/api/tags")
                return r.status_code == 200
        except Exception:
            return False

    async def complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "stream": False, "options": {"temperature": 0.2},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as c:
                r = await c.post(f"{self.url}/api/chat", json=payload)
                r.raise_for_status()
                return r.json()["message"]["content"]
        except Exception as e:
            raise LLMError(f"ollama: {e}") from e