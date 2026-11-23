"""Read the bar address and API token. Does not connect or print the token."""

from __future__ import annotations

from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "busybar" / "api"


def parse_env(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key:
            values[key] = value
    return values


def load_bar(host_override: str | None = None) -> tuple[str, str]:
    """Return the host and token, or raise before any network call."""
    path = CONFIG_PATH
    if not path.is_file():
        raise RuntimeError(
            f"Missing {path}. Put BUSYBAR_HOST= and BUSYBAR_TOKEN= in that file. Not connecting."
        )
    values = parse_env(path.read_text(encoding="utf-8"))
    host = (host_override or values.get("BUSYBAR_HOST") or "").strip()
    token = (values.get("BUSYBAR_TOKEN") or "").strip()
    missing = []
    if not host:
        missing.append("BUSYBAR_HOST")
    if not token:
        missing.append("BUSYBAR_TOKEN")
    if missing:
        names = " and ".join(missing)
        raise RuntimeError(f"Missing {names} in {path}. Not connecting.")
    return host, token
