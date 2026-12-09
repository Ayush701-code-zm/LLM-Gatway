"""Helpers for treating env placeholders as unset secrets."""

from __future__ import annotations


def is_real_secret(value: str | None) -> bool:
    """Return True when a provider API key looks like a real credential.

    Treats empty values and common ``.env.example`` placeholders (e.g. ``sk-...``,
    ``AIza...``) as unconfigured so routing skips those providers.
    """
    if value is None:
        return False
    key = value.strip()
    if not key:
        return False
    if "..." in key:
        return False
    if key.lower().startswith(("change-me", "your-", "replace-me", "todo")):
        return False
    return True
