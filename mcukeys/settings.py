"""Persisted user preferences for the desktop application.

The application intentionally keeps its configuration as a small JSON file next
to the user's roaming profile.  No third-party dependency is required and a
corrupt or missing file always falls back to the Material You defaults.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

DEFAULT_SEED = "#6750A4"
DEFAULT_MODE = "dark"
DEFAULT_CONTRAST = "standard"

MODES = ("light", "dark", "system")
CONTRASTS = ("standard", "medium", "high")

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def normalize_hex(value: str | None, fallback: str = DEFAULT_SEED) -> str:
    """Return a ``#RRGGBB`` colour or *fallback* when *value* is not valid."""
    if not isinstance(value, str):
        return fallback
    match = _HEX_RE.match(value.strip())
    if not match:
        return fallback
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)
    return "#" + digits.upper()


@dataclass(frozen=True)
class Settings:
    seed: str = DEFAULT_SEED
    mode: str = DEFAULT_MODE
    contrast: str = DEFAULT_CONTRAST

    def normalized(self) -> "Settings":
        return replace(
            self,
            seed=normalize_hex(self.seed),
            mode=self.mode if self.mode in MODES else DEFAULT_MODE,
            contrast=self.contrast if self.contrast in CONTRASTS else DEFAULT_CONTRAST,
        )


def default_path() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / "MCUKeys Desktop" / "settings.json"
    return Path.home() / ".config" / "mcukeys" / "settings.json"


def load_settings(path: Path | None = None) -> Settings:
    target = Path(path) if path is not None else default_path()
    try:
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    return Settings(
        seed=data.get("seed", DEFAULT_SEED),
        mode=data.get("mode", DEFAULT_MODE),
        contrast=data.get("contrast", DEFAULT_CONTRAST),
    ).normalized()


def save_settings(settings: Settings, path: Path | None = None) -> bool:
    target = Path(path) if path is not None else default_path()
    payload = {
        "seed": settings.seed,
        "mode": settings.mode,
        "contrast": settings.contrast,
    }
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.write("\n")
        os.replace(temporary, target)
        return True
    except OSError:
        return False
