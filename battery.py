#!/usr/bin/env python3
"""Show the BUSY Bar battery percent on the front screen. Does not update firmware."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_HOST = "10.0.4.20"
APP_NAME = "busybar-say"
MIN_CHARGE_PERCENT = 40
TIMEOUT_SECONDS = 8


def request(
    host: str,
    token: str | None,
    method: str,
    path: str,
    payload: dict | None = None,
) -> tuple[int, str]:
    url = f"http://{host}{path}"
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
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body


def read_power(host: str, token: str | None) -> tuple[int, str]:
    status, body = request(host, token, "GET", "/api/status/power")
    if status >= 400:
        raise RuntimeError(f"power status failed ({status}): {body.strip()}")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise RuntimeError("power status was not a JSON object")
    charge = data.get("battery_charge")
    state = data.get("state") or "unknown"
    if not isinstance(charge, int):
        raise RuntimeError(f"battery percent missing: {body.strip()}")
    return charge, str(state)


def draw(host: str, token: str | None, text: str) -> None:
    full = {
        "application_name": APP_NAME,
        "elements": [
            {
                "id": "message",
                "type": "text",
                "display": "front",
                "x": 0,
                "y": 8,
                "text": text,
                "font": "extra_large",
                "align": "mid_left",
                "width": 72,
            }
        ],
    }
    status, body = request(host, token, "POST", "/api/display/draw", full)
    if status == 400:
        minimal = {
            "application_name": APP_NAME,
            "elements": [
                {
                    "id": "message",
                    "type": "text",
                    "display": "front",
                    "x": 0,
                    "y": 8,
                    "text": text,
                    "font": "extra_large",
                }
            ],
        }
        status, body = request(host, token, "POST", "/api/display/draw", minimal)
    if status >= 400:
        detail = body.strip()
        if status == 403 and not token:
            detail = f"{detail}\nWi-Fi needs BUSYBAR_TOKEN set to the HTTP API password."
        raise RuntimeError(f"draw failed ({status}): {detail}")


def show_once(host: str, token: str | None) -> str:
    charge, state = read_power(host, token)
    label = f"{charge}%"
    draw(host, token, label)
    if charge < MIN_CHARGE_PERCENT:
        gate = f"blocked until {MIN_CHARGE_PERCENT}%"
    else:
        gate = f"allowed at {charge}%"
    return f"{label} ({state}). Firmware update {gate}. Not started."


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Show the battery percent on the BUSY Bar front screen."
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("BUSYBAR_HOST", DEFAULT_HOST),
        help=f"Bar address. USB default is {DEFAULT_HOST}. Env: BUSYBAR_HOST.",
    )
    parser.add_argument(
        "--watch",
        type=int,
        metavar="SECONDS",
        help="Redraw on this interval until Ctrl-C. Example: --watch 30",
    )
    args = parser.parse_args()
    host = args.host.strip()
    token = os.environ.get("BUSYBAR_TOKEN") or None
    interval = args.watch
    if interval is not None and interval < 5:
        print("--watch must be at least 5 seconds.", file=sys.stderr)
        return 2

    try:
        while True:
            print(show_once(host, token))
            if not interval:
                return 0
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nStopped. The last percent stays on the screen.")
        return 0
    except TimeoutError:
        print(f"BUSY Bar did not answer at http://{host} within {TIMEOUT_SECONDS}s.")
        return 1
    except urllib.error.URLError as exc:
        print(f"BUSY Bar is not reachable at http://{host}.")
        print(f"({exc.reason})")
        return 1
    except (OSError, json.JSONDecodeError, RuntimeError) as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
