"""Run the server: `python -m isfdb_ui [--host HOST] [--port PORT] [--reload]`.

`--host ::` listens on every IPv4 and IPv6 address (one dual-stack socket), so the
site can be reached from other machines by name, e.g. http://lavos.local:8765/.
Plain uvicorn can't do that: with `--host ::` it only accepts IPv6.
"""

import argparse
import os
import socket

import uvicorn


def dual_stack_socket(port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    sock.bind(("::", port))
    return sock


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m isfdb_ui")
    parser.add_argument("--host", default=os.getenv("ISFDB_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("ISFDB_PORT", "8000")))
    parser.add_argument("--reload", action="store_true", help="restart when code changes (development)")
    args = parser.parse_args()

    if args.host == "::" and not args.reload:
        config = uvicorn.Config("isfdb_ui.app:app", port=args.port, proxy_headers=False)
        uvicorn.Server(config).run(sockets=[dual_stack_socket(args.port)])
    else:
        uvicorn.run("isfdb_ui.app:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
