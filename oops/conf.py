"""Settings: defaults < %APPDATA%\\oops\\settings.json < OOPS_* environment variables."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

DEFAULTS: Dict[str, Any] = {
    "rules": ["ALL"],            # "ALL" = every rule enabled by default
    "exclude_rules": [],
    "priority": {},              # {"rule_name": 500} - lower runs first
    "require_confirmation": True,
    "rerun": True,               # rerun the command to capture output when needed
    "wait_command": 3,           # seconds to wait for a rerun
    "wait_slow_command": 15,
    "slow_commands": ["git", "npm", "pnpm", "yarn", "dotnet", "cargo", "mvn",
                      "gradle", "docker", "winget", "choco", "pip", "py", "python"],
    # Never rerun these: they change things even when they "fail".
    "rerun_blocklist": ["del", "erase", "rd", "rmdir", "rm", "remove-item", "ri",
                        "format", "diskpart", "shutdown", "stop-computer",
                        "restart-computer", "reg", "bcdedit", "cipher", "takeown",
                        "icacls", "set-executionpolicy", "clear-content",
                        "remove-itemproperty", "stop-process", "kill", "taskkill"],
    "num_close_matches": 3,
    "debug": False,
}

_ENV_TYPES = {
    "require_confirmation": "bool", "rerun": "bool", "debug": "bool",
    "wait_command": "int", "wait_slow_command": "int", "num_close_matches": "int",
    "rules": "list", "exclude_rules": "list",
}


def config_dir() -> Path:
    if os.environ.get("OOPS_CONFIG_DIR"):
        return Path(os.environ["OOPS_CONFIG_DIR"])
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    return Path(base) / "oops"


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".cache")
    return Path(base) / "oops"


class Settings(dict):
    def __getattr__(self, item: str) -> Any:
        try:
            return self[item]
        except KeyError as exc:
            raise AttributeError(item) from exc

    def __setattr__(self, key: str, value: Any) -> None:
        self[key] = value

    def load(self) -> "Settings":
        self.clear()
        self.update(DEFAULTS)
        path = config_dir() / "settings.json"
        if path.exists():
            try:
                self.update(json.loads(path.read_text(encoding="utf-8-sig")))
            except (OSError, ValueError) as exc:
                import sys
                print(f"oops: ignoring broken {path}: {exc}", file=sys.stderr)
        for key, kind in _ENV_TYPES.items():
            raw = os.environ.get("OOPS_" + key.upper())
            if raw is None:
                continue
            if kind == "bool":
                self[key] = raw.strip().lower() in ("1", "true", "yes", "on")
            elif kind == "int":
                try:
                    self[key] = int(raw)
                except ValueError:
                    pass
            else:
                self[key] = [r.strip() for r in raw.split(",") if r.strip()]
        return self

    def write_default(self) -> Path:
        path = config_dir() / "settings.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
        (config_dir() / "rules").mkdir(parents=True, exist_ok=True)
        return path


settings = Settings().load()
