from ...config import Settings
from .base import LLMError, LLMProvider
from .none import NullProvider
from .ollama import OllamaProvider
from .openai_compat import OpenAICompatProvider


async def resolve(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "none":
        return NullProvider()
    candidates: list[LLMProvider] = []
    if settings.llm_provider in ("auto", "ollama"):
        candidates.append(OllamaProvider(settings.ollama_url, settings.llm_model, settings.llm_timeout))
    if settings.llm_provider in ("auto", "openai"):
        candidates.append(OpenAICompatProvider(settings.openai_base_url, settings.openai_api_key,
                                               settings.llm_model, settings.llm_timeout))
    for c in candidates:
        if await c.available():
            return c
    return NullProvider()