"""Command line entry point: `slsaw <role>`."""

from __future__ import annotations

import argparse
import logging
import signal

from slsaw.config import get_settings
from slsaw.logs import configure

logger = logging.getLogger("slsaw")


def _worker(role: str, metrics_port: int) -> None:
    from prometheus_client import start_http_server

    from slsaw.runtime import Runtime

    runtime = Runtime(get_settings())
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: runtime.stop.set())
    runtime.prepare(needs_bus=role != "analyse")
    getattr(runtime, f"start_{role}")()
    start_http_server(metrics_port)  # doubles as the health check: up only once started
    logger.info("%s worker started", role)
    runtime.stop.wait()
    runtime.shutdown()


def _serve(host: str, port: int, lite: bool) -> None:
    import uvicorn

    from slsaw.api.main import create_app

    app = create_app(get_settings(), lite=lite)
    uvicorn.run(app, host=host, port=port, log_config=None, proxy_headers=True)


def main() -> None:
    parser = argparse.ArgumentParser(prog="slsaw", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for role, text in (
        ("ingest", "read news feeds and publish to the bus"),
        ("process", "enrich articles and build stories"),
        ("analyse", "refresh signals, risk and insights"),
    ):
        command = commands.add_parser(role, help=text)
        command.add_argument("--metrics-port", type=int, default=9100)
    for role, text in (
        ("api", "serve the API; needs the other workers"),
        ("lite", "run everything in this one process, in memory"),
    ):
        command = commands.add_parser(role, help=text)
        command.add_argument("--host", default="127.0.0.1")
        command.add_argument("--port", type=int, default=8000)
    commands.add_parser("fetch-models", help="download the sentence encoder")
    args = parser.parse_args()

    settings = get_settings()
    configure(settings.log_level, settings.log_json)
    if args.command == "fetch-models":
        from slsaw.ml.encoder import fetch

        fetch(settings.encoder_dir)
    elif args.command in ("api", "lite"):
        _serve(args.host, args.port, lite=args.command == "lite")
    else:
        _worker(args.command, args.metrics_port)


if __name__ == "__main__":
    main()
