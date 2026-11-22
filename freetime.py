#!/usr/bin/env python3
"""Show Free Time between a sun and a star until cleared. Does not update firmware."""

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
APP_NAME = "busybar-freetime"
TIMEOUT_SECONDS = 8
# align=center: x and y are the anchor from the top left of the front panel.
FRONT_WIDTH = 72
FRONT_HEIGHT = 16

SUN = "#FFCC00FF"
SUN_CORE = "#FF6A00FF"
STAR = "#66F0FFFF"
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
    # Graphics stay in the outer 8 pixels. The words are centered on the panel.
    right = FRONT_WIDTH
    return [
        plate("sun-body", 2, 5, 4, 6, SUN),
        plate("sun-core", 3, 7, 2, 2, SUN_CORE),
        plate("sun-n", 3, 2, 2, 2, SUN),
        plate("sun-s", 3, 12, 2, 2, SUN),
        plate("sun-w", 0, 7, 2, 2, SUN),
        plate("sun-e", 6, 7, 2, 2, SUN),
        plate("star-h", right - 8, 7, 7, 2, STAR),
        plate("star-v", right - 5, 3, 2, 10, STAR),
        plate("star-nw", right - 7, 5, 1, 1, STAR),
        plate("star-ne", right - 2, 5, 1, 1, STAR),
        plate("star-sw", right - 7, 10, 1, 1, STAR),
        plate("star-se", right - 2, 10, 1, 1, STAR),
        {
            "id": "label",
            "type": "text",
            "display": "front",
            "x": FRONT_WIDTH // 2,
            "y": FRONT_HEIGHT // 2,
            "text": "Free Time",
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
    parser = argparse.ArgumentParser(description="Show Free Time until you clear it.")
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
            print("Free Time cleared.")
            return 0
        note = stop_session(host, token)
        for name in ("busybar-say", "busybar-gym", "busybar-tinkering", "busybar-quotes", APP_NAME):
            clear_app(host, token, name)
        draw(host, token)
        print("Free Time is up. Sun on the left, star on the right.")
        print("It stays until: python3 freetime.py off")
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
