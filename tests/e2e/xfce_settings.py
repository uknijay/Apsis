#!/usr/bin/env python3
"""Write and verify XFCE settings in the current desktop session.

Run as the desktop user. The script finds that user's xfconfd session bus
address from /proc so callers do not need to copy or print the address.
"""

import argparse
import os
from pathlib import Path
import subprocess
import sys


SETTINGS = (
    ("xsettings", "/Net/ThemeName", "string"),
    ("xsettings", "/Net/IconThemeName", "string"),
    ("xfce4-panel", "/panels/panel-1/size", "uint"),
)


def fail(message):
    print(f"xfce_settings: {message}", file=sys.stderr)
    raise SystemExit(2)


def session_bus_address():
    uid = os.getuid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != uid:
                continue
            comm = (entry / "comm").read_text().strip()
            if comm != "xfconfd":
                continue
            environ = (entry / "environ").read_bytes().split(b"\0")
        except (FileNotFoundError, PermissionError, ProcessLookupError, OSError):
            continue
        for item in environ:
            if item.startswith(b"DBUS_SESSION_BUS_ADDRESS="):
                address = item.partition(b"=")[2].decode(errors="replace")
                if address:
                    return address
    fail("could not find a same-user xfconfd session bus in /proc")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("write", "check"))
    parser.add_argument("--theme", default="Adwaita")
    parser.add_argument("--icon-theme", default="Adwaita")
    parser.add_argument("--panel-size", type=int, default=38)
    args = parser.parse_args()

    if os.geteuid() == 0:
        fail("run as the nonroot XFCE desktop user")
    for name in ("DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR"):
        if not os.environ.get(name):
            fail(f"{name} must be set for the desktop session")
    if not 16 <= args.panel_size <= 128:
        fail("--panel-size must be between 16 and 128")

    env = os.environ.copy()
    env["DBUS_SESSION_BUS_ADDRESS"] = session_bus_address()
    expected = (args.theme, args.icon_theme, str(args.panel_size))

    def query(channel, prop, *options):
        return subprocess.run(
            ["xfconf-query", "-c", channel, "-p", prop, *options],
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    if args.mode == "write":
        for (channel, prop, kind), value in zip(SETTINGS, expected):
            result = query(channel, prop, "--create", "-t", kind, "-s", value)
            if result.returncode:
                fail(f"could not write {channel}:{prop} (xfconf-query exit {result.returncode})")

    actual = []
    for channel, prop, _kind in SETTINGS:
        result = query(channel, prop)
        if result.returncode:
            fail(f"could not read {channel}:{prop} (xfconf-query exit {result.returncode})")
        actual.append(result.stdout.strip())
    for (channel, prop, _kind), want, got in zip(SETTINGS, expected, actual):
        if got != want:
            fail(f"{channel}:{prop} is {got!r}; expected {want!r}")
    print(f"XFCE settings {args.mode} verified: theme={actual[0]}, icons={actual[1]}, panel-size={actual[2]}")


if __name__ == "__main__":
    main()
