"""T-OFF-1 (skeleton form): the base install works with the network disabled.

Full T-OFF-1 needs a mock workflow (H08). At H01 it means: the guard blocks
network access, and the CLI and model layer work without it.
"""

from __future__ import annotations

import socket
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from intelligence_harness.cli.main import app


def test_guard_blocks_outbound_connections() -> None:
    with pytest.raises(RuntimeError, match="network access attempted"):
        socket.create_connection(("example.com", 443), timeout=1)
    with pytest.raises(RuntimeError, match="network access attempted"):
        socket.getaddrinfo("example.com", 443)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError, match="network access attempted"):
            s.connect(("93.184.216.34", 443))
    finally:
        s.close()


def test_cli_works_offline(tmp_path: object) -> None:
    result = CliRunner().invoke(app, ["doctor", str(tmp_path)], env={"IH_OFFLINE": "1"})
    assert result.exit_code == 0, result.output
    assert "offline mode on" in result.output


def test_package_imports_in_a_fresh_process_without_network_modules_touching_sockets() -> None:
    code = (
        "import socket\n"
        "def boom(*a, **k): raise SystemExit('socket used at import')\n"
        "socket.socket.connect = boom\n"
        "socket.create_connection = boom\n"
        "import intelligence_harness.core.types, intelligence_harness.cli.main\n"
        "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"
