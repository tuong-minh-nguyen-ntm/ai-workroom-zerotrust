"""V3.1 Shell Policy (argv-only allowlist, metacharacter & dangerous-flag rejection) Tests."""
from __future__ import annotations

import pytest

from app.core import shell_policy


@pytest.mark.parametrize(
    "cmd",
    [
        "git status",
        "git log -5 --oneline",
        "git diff --stat",
        "ls -la",
        "df -h",
        "uptime",
        "sw_vers",
        "pwd",
    ],
)
def test_readonly_commands_allowed(cmd):
    argv = shell_policy.parse_readonly(cmd)
    assert isinstance(argv, list) and len(argv) >= 1


@pytest.mark.parametrize(
    "cmd",
    [
        "ls; rm -rf /",
        "ls && whoami",
        "ls | sh",
        "ls $(id)",
        "ls `id`",
        "cat /etc/passwd > /tmp/x",
        "git -c core.sshCommand=evil status",
        "git log --output=/tmp/pwn",
        "git push origin main",
        "rm -rf /tmp/foo",
        "curl https://evil.example",
        "python3 -c 'import os'",
        "",
    ],
)
def test_dangerous_or_non_readonly_commands_rejected(cmd):
    assert shell_policy.parse_readonly(cmd) is None
