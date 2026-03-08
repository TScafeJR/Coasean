import logging
import sys
from typing import Any

import colorama
import structlog

colorama.init(strip=False)


def _add_logger_name(logger: Any, method: str, event_dict: dict) -> dict:
    """Like structlog.stdlib.add_logger_name but safe for PrintLogger."""
    name = getattr(logger, "name", None)
    if name:
        event_dict["logger"] = name
    return event_dict


def setup_logging(fmt: str = "pretty") -> None:
    """Configure logging output format.

    fmt="pretty"  — colourised, human-readable key=value output (default)
    fmt="json"    — one JSON object per line, suitable for log aggregators
    """
    if fmt == "json":
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            _add_logger_name,
            structlog.processors.TimeStamper(fmt="%H:%M:%S"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.ExceptionRenderer(),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(sys.stdout),
        cache_logger_on_first_use=True,
    )

    # Route stdlib loggers (psycopg, pool internals, etc.) through a plain handler.
    # Keep them at WARNING so they don't drown out arena output.
    stdlib_handler = logging.StreamHandler(sys.stdout)
    stdlib_handler.setFormatter(logging.Formatter(
        fmt="\033[2m%(asctime)s\033[0m \033[35m%(name)s\033[0m %(message)s",
        datefmt="%H:%M:%S",
    ))
    root = logging.getLogger()
    root.handlers = [stdlib_handler]
    root.setLevel(logging.WARNING)

    # Re-enable INFO for our own stdlib-based loggers (rl_agent, db, etc.)
    logging.getLogger("blackjack_arena").setLevel(logging.INFO)
