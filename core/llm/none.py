# none.py
from .base import LLMProvider


class NullProvider(LLMProvider):
    """Signals the planner to use rule-based decomposition only."""
    name = "none"

    async def available(self) -> bool:
        return False

    async def complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        return ""