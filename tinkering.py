#!/usr/bin/env python3
"""Show Tinkering between a gear and a tool until cleared. Does not update firmware."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_HOST = "10.0.4.20"
APP_NAME = "busybar-tinkering"
TIMEOUT_SECONDS = 8
# align=center: x and y are the anchor from the top left of the front panel.
FRONT_WIDTH = 72
FRONT_HEIGHT = 16

STEEL = "#D0D0D0FF"
TOOTH = "#F4F4F4FF"
HANDLE = "#FF8A00FF"
INK = "#FFFFFFFF"


def request(
    host: str,
    token: str | None,
    method: str,
    path: str,
    payload: dict | None = None,
    params: dict[str, str] | None = None,
) -> tuple[int, str]:
    query = urllib.parse.urlencode(params or {})
    url = f"http://{host}{path}"
    if query:
        url = f"{url}?{query}"
    headers = {"Accept": "application/json"}
    if token:
        headers["X-API-Token"] = token
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def plate(element_id: str, x: int, y: int, width: int, height: int, color: str) -> dict:
    return {
        "id": element_id,
        "type": "rectangle",
        "display": "front",
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "fill": "solid",
        "fill_colors": [color],
        "border_width": 0,
    }


def sign() -> list[dict]:
    # Gear on the left, screwdriver on the right, both inside the outer 8 pixels.
    right = FRONT_WIDTH
    return [
        plate("gear-n", 3, 2, 2, 2, TOOTH),
        plate("gear-s", 3, 12, 2, 2, TOOTH),
        plate("gear-w", 0, 7, 2, 2, TOOTH),
        plate("gear-e", 6, 7, 2, 2, TOOTH),
        plate("gear-ring-n", 2, 4, 4, 2, STEEL),
        plate("gear-ring-s", 2, 10, 4, 2, STEEL),
        plate("gear-ring-w", 2, 6, 2, 4, STEEL),
        plate("gear-ring-e", 4, 6, 2, 4, STEEL),
        plate("tool-jaw-l", right - 8, 2, 2, 3, STEEL),
        plate("tool-jaw-r", right - 4, 2, 2, 3, STEEL),
        plate("tool-neck", right - 6, 5, 2, 3, STEEL),
        plate("tool-shaft", right - 6, 8, 2, 4, STEEL),
        plate("tool-handle", right - 8, 12, 6, 3, HANDLE),
        {
            "id": "label",
            "type": "text",
            "display": "front",
            "x": FRONT_WIDTH // 2,
            "y": FRONT_HEIGHT // 2,
            "text": "Tinkering",
            "font": "condensed",
            "align": "center",
            "color": INK,
        },
    ]


def payload(elements: list[dict]) -> dict:
    return {"application_name": APP_NAME, "priority": 100, "elements": elements}


def stop_session(host: str, token: str | None) -> str | None:
    """End a focus session so its theme does not cover the sign."""
    status, body = request(host, token, "GET", "/api/busy/snapshot")
    if status >= 400:
        return None
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None
    snapshot = data.get("snapshot") if isinstance(data, dict) else None
    if not isinstance(snapshot, dict) or snapshot.get("type") in (None, "NOT_STARTED"):
        return None
    settings = snapshot.get("busy_bar_settings")
    if not isinstance(settings, dict):
        return "A focus session is running. Stop it or the theme will cover the sign."
    put, _body = request(
        host,
        token,
        "PUT",
        "/api/busy/snapshot",
        {
            "snapshot": {"type": "NOT_STARTED", "busy_bar_settings": settings},
            "snapshot_timestamp_ms": int(time.time() * 1000),
        },
    )
    if put >= 400:
        return f"Could not stop the focus session ({put}). The theme may cover the sign."
    return "Stopped the BUSY session so the sign stays visible."


def draw(host: str, token: str | None) -> None:
    status, body = request(host, token, "POST", "/api/display/draw", payload(sign()))
    if status >= 400:
        detail = body.strip()
        if status == 403 and not token:
            detail = f"{detail}\nWi-Fi needs BUSYBAR_TOKEN set to the HTTP API password."
        raise RuntimeError(f"draw failed ({status}): {detail}")


def clear_app(host: str, token: str | None, name: str) -> None:
    request(host, token, "DELETE", "/api/display/draw", params={"application_name": name})


def main() -> int:
    parser = argparse.ArgumentParser(description="Show Tinkering until you clear it.")
    parser.add_argument("action", choices=["on", "off"])
    parser.add_argument(
        "--host",
        default=os.environ.get("BUSYBAR_HOST", DEFAULT_HOST),
        help=f"Bar address. USB default is {DEFAULT_HOST}. Env: BUSYBAR_HOST.",
    )
    args = parser.parse_args()
    host = args.host.strip()
    token = os.environ.get("BUSYBAR_TOKEN") or None
    try:
        if args.action == "off":
            clear_app(host, token, APP_NAME)
            print("Tinkering cleared.")
            return 0
        note = stop_session(host, token)
        for name in ("busybar-say", "busybar-gym", "busybar-freetime", "busybar-quotes", APP_NAME):
            clear_app(host, token, name)
        draw(host, token)
        print("Tinkering is up. Gear on the left, screwdriver on the right.")
        print("It stays until: python3 tinkering.py off")
        if note:
            print(note)
        return 0
    except TimeoutError:
        print(f"BUSY Bar did not answer at http://{host} within {TIMEOUT_SECONDS}s.")
        return 1
    except urllib.error.URLError as exc:
        print(f"BUSY Bar is not reachable at http://{host}.")
        print(f"({exc.reason})")
        return 1
    except (OSError, RuntimeError) as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
