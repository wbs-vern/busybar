# busybar

A place to hack on a [BUSY Bar](https://busy.app/): the desk device that shows a status and runs focus timers. This repository is for experiments against that hardware, not a copy of the official firmware or the BUSY app.

The bar speaks HTTP. Plug it into your desktop and run the scripts in this repo there. The agent host is a VM and cannot see the bar.

## Run it on your desktop

```bash
git clone git@github.com-wbs:wbs-vern/busybar.git
cd busybar
python3 check.py
```

Already cloned:

```bash
git pull
python3 check.py
```

`check.py` only reads status over USB at `http://10.0.4.20`. It does not install firmware. If the battery is under 40%, it says the update is blocked and stops.

Show custom text on the front screen:

```bash
python3 say.py "hello"
```

The bar is on Wi-Fi instead of USB:

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 say.py "hello"
```

Put the password only in that shell. Do not commit it. Text longer than about eight characters scrolls. The front panel is 72×16.

Show the battery percent on that same screen:

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 battery.py
```

`battery.py` only reads power status and draws it. It does not install firmware. `--watch 30` redraws every 30 seconds until you stop it.

Email yourself when the battery is at 10% or below. Leave it running. The default check is every 15 minutes. It sends once, then waits until the battery is above 15% before it can send again. The SMTP2GO username and password stay in `~/.config/smt2go/smtp` as `SMTP_USERNAME=` and `SMTP_PASSWORD=`. Put `SMTP_TO=` and `SMTP_FROM=` there too, or pass `--to` and `--from`. `--test` sends one message and does not read the battery.

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 battery_mail.py --test --to you@example.com
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 battery_mail.py --minutes 15 --to you@example.com
```

Start and stop a BUSY session from the desktop. This uses the bar's own busy theme, the red BUSY wordmark, for that session. It does not press the buttons.

```bash
python3 -m pip install busylib
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 busy.py on
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 busy.py off
```

`status`, `pause`, and `resume` are there too. `on` runs whatever timer the BUSY card is set to. That command needs `busylib`. The others do not.

Show a gym sign until you clear it. The front screen says GYM with a barbell on each side. A running BUSY session is stopped first, because its theme would cover the drawing.

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 gym.py on
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 gym.py off
```

Show Free Time until you clear it. The words are centered. A sun sits on the left and a star on the right.

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 freetime.py on
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 freetime.py off
```

Show Tinkering until you clear it. The word is centered, with a gear on the left and a screwdriver on the right.

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 tinkering.py on
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 tinkering.py off
```

Scroll a short quote in the large font. Leave it running and the line changes on a timer. `--minutes` is how often. The default is 60. `--speed` is pixels per minute. The default is 240. Use 0 to hold the line still. `--once` draws one quote and exits.

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 quotes.py
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 quotes.py --speed 120 --minutes 15
```

Use your own lines instead. Put one quote per line. Blank lines and lines starting with `#` are skipped. Pass one file or several. They are pooled, and each turn picks a line at random. It will not repeat the line it just showed when another exists.

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 quotes.py --file my-lines.txt other-lines.txt --minutes 10
```

Or show a `fortune`. The command has to be installed on the machine that runs the script. Each turn runs it again. A line break in the fortune becomes a space so it can scroll. With no names, it uses `platitudes education science computers humorists art sports work politics tao`. Pass names to use only those.

```bash
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 quotes.py --fortune --minutes 15
BUSYBAR_HOST=192.168.1.20 BUSYBAR_TOKEN='your-password' python3 quotes.py --fortune computers science --minutes 15
```

Needs Python 3.

## Connect it to a desktop

Official setup: [Set up via PC](https://docs.busy.app/bar/basics/setup-on-pc). Short version:

1. Plug a USB-C cable into the port on the bottom of the bar and into the computer. That link is a virtual Ethernet adapter.
2. Over USB the address is always `10.0.4.20`. No token is required on that link.
3. Open [http://10.0.4.20](http://10.0.4.20) for the local web UI (Wi-Fi, firmware, account, brightness, volume).
4. Check that the API answers:

```bash
curl -fsS http://10.0.4.20/api/status/system
curl -fsS http://10.0.4.20/api/status/firmware
```

Interactive docs for the firmware on the device: [http://10.0.4.20/docs](http://10.0.4.20/docs).

If the page does not load, restart the bar by holding **Start/Pause** and **Back** for 3 seconds. A hard reboot is holding **Back** for about 20 seconds. Allow the browser to reach the local network.

Wi-Fi on the bar is 2.4 GHz only. LAN and internet API calls need a password or a BUSY account token. USB does not. Do not commit Wi-Fi passwords or API tokens.

## Start hacking

Development map: [BUSY Bar development](https://docs.busy.app/bar/dev).

| Path | What it is |
| --- | --- |
| USB HTTP API | `http://10.0.4.20/api` — control from any language, no auth |
| On-device reference | `http://10.0.4.20/docs` and `http://10.0.4.20/openapi.yaml` |
| Public reference | [api.busy.app/busybar/docs](https://api.busy.app/busybar/docs) |
| Python | [`busylib`](https://pypi.org/project/busylib/) |
| TypeScript | [`@busy-app/busy-lib`](https://go.busy.app/typescript-library) |
| Apps on the device | [JS apps](https://docs.busy.app/bar/dev/js-apps) |
| Firmware | [busy-app/busybar-firmware](https://github.com/busy-app/busybar-firmware) |

USB base URL is `http://10.0.4.20/api`. Over Wi-Fi it is `http://<bar-ip>/api` with an `X-API-Token` header, and only after HTTP API access is turned on in the Network tab. Over the internet it is `https://api.busy.app/busybar` with `Authorization: Bearer <token>`.

Once `check.py` can see the bar, the same USB link is where later scripts go. Do not start a firmware update below 40% battery.

## Docs

- [BUSY Bar documentation](https://docs.busy.app/)
- [First start](https://docs.busy.app/bar/basics/first-start)
- [HTTP API](https://docs.busy.app/bar/dev/http-api)
