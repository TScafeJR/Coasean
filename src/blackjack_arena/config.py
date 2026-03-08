import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _get_conninfo() -> str:
    """Build a psycopg conninfo string from DATABASE_URL or individual PG* vars.

    Individual PG* vars are preferred when the password contains special characters
    (e.g. '@') that would need percent-encoding in a URL.
    """
    if url := os.environ.get("DATABASE_URL"):
        return url
    from psycopg.conninfo import make_conninfo  # noqa: PLC0415

    mapping = [
        ("PGHOST", "host"),
        ("PGPORT", "port"),
        ("PGUSER", "user"),
        ("PGPASSWORD", "password"),
        ("PGDATABASE", "dbname"),
    ]
    kwargs = {key: os.environ[pg] for pg, key in mapping if pg in os.environ}
    if not kwargs:
        raise RuntimeError(
            "No database credentials found. Set DATABASE_URL or "
            "PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE in .env"
        )
    return make_conninfo(**kwargs)


@dataclass
class Config:
    database_url: str = field(default_factory=_get_conninfo)

    num_agents: int = 20
    num_tables: int = 8
    hands_per_match: int = 25
    tick_ms: int = 0

    num_decks: int = 6
    reshuffle_penetration: float = 0.75

    elo_k_factor: float = 32.0

    rl_alpha: float = 0.1
    rl_gamma: float = 0.95
    rl_epsilon: float = 0.15
    rl_epsilon_min: float = 0.01
    rl_epsilon_decay: float = 0.995
    rl_memory_k: int = 5

    pool_min_size: int = 2
    pool_max_size: int = 20


config = Config()
