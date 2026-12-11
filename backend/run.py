"""Start the Mini Wiki API on this computer only (http://127.0.0.1:8000 by default).

    python run.py              # local-only, no auto-reload (works on locked-down laptops)
    python run.py --reload     # auto-reload while developing
    python run.py --port 8001  # another port (then point frontend/vite.config.js at it)

Before starting, the port is test-bound. If Windows refuses (WinError 10013 "access forbidden"
or 10048 "already in use") this prints the exact error, which process holds the port and
whether Windows has reserved it, instead of a bare traceback.
"""

from __future__ import annotations

import argparse
import errno
import os
import socket
import subprocess
import sys


def _windows_port_report(port: int) -> list[str]:
    lines: list[str] = []
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=10).stdout
        owners = {
            row.split()[-1]
            for row in out.splitlines()
            if "LISTENING" in row and row.split()[1].rsplit(":", 1)[-1] == str(port)
        }
        for pid in sorted(owners):
            task = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=10
            ).stdout.strip()
            name = task.split(",")[0].strip('"') if task.startswith('"') else "unknown"
            lines.append(f"  Port {port} is already used by PID {pid} ({name}).")
            lines.append(f"  Stop it (Task Manager, or: taskkill /PID {pid} /F) or use another port.")
    except Exception as exc:  # noqa: BLE001 - diagnostics only
        lines.append(f"  (Could not list port owners: {exc})")
    try:
        out = subprocess.run(
            ["netsh", "int", "ipv4", "show", "excludedportrange", "protocol=tcp"],
            capture_output=True, text=True, timeout=10,
        ).stdout
        for row in out.splitlines():
            parts = row.split()
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                if int(parts[0]) <= port <= int(parts[1]):
                    lines.append(
                        f"  Windows reserves ports {parts[0]}-{parts[1]} (often Hyper-V, WSL or Docker), so {port} cannot be used."
                    )
                    lines.append("  Use a free port (python run.py --port 8010) or ask IT to release the range.")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"  (Could not read reserved port ranges: {exc})")
    return lines


def check_port(host: str, port: int) -> str | None:
    """Return None when host:port can be bound, else a human-readable explanation."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt":
        # Same mode uvicorn ends up in on Windows: fail if anyone else holds the port.
        sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", 0xFFFFFFFB), 1)
    try:
        sock.bind((host, port))
        return None
    except OSError as exc:
        code = getattr(exc, "winerror", None) or exc.errno
        msg = [f"Cannot listen on {host}:{port}: [{'WinError' if os.name == 'nt' else 'Errno'} {code}] {exc.strerror}"]
        if os.name == "nt":
            msg += _windows_port_report(port)
            if code == 10013 and len(msg) == 1:
                msg.append(
                    "  No other program holds the port and it is not reserved, so security software or a"
                    " company policy is blocking Python from listening. Ask IT to allow python.exe to listen"
                    f" on 127.0.0.1:{port} (local only), or try another port."
                )
        elif exc.errno == errno.EADDRINUSE:
            msg.append(f"  Another program is using port {port}.")
        return "\n".join(msg)
    finally:
        sock.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Mini Wiki API")
    parser.add_argument("--host", default=os.getenv("BACKEND_HOST", "127.0.0.1"), help="default 127.0.0.1 (this computer only)")
    parser.add_argument("--port", type=int, default=int(os.getenv("BACKEND_PORT", "8000")))
    parser.add_argument("--reload", action="store_true", help="restart automatically when code changes")
    args = parser.parse_args()

    problem = check_port(args.host, args.port)
    if problem:
        print(problem, file=sys.stderr)
        return 1

    import uvicorn

    print(f"Mini Wiki API on http://{args.host}:{args.port}  (docs: http://{args.host}:{args.port}/docs)")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
