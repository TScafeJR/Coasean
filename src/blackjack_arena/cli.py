import asyncio
import signal
import sys
from pathlib import Path

import click
import psycopg

from blackjack_arena.config import config
from blackjack_arena.logging_config import setup_logging

_LOG_FORMAT = click.option(
    "--log-format",
    "log_fmt",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Log output format.",
)


@click.group()
def cli() -> None:
    """Autonomous Blackjack Arena — multi-agent simulation."""


@cli.command("apply-schema")
def cmd_apply_schema() -> None:
    """Create (or update) all database tables idempotently."""
    setup_logging()
    asyncio.run(_apply_schema())


@cli.command("seed")
@click.option("--agents", default=20, show_default=True, help="Total number of agents to create.")
@click.option(
    "--mix",
    default="random=5,basic=5,rl=10",
    show_default=True,
    help='Comma-separated type=count pairs, e.g. "random=5,basic=5,rl=10".',
)
def cmd_seed(agents: int, mix: str) -> None:
    """Insert agent rows into the database."""
    setup_logging()
    asyncio.run(_seed(agents, mix))


@cli.command("run")
@click.option("--agents", default=20, show_default=True)
@click.option("--tables", default=8, show_default=True)
@click.option("--hands-per-match", default=25, show_default=True)
@click.option("--tick-ms", default=0, show_default=True, help="Delay between matches per table (ms).")
@_LOG_FORMAT
def cmd_run(agents: int, tables: int, hands_per_match: int, tick_ms: int, log_fmt: str) -> None:
    """Start the arena and run until Ctrl+C."""
    setup_logging(log_fmt)
    asyncio.run(_run(agents, tables, hands_per_match, tick_ms))


@cli.command("dashboard")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8050, show_default=True)
@_LOG_FORMAT
def cmd_dashboard(host: str, port: int, log_fmt: str) -> None:
    """Launch the ELO history dashboard at http://<host>:<port>."""
    setup_logging(log_fmt)
    import uvicorn

    click.echo(f"Dashboard → http://{host}:{port}")
    uvicorn.run("blackjack_arena.dashboard:app", host=host, port=port, log_level="warning")


async def _apply_schema() -> None:
    schema_path = Path(__file__).parent.parent.parent.parent / "schema.sql"
    if not schema_path.exists():
        schema_path = Path(__file__).parent.parent.parent / "schema.sql"
    if not schema_path.exists():
        click.echo(f"schema.sql not found (tried {schema_path})", err=True)
        sys.exit(1)

    sql = schema_path.read_text()
    statements = [s.strip() for s in sql.split(";") if s.strip() and not s.strip().startswith("--")]

    conn = await psycopg.AsyncConnection.connect(config.database_url, autocommit=True)
    async with conn:
        for stmt in statements:
            await conn.execute(stmt)

    click.echo("Schema applied successfully.")


async def _seed(total_agents: int, mix_str: str) -> None:
    mix: dict[str, int] = {}
    for part in mix_str.split(","):
        k, v = part.strip().split("=")
        mix[k.strip()] = int(v.strip())

    if sum(mix.values()) != total_agents:
        click.echo(
            f"Mix values sum to {sum(mix.values())} but --agents={total_agents}.",
            err=True,
        )
        sys.exit(1)

    valid_types = {"random", "basic", "rl"}
    for t in mix:
        if t not in valid_types:
            click.echo(f"Unknown agent type {t!r}. Valid: {valid_types}", err=True)
            sys.exit(1)

    conn = await psycopg.AsyncConnection.connect(config.database_url)
    async with conn:
        for agent_type, count in mix.items():
            for i in range(1, count + 1):
                await conn.execute(
                    "INSERT INTO agents (name, type, elo) VALUES (%s, %s, 1200)",
                    (f"{agent_type}_{i}", agent_type),
                )
        await conn.commit()

    click.echo(f"Seeded {total_agents} agents: {mix}")


async def _run(num_agents: int, num_tables: int, hands_per_match: int, tick_ms: int) -> None:
    from blackjack_arena.arena import Arena

    arena = Arena(
        num_agents=num_agents,
        num_tables=num_tables,
        hands_per_match=hands_per_match,
        tick_ms=tick_ms,
    )

    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGINT, arena.stop)
    loop.add_signal_handler(signal.SIGTERM, arena.stop)

    await arena.run()


if __name__ == "__main__":
    cli()
