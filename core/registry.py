from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

from ..config import Settings
from .permissions import Capability
from .sandbox import ExecResult, SandboxError, build_sandbox


@dataclass
class Tool:
    name: str
    capability: Capability
    binary: str | None
    handler: Callable
    description: str = ""
    network: bool = False
    timeout: int = 300
    argv_builder: Callable | None = None


class ToolRegistry:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.sandbox = build_sandbox(settings)
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def catalog(self) -> list[dict]:
        import shutil
        return [{"name": t.name, "capability": t.capability.value,
                 "binary": t.binary, "available": bool(t.binary and shutil.which(t.binary)),
                 "description": t.description}
                for t in sorted(self._tools.values(), key=lambda t: t.name)]

    def invoke(self, tool: Tool, argv: list[str], workdir, *,
               net: bool = False, timeout: int | None = None) -> ExecResult:
        if tool.binary and not __import__("shutil").which(tool.binary):
            raise SandboxError(f"tool {tool.name} needs '{tool.binary}' on PATH")
        return self.sandbox.run(argv, workdir, net=net or tool.network,
                                timeout=timeout or tool.timeout)


def dump_catalog(reg: ToolRegistry) -> str:
    return json.dumps(reg.catalog(), indent=2)