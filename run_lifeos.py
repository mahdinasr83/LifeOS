"""Local-first entry point for launching the LifeOS backend server."""

from __future__ import annotations

import argparse
import uvicorn

from backend.config import get_settings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Launch LifeOS local backend server.")
    parser.add_argument("--host", default=None, help="Loopback host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Port number (default: 8420)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_settings()
    host = args.host or settings.host
    port = args.port or settings.port
    uvicorn.run(
        "backend.main:create_app",
        factory=True,
        host=host,
        port=port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
