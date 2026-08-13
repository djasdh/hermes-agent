"""``hermes acp-http`` — supervise the Streamable HTTP/WebSocket ACP bridge.

``hermes-acp-http`` is a standalone Rust service that exposes Hermes'
stdio-only ACP server over the ACP HTTP transport (Streamable HTTP +
WebSocket), one ``/acp/<profile>`` endpoint per Hermes profile.  This
subcommand only spawns/stops/reports on that sidecar; the bridge logic
lives entirely in the Rust binary.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from hermes_constants import get_hermes_home

_BINARY_NAMES = ("hermes-acp-http",)
_LOG_FILE = "logs/acp_http.log"
_PID_FILE = "acp_http.pid"
_SHUTDOWN_GRACE_S = 5.0


def _hermes_home() -> Path:
    return get_hermes_home()


def _resolve_binary(explicit: str | None) -> str | None:
    if explicit:
        p = Path(explicit).expanduser()
        return str(p) if p.is_file() else None
    for name in _BINARY_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def _default_profiles() -> list[tuple[str, str]]:
    home = _hermes_home()
    entries: list[tuple[str, str]] = [("default", str(home))]
    profiles_root = home / "profiles"
    if profiles_root.is_dir():
        for child in sorted(profiles_root.iterdir()):
            if child.is_dir() and (child / "config.yaml").exists():
                entries.append((child.name, str(child)))
    return entries


def _profiles_from_args(items: list[str]) -> list[tuple[str, str]]:
    profiles = _default_profiles()
    for item in items:
        if "=" not in item:
            print(f"error: --profile expects NAME=HERMES_HOME, got {item!r}", file=sys.stderr)
            sys.exit(2)
        name, home = item.split("=", 1)
        name = name.strip().lstrip("/")
        home = home.strip()
        if not name or not home:
            print(f"error: invalid --profile {item!r}", file=sys.stderr)
            sys.exit(2)
        profiles = [(n, h) for n, h in profiles if n != name]
        profiles.append((name, home))
    return profiles


def _log_path() -> Path:
    return _hermes_home() / _LOG_FILE


def _pid_path() -> Path:
    return _hermes_home() / _PID_FILE


def _read_pid() -> int | None:
    p = _pid_path()
    try:
        return int(p.read_text().strip())
    except (OSError, ValueError):
        return None


def _write_pid(pid: int) -> None:
    _pid_path().write_text(f"{pid}\n")


def _clear_pid() -> None:
    try:
        _pid_path().unlink()
    except OSError:
        pass


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _cmd_start(args: argparse.Namespace) -> int:
    binary = _resolve_binary(args.binary)
    if binary is None:
        print(
            "error: hermes-acp-http binary not found on PATH "
            f"(looked for {', '.join(_BINARY_NAMES)}). "
            "Build it with `cargo build --release` or pass --binary.",
            file=sys.stderr,
        )
        return 1

    pid = _read_pid()
    if pid is not None and _pid_alive(pid):
        print(f"hermes-acp-http already running (pid {pid}); use `hermes acp-http status`")
        return 0

    profiles = _profiles_from_args(args.profile)
    cmd = [binary, "--host", args.host, "--port", str(args.port)]
    if args.hermes_acp:
        cmd += ["--hermes-acp", args.hermes_acp]
    for name, home in profiles:
        cmd += ["--profile", f"{name}={home}"]

    log = _log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as log_fh:
        proc = subprocess.Popen(
            cmd,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    _write_pid(proc.pid)
    print(f"started hermes-acp-http (pid {proc.pid}) on {args.host}:{args.port}")
    print(f"profiles: {', '.join(name for name, _ in profiles) or '(none)'}")
    print(f"log: {log}")
    return 0


def _cmd_stop(args: argparse.Namespace) -> int:
    pid = _read_pid()
    if pid is None or not _pid_alive(pid):
        print("hermes-acp-http is not running")
        _clear_pid()
        return 0
    print(f"stopping hermes-acp-http (pid {pid})")
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        print(f"warning: failed to signal pid {pid}: {exc}", file=sys.stderr)
    deadline = time.monotonic() + _SHUTDOWN_GRACE_S
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            _clear_pid()
            print("stopped")
            return 0
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    _clear_pid()
    print("stopped (forced after grace period)")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    pid = _read_pid()
    if pid is not None and _pid_alive(pid):
        print(f"running (pid {pid})")
    else:
        print("not running")
        if pid is not None:
            _clear_pid()
    print(f"log: {_log_path()}")
    print("profiles:")
    for name, home in _profiles_from_args(args.profile):
        print(f"  {name} -> {home}")
    return 0


def _cmd_logs(args: argparse.Namespace) -> int:
    log = _log_path()
    if not log.exists():
        print(f"no log at {log}", file=sys.stderr)
        return 1
    cmd = ["tail", "-n", "200", str(log)]
    if args.follow:
        cmd.append("-f")
    return subprocess.call(cmd)


def _cmd_run(args: argparse.Namespace) -> int:
    binary = _resolve_binary(args.binary)
    if binary is None:
        print(
            "error: hermes-acp-http binary not found on PATH "
            f"(looked for {', '.join(_BINARY_NAMES)}).",
            file=sys.stderr,
        )
        return 1
    profiles = _profiles_from_args(args.profile)
    cmd = [binary, "--host", args.host, "--port", str(args.port)]
    if args.hermes_acp:
        cmd += ["--hermes-acp", args.hermes_acp]
    for name, home in profiles:
        cmd += ["--profile", f"{name}={home}"]
    return subprocess.call(cmd)


def _cmd_acp_http(args: argparse.Namespace) -> int:
    if args.acp_http_command is None:
        print("usage: hermes acp-http {start|stop|status|logs|run}", file=sys.stderr)
        return 2
    handler = {
        "start": _cmd_start,
        "stop": _cmd_stop,
        "status": _cmd_status,
        "logs": _cmd_logs,
        "run": _cmd_run,
    }[args.acp_http_command]
    return handler(args)


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--binary",
        help="Explicit path to the hermes-acp-http binary (default: search PATH)",
    )
    parser.add_argument(
        "--profile",
        action="append",
        default=[],
        metavar="NAME=HERMES_HOME",
        help="Profile override; repeatable. Defaults to all configured profiles",
    )


def build_acp_http_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "acp-http",
        help="Streamable HTTP/WebSocket ACP bridge management",
        description="Manage the hermes-acp-http sidecar that exposes Hermes' ACP interface over HTTP",
    )
    sub = parser.add_subparsers(dest="acp_http_command")

    p_start = sub.add_parser("start", help="Start the bridge as a background service")
    _add_common_args(p_start)
    p_start.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    p_start.add_argument("--port", type=int, default=8123, help="Listen port (default: 8123)")
    p_start.add_argument("--hermes-acp", help="Backend ACP stdio command (default: hermes-acp)")

    p_run = sub.add_parser("run", help="Run the bridge in the foreground")
    _add_common_args(p_run)
    p_run.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    p_run.add_argument("--port", type=int, default=8123, help="Listen port (default: 8123)")
    p_run.add_argument("--hermes-acp", help="Backend ACP stdio command (default: hermes-acp)")

    p_status = sub.add_parser("status", help="Show bridge and profile status")
    _add_common_args(p_status)

    p_stop = sub.add_parser("stop", help="Stop the bridge")
    p_logs = sub.add_parser("logs", help="Show bridge logs")
    p_logs.add_argument("-f", "--follow", action="store_true", help="Follow new log lines")

    parser.set_defaults(func=_cmd_acp_http)
