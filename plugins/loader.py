from __future__ import annotations

import importlib.util
import json
import logging
import sys
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool, ToolRegistry
from ..db.store import Store, now

log = logging.getLogger(__name__)
MANIFEST = "plugin.json"


class PluginError(RuntimeError):
    pass


def load_all(store: Store, registry: ToolRegistry, plugin_dir: Path) -> list[str]:
    loaded = []
    for d in sorted(plugin_dir.iterdir()) if plugin_dir.is_dir() else []:
        mf = d / MANIFEST
        if not mf.is_file():
            continue
        try:
            meta = json.loads(mf.read_text())
            name, version = meta["name"], meta["version"]
            caps = meta.get("capabilities", [])
            spec = importlib.util.spec_from_file_location(f"bfplug_{name}", d / meta["entry"])
            if spec is None or spec.loader is None:
                raise PluginError("bad entry")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
            for t in meta.get("tools", []):
                registry.register(Tool(
                    t["name"], Capability(t["capability"]),
                    t.get("binary"), getattr(mod, t["handler"]),
                    t.get("description", ""), t.get("network", False), t.get("timeout", 300)))
            with store.tx() as c:
                c.execute("""INSERT OR REPLACE INTO plugins(name,version,path,enabled,capabilities,loaded_at)
                             VALUES(?,?,?,?,?,?)""", (name, version, str(d), 1, json.dumps(caps), now()))
            loaded.append(f"{name}@{version}")
        except Exception as e:  # noqa: BLE001 — one bad plugin must not block startup
            log.warning("plugin failed: %s: %s", d.name, e)
    return loaded