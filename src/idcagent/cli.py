"""Command-line entry point for IDCAgent."""

import logging
import os

from idcagent.server import main as server_main

logger = logging.getLogger("IDCAgent")


def main() -> None:
    log_level = os.getenv("IDC_LOG_LEVEL", "INFO")
    logging.basicConfig(level=getattr(logging, log_level.upper(), logging.INFO))
    logger.info("Starting IDCAgent")
    server_main(log_level=log_level)


if __name__ == "__main__":
    main()
