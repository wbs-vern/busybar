#!/usr/bin/env python3
"""Email when the BUSY Bar battery is at 10% or below. Does not update firmware.

SMTP2GO login is read at runtime from ~/.config/smt2go. The password is not
stored here and is not printed.
"""

from __future__ import annotations

import argparse
import json
import os
import smtplib
import ssl
import sys
import time
import urllib.error
import urllib.request
from email.message import EmailMessage
from pathlib import Path

DEFAULT_HOST = "10.0.4.20"
DEFAULT_CONFIG = Path.home() / ".config" / "smt2go"
SMTP_HOST = "mail.smtp2go.com"
SMTP_PORT = 2525
TIMEOUT_SECONDS = 8
LOW_PERCENT = 10
# Stay quiet after an alert until the battery climbs past this.
REARM_PERCENT = 15
DEFAULT_MINUTES = 15
SSL_PORTS = {443, 465, 8465}


def request(host: str, token: str | None, path: str) -> tuple[int, str]:
    url = f"http://{host}{path}"
    headers = {"Accept": "application/json"}
    if token:
        headers["X-API-Token"] = token
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def read_power(host: str, token: str | None) -> tuple[int, str]:
    status, body = request(host, token, "/api/status/power")
    if status >= 400:
        detail = body.strip()
        if status == 403 and not token:
            detail = f"{detail}\nWi-Fi needs BUSYBAR_TOKEN set to the HTTP API password."
        raise RuntimeError(f"power status failed ({status}): {detail}")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise RuntimeError("power status was not a JSON object")
    charge = data.get("battery_charge")
    state = data.get("state") or "unknown"
    if not isinstance(charge, int):
        raise RuntimeError(f"battery percent missing: {body.strip()}")
    return charge, str(state)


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


def config_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise RuntimeError(
            f"SMTP config not found at {path}. "
            "Put SMTP_USERNAME= and SMTP_PASSWORD= in that file, or in a file inside that directory."
        )
    files = [
        child
        for child in sorted(path.iterdir())
        if child.is_file() and not child.name.startswith(".")
    ]
    if not files:
        raise RuntimeError(f"No SMTP config file inside {path}.")
    return files


def load_smtp(path: Path) -> dict[str, str]:
    merged: dict[str, str] = {}
    for file_path in config_files(path):
        merged.update(parse_env(file_path.read_text(encoding="utf-8")))
    username = merged.get("SMTP_USERNAME", "")
    password = merged.get("SMTP_PASSWORD", "")
    if not username or not password:
        raise RuntimeError(
            f"{path} needs SMTP_USERNAME= and SMTP_PASSWORD=. The password is not printed."
        )
    return merged


def sender_address(settings: dict[str, str], override: str | None) -> str:
    if override:
        return override
    configured = settings.get("SMTP_FROM", "")
    if configured:
        return configured
    username = settings["SMTP_USERNAME"]
    if "@" in username:
        return username
    raise RuntimeError(
        "Set SMTP_FROM= in the SMTP config, or pass --from. "
        "SMTP2GO needs a verified sender address."
    )


def recipient_address(settings: dict[str, str], override: str | None) -> str:
    if override:
        return override
    configured = settings.get("SMTP_TO", "")
    if configured:
        return configured
    raise RuntimeError("Pass --to, or set SMTP_TO= in the SMTP config.")


def send_mail(
    settings: dict[str, str],
    recipient: str,
    sender: str,
    subject: str,
    body: str,
) -> None:
    host = settings.get("SMTP_HOST") or SMTP_HOST
    port_text = settings.get("SMTP_PORT") or str(SMTP_PORT)
    try:
        port = int(port_text)
    except ValueError as exc:
        raise RuntimeError(f"SMTP_PORT is not a number: {port_text}") from exc
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    context = ssl.create_default_context()
    username = settings["SMTP_USERNAME"]
    password = settings["SMTP_PASSWORD"]
    try:
        if port in SSL_PORTS:
            with smtplib.SMTP_SSL(host, port, timeout=30, context=context) as smtp:
                smtp.login(username, password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=30) as smtp:
                smtp.ehlo()
                smtp.starttls(context=context)
                smtp.ehlo()
                smtp.login(username, password)
                smtp.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise RuntimeError(
            "SMTP login failed. Check SMTP_USERNAME and SMTP_PASSWORD. "
            "The password was not printed."
        ) from exc
    except (OSError, smtplib.SMTPException) as exc:
        detail = str(exc)
        if password and password in detail:
            detail = detail.replace(password, "[redacted]")
        raise RuntimeError(f"Could not send mail: {detail}") from exc


def should_alert(charge: int, armed: bool) -> tuple[bool, bool]:
    """Return (send now, armed for the next reading)."""
    if charge <= LOW_PERCENT and armed:
        return True, False
    if charge > REARM_PERCENT:
        return False, True
    return False, armed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Email when the BUSY Bar battery is at 10% or below."
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("BUSYBAR_HOST", DEFAULT_HOST),
        help=f"Bar address. USB default is {DEFAULT_HOST}. Env: BUSYBAR_HOST.",
    )
    parser.add_argument(
        "--minutes",
        type=int,
        default=DEFAULT_MINUTES,
        help=f"Minutes between battery checks. Default is {DEFAULT_MINUTES}.",
    )
    parser.add_argument(
        "--to",
        help="Recipient address. Or set SMTP_TO= in the SMTP config.",
    )
    parser.add_argument(
        "--from",
        dest="sender",
        help="Verified sender address. Or set SMTP_FROM= in the SMTP config.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"SMTP2GO login file or directory. Default is {DEFAULT_CONFIG}.",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Send one test email and exit. Does not read the battery.",
    )
    args = parser.parse_args()
    host = args.host.strip()
    token = os.environ.get("BUSYBAR_TOKEN") or None
    if args.minutes < 1:
        print("Minutes must be 1 or more.")
        return 1
    try:
        settings = load_smtp(args.config.expanduser())
        recipient = recipient_address(settings, args.to)
        sender = sender_address(settings, args.sender)
        if args.test:
            send_mail(
                settings,
                recipient,
                sender,
                "BUSY Bar battery mail test",
                "This is a test from battery_mail.py. Mail is working.",
            )
            print(f"Test email sent to {recipient}.")
            return 0
        armed = True
        while True:
            charge, state = read_power(host, token)
            send, armed = should_alert(charge, armed)
            print(f"{charge}% ({state}).")
            if send:
                send_mail(
                    settings,
                    recipient,
                    sender,
                    f"BUSY Bar battery is at {charge}%",
                    (
                        f"The BUSY Bar battery is at {charge}% ({state}).\n"
                        f"Checked at http://{host}/api/status/power.\n"
                        "Another email is sent only after it climbs above "
                        f"{REARM_PERCENT}% and then drops to {LOW_PERCENT}% or below again."
                    ),
                )
                print(f"Low-battery email sent to {recipient}.")
            time.sleep(args.minutes * 60)
    except KeyboardInterrupt:
        print("\nStopped.")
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
