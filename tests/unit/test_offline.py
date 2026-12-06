"""T-OFF-1 (skeleton form): the base install works with the network disabled.

Full T-OFF-1 needs a mock workflow (H08). At H01 it means: the guard blocks
network access by every route we know of, and the CLI and model layer work
without it.
"""

from __future__ import annotations

import _socket
import asyncio
import os
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest
from typer.testing import CliRunner

from intelligence_harness.cli.main import app

BLOCKED = "network access attempted"


def test_guard_blocks_high_level_apis() -> None:
    with pytest.raises(RuntimeError, match=BLOCKED):
        socket.create_connection(("93.184.216.34", 443), timeout=1)
    with pytest.raises(RuntimeError, match=BLOCKED):
        socket.getaddrinfo("example.com", 443)
    with pytest.raises(RuntimeError, match=BLOCKED):
        socket.gethostbyname("example.com")
    with pytest.raises((RuntimeError, OSError)):
        urllib.request.urlopen("http://93.184.216.34/", timeout=1)


def test_guard_blocks_raw_and_udp_and_loopback() -> None:
    raw = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError, match=BLOCKED):
            raw.connect(("93.184.216.34", 443))
    finally:
        raw.close()
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(RuntimeError, match=BLOCKED):
            udp.sendto(b"x", ("93.184.216.34", 53))
    finally:
        udp.close()
    loop = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError, match=BLOCKED):
            loop.connect(("127.0.0.1", 9))  # a local proxy would be a way out
    finally:
        loop.close()


def test_guard_blocks_asyncio() -> None:
    async def go() -> None:
        await asyncio.open_connection("127.0.0.1", 9)

    with pytest.raises(RuntimeError, match=BLOCKED):
        asyncio.run(go())


def test_proxy_env_cleared() -> None:
    assert not any(k in os.environ for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"))


def test_cli_works_offline(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["doctor", str(tmp_path)], env={"IH_OFFLINE": "1"})
    assert result.exit_code == 0, result.output
    assert "offline mode on" in result.output


def test_package_imports_in_a_fresh_process_without_touching_sockets() -> None:
    code = (
        "import sys\n"
        "def hook(event, args):\n"
        "    if event.startswith('socket.') and event != 'socket.__new__':\n"
        "        raise SystemExit('socket used at import: ' + event)\n"
        "sys.addaudithook(hook)\n"
        "import intelligence_harness.core.types, intelligence_harness.cli.main, intelligence_harness.store.repo\n"
        "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"
