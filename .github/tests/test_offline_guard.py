"""Check the PR runner's network policy without performing DNS lookups or connections.

Run from the repository root with PYTHONPATH=.github/offline set before Python starts.
"""

from pathlib import Path
import socket
import sys
from types import SimpleNamespace

import pytest


def test_runner_loaded_repository_guard():
    # Importing sitecustomize here would hide a missing PYTHONPATH in the workflow.
    guard = sys.modules.get("sitecustomize")
    expected = Path(__file__).resolve().parents[1] / "offline" / "sitecustomize.py"
    assert guard is not None, "Set PYTHONPATH=.github/offline before starting Python"
    assert Path(guard.__file__).resolve() == expected


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "::1"])
def test_local_server_lookup_is_allowed(host):
    sys.audit("socket.getaddrinfo", host, 3100, 0, 0, 0)


@pytest.mark.parametrize("family, address", [
    (socket.AF_INET, ("127.0.0.1", 3100)),
    (socket.AF_INET6, ("::1", 3100, 0, 0)),
])
def test_local_server_connection_is_allowed(family, address):
    sys.audit("socket.connect", SimpleNamespace(family=family), address)


def test_external_hostname_is_blocked_before_resolution():
    with pytest.raises(OSError, match="External connections are disabled"):
        sys.audit("socket.getaddrinfo", "mail.invalid", 443, 0, 0, 0)


@pytest.mark.parametrize("family, address", [
    (socket.AF_INET, ("192.0.2.1", 443)),
    (socket.AF_INET6, ("2001:db8::1", 443, 0, 0)),
])
def test_direct_connection_cannot_bypass_lookup_guard(family, address):
    with pytest.raises(OSError, match="External connections are disabled"):
        sys.audit("socket.connect", SimpleNamespace(family=family), address)
