# base.py
from __future__ import annotations
from abc import ABC, abstractmethod


class LLMError(RuntimeError):
    pass


class LLMProvider(ABC):
    name = "base"

    @abstractmethod
    async def available(self) -> bool: ...

    @abstractmethod
    async def complete(self, system: str, user: str, *, json_mode: bool = False) -> str: ...