"""Standalone script: seed agents into the database.

Usage:
    python scripts/seed_agents.py --agents 20 --mix "random=5,basic=5,rl=10"
"""
import argparse
import asyncio
import os
import sys

import psycopg
from dotenv import load_dotenv

load_dotenv()

VALID_TYPES = {"random", "basic", "rl"}


async def main(total_agents: int, mix: dict[str, int]) -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL not set.", file=sys.stderr)
        sys.exit(1)

    conn = await psycopg.AsyncConnection.connect(database_url)
    async with conn:
        for agent_type, count in mix.items():
            for i in range(1, count + 1):
                await conn.execute(
                    "INSERT INTO agents (name, type, elo) VALUES (%s, %s, 1200)",
                    (f"{agent_type}_{i}", agent_type),
                )
        await conn.commit()

    print(f"Seeded {total_agents} agents: {mix}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed agents into the database.")
    parser.add_argument("--agents", type=int, default=20)
    parser.add_argument("--mix", type=str, default="random=5,basic=5,rl=10")
    args = parser.parse_args()

    mix_parsed: dict[str, int] = {}
    for part in args.mix.split(","):
        k, v = part.strip().split("=")
        k = k.strip()
        if k not in VALID_TYPES:
            print(f"Unknown type {k!r}. Valid: {VALID_TYPES}", file=sys.stderr)
            sys.exit(1)
        mix_parsed[k] = int(v.strip())

    if sum(mix_parsed.values()) != args.agents:
        print(
            f"Mix sums to {sum(mix_parsed.values())}, expected {args.agents}.",
            file=sys.stderr,
        )
        sys.exit(1)

    asyncio.run(main(args.agents, mix_parsed))
