#!/usr/bin/env python3
"""Show one short quote on the front panel, changing at each local hour.

The line uses the large face and sits still. A quote that is wider than the
panel steps through short pages until the hour changes.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

DEFAULT_HOST = "10.0.4.20"
APP_NAME = "busybar-quotes"
TIMEOUT_SECONDS = 8
FRONT_WIDTH = 72
FRONT_HEIGHT = 16
# Seconds a page stays up before the next fragment of the same quote.
PAGE_SECONDS = 5
INK = "#FFFFFFFF"
# Pixel advances for the large face (busy_regular_9). Unknown glyphs use 8.
ADVANCES = {
    " ": 6,
    "'": 2,
    ",": 3,
    "-": 4,
    ".": 4,
    "0": 7,
    "1": 5,
    "2": 7,
    "3": 7,
    "4": 7,
    "5": 7,
    "6": 7,
    "7": 7,
    "8": 7,
    "9": 7,
    "?": 6,
    "A": 8,
    "B": 7,
    "C": 7,
    "D": 8,
    "E": 7,
    "F": 7,
    "G": 8,
    "H": 8,
    "I": 4,
    "J": 7,
    "K": 7,
    "L": 7,
    "M": 10,
    "N": 8,
    "O": 8,
    "P": 7,
    "Q": 8,
    "R": 7,
    "S": 7,
    "T": 8,
    "U": 8,
    "V": 8,
    "W": 10,
    "X": 8,
    "Y": 8,
    "Z": 7,
    "a": 6,
    "b": 6,
    "c": 6,
    "d": 6,
    "e": 6,
    "f": 5,
    "g": 6,
    "h": 6,
    "i": 4,
    "j": 4,
    "k": 6,
    "l": 4,
    "m": 8,
    "n": 6,
    "o": 6,
    "p": 6,
    "q": 6,
    "r": 5,
    "s": 6,
    "t": 5,
    "u": 6,
    "v": 6,
    "w": 10,
    "x": 6,
    "y": 6,
    "z": 6,
}

# Original lines, short enough to scroll across a 72x16 panel.
QUOTES = (
    "Begin before you feel ready.",
    "Small work still counts.",
    "One honest hour is enough.",
    "Rest is part of the work.",
    "You can start again this minute.",
    "Finished is kinder than perfect.",
    "Stay with the next small step.",
    "Courage is quiet practice.",
    "Make room, then begin.",
    "Steady beats sudden.",
    "Leave it a little better.",
    "Attention is the real gift.",
    "Do the kind thing first.",
    "Progress can be invisible.",
    "Keep the promise you made today.",
    "A pause is not a failure.",
    "Choose the useful over the grand.",
    "Let the day be ordinary and good.",
    "Repair more than you replace.",
    "You have time for one true thing.",
    "Soft hands, firm purpose.",
    "The work loves a return.",
    "Be here for this hour.",
    "Enough is a place you can stand.",
)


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


def load_lines(path: str) -> tuple[str, ...]:
    """Read one quote per line. Blank lines and # comments are skipped."""
    lines: list[str] = []
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
    if not lines:
        raise RuntimeError(f"No quotes in {path}")
    return tuple(lines)


def quote_for(now: datetime, lines: tuple[str, ...]) -> str:
    local = now.astimezone()
    slot = local.toordinal() * 24 + local.hour
    return lines[slot % len(lines)]


def next_hour(now: datetime) -> datetime:
    local = now.astimezone().replace(minute=0, second=0, microsecond=0)
    return local + timedelta(hours=1)


def text_width(text: str) -> int:
    return sum(ADVANCES.get(char, 8) for char in text)


def pages_for(text: str) -> list[str]:
    """Break a quote into centered lines that fit the large face."""
    pages: list[str] = []
    line = ""
    for word in text.split():
        trial = word if not line else f"{line} {word}"
        if text_width(trial) <= FRONT_WIDTH:
            line = trial
            continue
        if line:
            pages.append(line)
        line = word
    if line:
        pages.append(line)
    return pages or [text]


def element(text: str) -> dict:
    # large is the biggest face whose line still fits the 16px panel.
    # No width box: align=center uses x and y as the middle of the glyphs.
    return {
        "id": "quote",
        "type": "text",
        "display": "front",
        "x": FRONT_WIDTH // 2,
        "y": FRONT_HEIGHT // 2,
        "text": text,
        "font": "large",
        "align": "center",
        "color": INK,
    }


def payload(text: str) -> dict:
    return {"application_name": APP_NAME, "priority": 100, "elements": [element(text)]}


def stop_session(host: str, token: str | None) -> str | None:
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
        return "A focus session is running. Stop it or the theme will cover the quote."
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
        return f"Could not stop the focus session ({put}). The theme may cover the quote."
    return "Stopped the BUSY session so the quote stays visible."


def draw(host: str, token: str | None, text: str) -> None:
    status, body = request(host, token, "POST", "/api/display/draw", payload(text))
    if status >= 400:
        detail = body.strip()
        if status == 403 and not token:
            detail = f"{detail}\nWi-Fi needs BUSYBAR_TOKEN set to the HTTP API password."
        raise RuntimeError(f"draw failed ({status}): {detail}")


def clear_app(host: str, token: str | None, name: str) -> None:
    request(host, token, "DELETE", "/api/display/draw", params={"application_name": name})


def show(host: str, token: str | None, text: str) -> None:
    draw(host, token, text)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Show an inspirational quote in the large font. Changes each local hour."
    )
    parser.add_argument(
        "--file",
        help="Use quotes from a text file, one line each. Stays on your machine.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Draw the first page of the current hour's quote and exit.",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("BUSYBAR_HOST", DEFAULT_HOST),
        help=f"Bar address. USB default is {DEFAULT_HOST}. Env: BUSYBAR_HOST.",
    )
    args = parser.parse_args()
    host = args.host.strip()
    token = os.environ.get("BUSYBAR_TOKEN") or None
    lines = load_lines(args.file) if args.file else QUOTES
    try:
        note = stop_session(host, token)
        for name in (
            "busybar-say",
            "busybar-gym",
            "busybar-freetime",
            "busybar-tinkering",
            APP_NAME,
        ):
            clear_app(host, token, name)
        if note:
            print(note)
        while True:
            now = datetime.now().astimezone()
            text = quote_for(now, lines)
            pages = pages_for(text)
            nxt = next_hour(now)
            print(f"{now:%H:%M}  {text}")
            print("Pages: " + " | ".join(pages))
            if args.once:
                show(host, token, pages[0])
                return 0
            print(f"Next quote at {nxt:%H:%M}. Leave this running. Ctrl-C stops it.")
            for page in pages:
                now = datetime.now().astimezone()
                if now >= nxt:
                    break
                show(host, token, page)
                remaining = (nxt - now).total_seconds()
                if len(pages) == 1:
                    time.sleep(max(1.0, remaining))
                    break
                time.sleep(max(1.0, min(PAGE_SECONDS, remaining)))
    except KeyboardInterrupt:
        print("\nStopped. The last quote stays on the screen.")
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
