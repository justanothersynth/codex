#!/usr/bin/env python3
"""Smoke-test the real plugin browser through a private Codex Unix socket on macOS or Linux."""

from __future__ import annotations

import argparse
import fcntl
import os
import pty
import re
import select
import shutil
import struct
import subprocess
import tempfile
import termios
import time
from contextlib import ExitStack
from pathlib import Path


def binary(name: str) -> str:
    """Resolve a single executable without interpreting shell expressions."""
    executable = shutil.which(name)
    if not executable:
        raise argparse.ArgumentTypeError("Codex executable not found")
    return os.path.abspath(executable)


def stop(process: subprocess.Popen[bytes]) -> None:
    """Reap only a process started by this test."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def check(client: str, server: str, minimum: int) -> None:
    """Open the catalog twice and check that the same session still accepts local commands."""
    with ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp")))
        socket = folder / "browser.sock"
        endpoint = f"unix://{socket}"
        backend = subprocess.Popen(
            [server, "app-server", "--listen", endpoint],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        stack.callback(stop, backend)
        deadline = time.monotonic() + 30
        while not socket.exists():
            if backend.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("The local app server did not start")
            time.sleep(0.1)

        master, slave = pty.openpty()
        stack.callback(os.close, master)
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 48, 130, 0, 0))
            terminal = subprocess.Popen(
                [client, "--remote", endpoint, "--no-alt-screen"],
                stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
            )
        finally:
            os.close(slave)
        stack.callback(stop, terminal)

        def read_until(pattern: bytes | None, seconds: float) -> bytes:
            """Answer cursor queries while matching UI markers without logging terminal data."""
            screen = b""
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if terminal.poll() is not None or backend.poll() is not None:
                    raise RuntimeError("Client or app server exited early")
                if not select.select([master], [], [], 0.1)[0]:
                    continue
                chunk = os.read(master, 65536)
                if not chunk:
                    raise RuntimeError("Terminal closed")
                if b"\x1b[6n" in chunk:
                    os.write(master, b"\x1b[1;1R")
                screen = (screen + chunk)[-131072:]
                visible = re.sub(rb"\x1b\[[0-9;:?]*[ -/]*[@-~]", b"", screen).lower()
                if b"reconnecting" in visible or b"conversation is unavailable" in visible:
                    raise RuntimeError("Codex disconnected during the browser check")
                if pattern and (match := re.search(pattern, visible)):
                    return match[1]
            if pattern:
                raise RuntimeError("Timed out waiting for the expected UI")
            return b""

        def command(value: bytes) -> None:
            """Send one local slash command to the test terminal."""
            os.write(master, value)
            read_until(None, 0.4)
            os.write(master, b"\r")

        read_until(rb"(context left|for shortcuts|openai codex|use /skills|gpt-[56]|\? for)", 30)
        read_until(None, 3)
        for attempt in (1, 2):
            print(f"Opening /plugins ({attempt}/2)", flush=True)
            command(b"/plugins")
            total = int(read_until(rb"installed\s*\d+\s*of\s*([\d,]+)\s*available", 300).replace(b",", b""))
            if total < minimum:
                raise RuntimeError(f"Only {total} plugins found, expected at least {minimum}")
            print(f"Found {total} plugins", flush=True)
            read_until(None, 3)
            os.write(master, b"\x1b")
            read_until(None, 3)
            command(b"/status")
            read_until(rb"(weekly limit|5h limit|context window|session id|permissions:|session:|account:)", 30)
            os.write(master, b"\x1b")
            read_until(None, 1)
            print("Session responded to /status", flush=True)


def main() -> None:
    """Select either an upstream binary or a local client and a matching server."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=binary, default="codex")
    parser.add_argument("--server", type=binary, help="defaults to the client executable")
    parser.add_argument("--minimum", type=int, default=1, help="expected minimum number of available plugins")
    args = parser.parse_args()
    if args.minimum < 1:
        parser.error("--minimum must be positive")
    try:
        check(args.client, args.server or args.client, args.minimum)
    except (OSError, RuntimeError) as exc:
        raise SystemExit(f"Browser check failed. {exc}") from None


if __name__ == "__main__":
    main()
