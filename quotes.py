#!/usr/bin/env python3
"""Show one short quote on the front panel.

The line uses the large face and scrolls. It changes on a timer. The default
is every 60 minutes.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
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
# Pixels per minute. Slow enough to read the large face.
SCROLL_RATE = 240
DEFAULT_FORTUNES = (
    "platitudes",
    "education",
    "science",
    "computers",
    "humorists",
    "art",
    "sports",
    "work",
    "politics",
    "tao",
)
INK = "#FFFFFFFF"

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


def load_files(paths: list[str]) -> tuple[str, ...]:
    lines: list[str] = []
    for path in paths:
        lines.extend(load_lines(path))
    return tuple(lines)


def quote_for(now: datetime, lines: tuple[str, ...], minutes: int) -> str:
    local = now.astimezone()
    minute_of_day = local.hour * 60 + local.minute
    if minutes == 60:
        slot = local.toordinal() * 24 + local.hour
    else:
        slot = local.toordinal() * (24 * 60) + minute_of_day // minutes
    return lines[slot % len(lines)]


def pick_random(lines: tuple[str, ...], previous: str | None) -> str:
    """Choose a line, skipping the one just shown when another exists."""
    if previous is None or len(lines) == 1:
        return random.choice(lines)
    others = [line for line in lines if line != previous]
    return random.choice(others or lines)


def flatten_fortune(raw: str) -> str:
    return " ".join(raw.split())


def fortune_command(categories: list[str] | None) -> list[str]:
    chosen = tuple(categories) if categories else DEFAULT_FORTUNES
    if any(not name.strip() for name in chosen):
        raise RuntimeError("A fortune name cannot be blank.")
    return ["fortune", *chosen]


def fortune_text(categories: list[str] | None, previous: str | None = None) -> str:
    """Run fortune and return one line. Retries once if it repeats."""
    text = ""
    for _ in range(2):
        text = flatten_fortune(run_fortune(categories))
        if text and text != previous:
            return text
    if not text:
        raise RuntimeError("fortune returned nothing.")
    return text


def run_fortune(categories: list[str] | None) -> str:
    try:
        completed = subprocess.run(
            fortune_command(categories),
            check=False,
            capture_output=True,
            text=True,
            timeout=8,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "fortune is not installed. On Debian or Ubuntu: sudo apt install fortune-mod"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("fortune did not finish.") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(f"fortune failed ({completed.returncode}): {detail}")
    return completed.stdout


def next_rotation(now: datetime, minutes: int) -> datetime:
    local = now.astimezone().replace(second=0, microsecond=0)
    minute_of_day = local.hour * 60 + local.minute
    step = minutes - (minute_of_day % minutes)
    return local + timedelta(minutes=step)


def element(text: str, scroll_rate: int) -> dict:
    # large face, clipped to the panel. scroll_rate is pixels per minute.
    # align=mid_left: x and y are the left edge and the vertical middle.
    return {
        "id": "quote",
        "type": "text",
        "display": "front",
        "x": 0,
        "y": FRONT_HEIGHT // 2,
        "text": text,
        "font": "large",
        "align": "mid_left",
        "width": FRONT_WIDTH,
        "scroll_rate": scroll_rate,
        "color": INK,
    }


def payload(text: str, scroll_rate: int) -> dict:
    return {
        "application_name": APP_NAME,
        "priority": 100,
        "elements": [element(text, scroll_rate)],
    }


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


def draw(host: str, token: str | None, text: str, scroll_rate: int) -> None:
    status, body = request(
        host, token, "POST", "/api/display/draw", payload(text, scroll_rate)
    )
    if status >= 400:
        detail = body.strip()
        if status == 403 and not token:
            detail = f"{detail}\nWi-Fi needs BUSYBAR_TOKEN set to the HTTP API password."
        raise RuntimeError(f"draw failed ({status}): {detail}")


def clear_app(host: str, token: str | None, name: str) -> None:
    request(host, token, "DELETE", "/api/display/draw", params={"application_name": name})


def show(host: str, token: str | None, text: str, scroll_rate: int) -> None:
    draw(host, token, text, scroll_rate)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scroll an inspirational quote in the large font."
    )
    parser.add_argument(
        "--file",
        nargs="+",
        metavar="FILE",
        help="Quote files, one line each, pooled and chosen at random. Stay on your machine.",
    )
    parser.add_argument(
        "--fortune",
        nargs="*",
        default=None,
        metavar="NAME",
        help=(
            "Show a fortune. With no names, uses "
            + " ".join(DEFAULT_FORTUNES)
            + ". Needs fortune on this machine."
        ),
    )
    parser.add_argument(
        "--minutes",
        type=int,
        default=60,
        help="Minutes between quotes. Default is 60.",
    )
    parser.add_argument(
        "--speed",
        type=int,
        default=SCROLL_RATE,
        help=f"Scroll speed in pixels per minute. Default is {SCROLL_RATE}. Use 0 to hold still.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Draw one quote and exit.",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("BUSYBAR_HOST", DEFAULT_HOST),
        help=f"Bar address. USB default is {DEFAULT_HOST}. Env: BUSYBAR_HOST.",
    )
    args = parser.parse_args()
    host = args.host.strip()
    token = os.environ.get("BUSYBAR_TOKEN") or None
    if args.speed < 0:
        print("Speed must be 0 or more pixels per minute.")
        return 1
    if args.minutes < 1:
        print("Minutes must be 1 or more.")
        return 1
    if args.file and args.fortune is not None:
        print("Use either --file or --fortune, not both.")
        return 1
    fortunes = args.fortune if args.fortune else None
    if args.fortune is not None:
        print("Fortunes: " + " ".join(fortune_command(fortunes)[1:]))
    lines = () if args.fortune is not None else load_files(args.file) if args.file else QUOTES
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
        previous = None
        while True:
            now = datetime.now().astimezone()
            if args.fortune is not None:
                text = fortune_text(fortunes, previous)
            elif args.file:
                text = pick_random(lines, previous)
            else:
                text = quote_for(now, lines, args.minutes)
            previous = text
            nxt = next_rotation(now, args.minutes)
            show(host, token, text, args.speed)
            print(f"{now:%H:%M}  {text}  ({args.speed} px/min)")
            if args.once:
                return 0
            print(
                f"Next quote at {nxt:%H:%M}, every {args.minutes} min. "
                "Leave this running. Ctrl-C stops it."
            )
            time.sleep(max(1.0, (nxt - now).total_seconds()))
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
