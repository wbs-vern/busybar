#!/usr/bin/env python3
"""Read a BUSY Bar plugged into this computer. Does not update firmware."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

from bar_config import load_bar

MIN_CHARGE_PERCENT = 40
TIMEOUT_SECONDS = 4


def get_json(host: str, token: str, path: str) -> dict:
    url = f"http://{host}{path}"
    headers = {"Accept": "application/json", "X-API-Token": token}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"{url} did not return a JSON object")
    return payload


def read_status(host: str, token: str) -> dict:
    try:
        return get_json(host, token, "/api/status")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
    firmware = get_json(host, token, "/api/status/firmware")
    power = get_json(host, token, "/api/status/power")
    system: dict = {}
    try:
        system = get_json(host, token, "/api/status/system")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
    return {"firmware": firmware, "power": power, "system": system}


def firmware_line(status: dict) -> str:
    firmware = status.get("firmware") or {}
    system = status.get("system") or {}
    version = firmware.get("version") or system.get("version") or "unknown"
    api = system.get("api_semver") or "unknown"
    return f"Firmware: {version} (API {api})"


def battery_lines(status: dict) -> list[str]:
    power = status.get("power") or {}
    charge = power.get("battery_charge")
    state = power.get("state") or "state unknown"
    if not isinstance(charge, int):
        return [
            "Battery: unknown",
            "Firmware update: not started. Charge was not reported.",
        ]
    lines = [f"Battery: {charge}% ({state})"]
    if charge >= MIN_CHARGE_PERCENT:
        lines.append(
            f"Firmware update: allowed at {charge}% "
            f"(minimum is {MIN_CHARGE_PERCENT}%). Not started."
        )
    else:
        lines.append(
            f"Firmware update: blocked until the battery reaches "
            f"{MIN_CHARGE_PERCENT}%. Not started."
        )
    return lines


def main() -> int:
    try:
        host, token = load_bar()
    except RuntimeError as exc:
        print(exc)
        return 1
    try:
        status = read_status(host, token)
    except TimeoutError:
        print(f"BUSY Bar did not answer at http://{host} within {TIMEOUT_SECONDS}s.")
        return 1
    except urllib.error.URLError as exc:
        print(f"BUSY Bar is not reachable at http://{host}.")
        print(f"({exc.reason})")
        return 1
    except (OSError, json.JSONDecodeError, RuntimeError, urllib.error.HTTPError) as exc:
        print(f"BUSY Bar answered, but the status read failed: {exc}")
        return 1

    print(f"Connected: http://{host}")
    print(firmware_line(status))
    for line in battery_lines(status):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
