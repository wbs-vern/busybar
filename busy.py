#!/usr/bin/env python3
"""Start and stop a BUSY session from this computer. Does not update firmware."""

from __future__ import annotations

import argparse
import asyncio
import sys

from bar_config import load_bar

THEME = "busy"


def connection() -> tuple[str, str]:
    return load_bar()


async def run(action: str) -> int:
    try:
        from busylib import AsyncBusyBar
        from busylib.features import (
            TimerNotRunningError,
            UnknownThemeError,
            timer,
            timer_state,
        )
    except ImportError:
        print("Install the client first: python3 -m pip install busylib", file=sys.stderr)
        return 1

    host, token = connection()
    try:
        return await _act(host, token, action, AsyncBusyBar, timer, timer_state)
    except TimerNotRunningError as exc:
        print(exc)
        return 1
    except UnknownThemeError as exc:
        print(exc)
        return 1


async def _act(host, token, action, AsyncBusyBar, timer, timer_state) -> int:
    async with AsyncBusyBar(host, token=token) as bar:
        if action == "on":
            known = await timer.themes(bar)
            if THEME not in known:
                print(f"This bar has no {THEME!r} theme.")
                print("It has: " + ", ".join(known))
                return 1
            await timer.start(bar, "busy", theme=THEME)
            print("BUSY is on. The screen uses the busy theme for this session.")
            return 0
        if action == "off":
            await timer.stop(bar)
            print("BUSY is off.")
            return 0
        if action == "pause":
            await timer.set_paused(bar, True)
            print("Paused.")
            return 0
        if action == "resume":
            await timer.set_paused(bar, False)
            print("Resumed.")
            return 0

        snapshot = await bar.busy_snapshot()
        state = timer_state(snapshot)
        theme = snapshot.snapshot.busy_bar_settings.theme
        if state.time_left_ms is None:
            left = ""
        else:
            seconds = max(0, state.time_left_ms) // 1000
            left = f", {seconds // 60}m {seconds % 60}s left"
        phase = f", {state.phase}" if state.phase else ""
        paused = ", paused" if state.is_paused else ""
        print(f"{state.mode}{phase}{paused}, theme {theme}{left}")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Control the BUSY session from this computer. Does not touch the bar's buttons."
    )
    parser.add_argument(
        "action",
        choices=["on", "off", "pause", "resume", "status"],
        help="on starts the BUSY card with the busy theme. off ends the session.",
    )
    args = parser.parse_args()
    try:
        return asyncio.run(run(args.action))
    except Exception as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
