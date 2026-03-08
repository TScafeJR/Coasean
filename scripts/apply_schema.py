"""Standalone script: apply schema.sql to the database.

Usage:
    python scripts/apply_schema.py
"""
import asyncio
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

load_dotenv()

SCHEMA_PATH = Path(__file__).parent.parent / "schema.sql"


async def main() -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL not set.", file=sys.stderr)
        sys.exit(1)

    sql = SCHEMA_PATH.read_text()
    statements = [s.strip() for s in sql.split(";") if s.strip() and not s.strip().startswith("--")]

    conn = await psycopg.AsyncConnection.connect(database_url, autocommit=True)
    async with conn:
        for stmt in statements:
            await conn.execute(stmt)

    print("Schema applied successfully.")


if __name__ == "__main__":
    asyncio.run(main())
