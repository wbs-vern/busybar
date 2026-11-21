#!/usr/bin/env python3
"""Draw custom text on the BUSY Bar front screen. Does not update firmware."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_HOST = "10.0.4.20"
APP_NAME = "busybar-say"
FRONT_WIDTH = 72
TIMEOUT_SECONDS = 8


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
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body


def element(text: str, *, scrolling: bool, minimal: bool) -> dict:
    item = {
        "id": "message",
        "type": "text",
        "display": "front",
        "x": 0,
        "y": 8,
        "text": text,
        "font": "extra_large",
    }
    if not minimal:
        item["align"] = "mid_left"
        item["width"] = FRONT_WIDTH
        if scrolling:
            item["scroll_rate"] = 1000
    return item


def payload(text: str, *, scrolling: bool, minimal: bool) -> dict:
    return {
        "application_name": APP_NAME,
        "elements": [element(text, scrolling=scrolling, minimal=minimal)],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Show custom text on the BUSY Bar front screen."
    )
    parser.add_argument("text", nargs="+", help="Text to show")
    parser.add_argument(
        "--host",
        default=os.environ.get("BUSYBAR_HOST", DEFAULT_HOST),
        help=f"Bar address. USB default is {DEFAULT_HOST}. Env: BUSYBAR_HOST.",
    )
    args = parser.parse_args()
    text = " ".join(args.text).strip()
    if not text:
        print("Give some text to show.", file=sys.stderr)
        return 2

    token = os.environ.get("BUSYBAR_TOKEN") or None
    host = args.host.strip()
    scrolling = len(text) > 8

    try:
        request(
            host,
            token,
            "DELETE",
            "/api/display/draw",
            params={"application_name": APP_NAME},
        )
        status, body = request(
            host,
            token,
            "POST",
            "/api/display/draw",
            payload(text, scrolling=scrolling, minimal=False),
        )
        if status == 400:
            status, body = request(
                host,
                token,
                "POST",
                "/api/display/draw",
                payload(text, scrolling=False, minimal=True),
            )
    except TimeoutError:
        print(f"BUSY Bar did not answer at http://{host} within {TIMEOUT_SECONDS}s.")
        return 1
    except urllib.error.URLError as exc:
        print(f"BUSY Bar is not reachable at http://{host}.")
        print(f"({exc.reason})")
        return 1

    if status >= 400:
        print(f"BUSY Bar refused the draw ({status}).")
        if body.strip():
            print(body.strip())
        if status == 403 and not token:
            print("Wi-Fi needs BUSYBAR_TOKEN set to the HTTP API password.")
        return 1

    where = "scrolling" if scrolling else "static"
    print(f"Showing on http://{host}: {text} ({where})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
