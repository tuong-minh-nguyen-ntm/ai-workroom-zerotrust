"""Read-only command policy: argv allowlist (no shell), per-command flag allowlists, path sandbox."""
from __future__ import annotations

import asyncio
import os
import re
import shlex
import shutil
from pathlib import Path

_META = re.compile(r"[;&|><`$()\n\r\\*?\[\]{}~!#]")
_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_./:+=@%,\- ]+$")


def read_roots() -> list[Path]:
    raw = os.environ.get("WORKROOM_READ_ROOTS")
    roots = [Path(p) for p in raw.split(os.pathsep) if p] if raw else [Path.home() / "Projects" / "AI Workroom"]
    return [r.resolve() for r in roots]


def _path_ok(tok: str) -> bool:
    if ".." in Path(tok).parts:
        return False
    p = Path(tok)
    try:
        real = (p if p.is_absolute() else read_roots()[0] / p).resolve()
    except Exception:  # noqa: BLE001
        return False
    return any(real == r or r in real.parents for r in read_roots())


def _flags(*allowed: str):
    s = set(allowed)
    return lambda t: t in s


def _letters(allowed: str, prefix="-"):
    rx = re.compile(rf"^{re.escape(prefix)}[{allowed}]+$")
    return lambda t: bool(rx.match(t))


_NONE = lambda t: False  # noqa: E731
_SPECS: dict[str, tuple] = {
    "pwd": (_NONE, _NONE, 0),
    "whoami": (_NONE, _NONE, 0),
    "id": (_NONE, _NONE, 0),
    "uptime": (_NONE, _NONE, 0),
    "sw_vers": (_NONE, _NONE, 0),
    "vm_stat": (_NONE, _NONE, 0),
    "memory_pressure": (_NONE, _NONE, 0),
    "uname": (_flags("-a", "-m", "-r", "-s"), _NONE, 0),
    "date": (_flags("-u"), lambda t: bool(re.match(r"^\+[%A-Za-z0-9 :_./-]*$", t)), 1),
    "df": (_flags("-h", "-H", "-k", "-i"), lambda t: bool(re.match(r"^/[A-Za-z0-9_./-]*$", t)) and ".." not in t, 2),
    "du": (_letters("shkc"), _path_ok, 4),
    "ls": (_letters("lahtrSRF1d"), _path_ok, 8),
    "ps": (_flags("aux", "-ef", "-A", "-e"), _NONE, 0),
    "which": (_NONE, lambda t: bool(re.match(r"^[A-Za-z0-9_.+-]+$", t)), 3),
    "ifconfig": (_NONE, lambda t: bool(re.match(r"^(en|lo|utun|bridge)[0-9]*$", t)), 1),
}
_GIT = {
    "status": (_flags("-s", "--short", "-b", "--branch", "--porcelain"), _path_ok, 4),
    "branch": (_flags("-a", "-r", "-v", "-vv", "--show-current"), _NONE, 0),
    "log": (
        lambda t: t in {"--oneline", "--stat", "--graph", "--decorate", "--no-color"}
        or bool(re.match(r"^-\d{1,3}$", t)),
        _path_ok,
        4,
    ),
    "diff": (_flags("--stat", "--shortstat", "--name-only", "--cached", "--staged", "--no-color"), _path_ok, 4),
    "rev-parse": (_flags("--abbrev-ref", "--short", "--show-toplevel"), lambda t: t == "HEAD", 1),
    "remote": (_flags("-v"), _NONE, 0),
}
GIT_SAFE_PREFIX = [
    "--no-pager",
    "--no-optional-locks",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "diff.external=",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.pager=cat",
]


def _check(argv_tail, flag_ok, pos_ok, max_pos) -> bool:
    pos = 0
    for t in argv_tail:
        if t.startswith("-") or t in ("aux",):
            if not flag_ok(t):
                return False
        else:
            pos += 1
            if pos > max_pos or not pos_ok(t):
                return False
    return True


def parse_readonly(command: str) -> list[str] | None:
    """Return argv for a provably read-only command, else None."""
    cmd = (command or "").strip()
    if not cmd or len(cmd) > 300 or _META.search(cmd):
        return None
    try:
        argv = shlex.split(cmd)
    except ValueError:
        return None
    if not argv or any(not _SAFE_TOKEN.match(t) for t in argv):
        return None
    name, tail = argv[0], argv[1:]
    if name == "git":
        if not tail or tail[0] not in _GIT:
            return None
        f, p, m = _GIT[tail[0]]
        return ["git", *GIT_SAFE_PREFIX, tail[0], *tail[1:]] if _check(tail[1:], f, p, m) else None
    if name == "ollama":
        return argv if argv in (["ollama", "ps"], ["ollama", "list"], ["ollama", "--version"]) else None
    if name == "pmset":
        ok = len(tail) in (1, 2) and tail[0] == "-g" and (len(tail) == 1 or tail[1] in {"batt", "therm", "assertions", "live"})
        return argv if ok else None
    if name == "sysctl":
        ok = bool(tail) and all(re.match(r"^(-n|hw\.[a-z0-9_.]+)$", t) for t in tail)
        return argv if ok else None
    if name == "scutil":
        return argv if len(tail) == 2 and tail[0] == "--get" and tail[1] in {"ComputerName", "HostName", "LocalHostName"} else None
    spec = _SPECS.get(name)
    if not spec:
        return None
    return argv if _check(tail, *spec) else None


async def run_readonly(argv: list[str], *, cwd: str, env: dict, timeout: float = 20.0, max_chars: int = 3500) -> str:
    exe = shutil.which(argv[0], path=env.get("PATH")) or argv[0]
    p = await asyncio.create_subprocess_exec(
        exe,
        *argv[1:],
        cwd=cwd,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(p.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        p.kill()
        await p.wait()
        return "(timed out and was killed)"
    return out.decode("utf-8", "replace").strip()[:max_chars] or "(no output)"


def osascript_with_args(body_lines: list[str], *args: str) -> list[str]:
    """Pass user data as argv instead of string interpolation into AppleScript."""
    cmd = ["/usr/bin/osascript", "-e", "on run argv"]
    for line in body_lines:
        cmd += ["-e", line]
    cmd += ["-e", "end run", "--", *[str(a) for a in args]]
    return cmd
