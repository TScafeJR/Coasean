import asyncio
import json
import logging
from datetime import datetime, timezone

import structlog

from blackjack_arena.agents import BaseAgent, create_agent
from blackjack_arena.config import config as global_config
from blackjack_arena.db import close_pool, get_pool
from blackjack_arena.elo import update_elo
from blackjack_arena.engine import MatchResult, Shoe, play_match

logger = structlog.get_logger(__name__)


class Arena:
    def __init__(
        self,
        num_agents: int,
        num_tables: int,
        hands_per_match: int,
        tick_ms: int,
    ) -> None:
        self.num_agents = num_agents
        self.num_tables = num_tables
        self.hands_per_match = hands_per_match
        self.tick_ms = tick_ms
        self._agent_queue: asyncio.Queue[int] = asyncio.Queue()
        self._agents: dict[int, BaseAgent] = {}
        self._stop_event = asyncio.Event()
        self._matches_completed = 0

    def stop(self) -> None:
        logger.info("Shutdown requested — finishing in-flight matches…")
        self._stop_event.set()

    async def _load_agents(self) -> None:
        pool = await get_pool()
        async with pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id, name, type, elo FROM agents ORDER BY id LIMIT %s",
                (self.num_agents,),
            )
            rows = await cur.fetchall()

        if len(rows) < self.num_agents:
            raise RuntimeError(
                f"DB has {len(rows)} agents but {self.num_agents} were requested. "
                "Run: python -m blackjack_arena.cli seed"
            )

        for agent_id, name, agent_type, elo in rows:
            agent = create_agent(agent_id, name, agent_type, elo)
            self._agents[agent_id] = agent
            await self._agent_queue.put(agent_id)

        init_tasks = [a.initialize() for a in self._agents.values()]
        await asyncio.gather(*init_tasks)
        logger.info("agents_ready", count=len(self._agents))

    async def _create_match_record(self, agent_a_id: int, agent_b_id: int) -> int:
        pool = await get_pool()
        async with pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO matches (agent_a_id, agent_b_id) VALUES (%s, %s) RETURNING id",
                (agent_a_id, agent_b_id),
            )
            row = await cur.fetchone()
        return row[0]  # type: ignore[index]

    async def _persist_result(
        self,
        match_id: int,
        result: MatchResult,
        agent_a: BaseAgent,
        agent_b: BaseAgent,
    ) -> None:
        if result.winner_agent_id == agent_a.id:
            score_a = 1.0
        elif result.winner_agent_id == agent_b.id:
            score_a = 0.0
        else:
            score_a = 0.5

        elo_a_before = agent_a.elo
        elo_b_before = agent_b.elo
        new_elo_a, new_elo_b = update_elo(elo_a_before, elo_b_before, score_a, global_config.elo_k_factor)

        pool = await get_pool()
        async with pool.connection() as conn:
            await conn.execute(
                """
                UPDATE matches
                SET finished_at = %s, agent_a_net = %s, agent_b_net = %s, winner_agent_id = %s
                WHERE id = %s
                """,
                (result.finished_at, result.agent_a_net, result.agent_b_net, result.winner_agent_id, match_id),
            )

            for hand in result.hand_results:
                await conn.execute(
                    """
                    INSERT INTO hands
                        (match_id, agent_id, dealer_upcard, player_cards, dealer_cards, outcome, reward, created_at)
                    VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, NOW())
                    """,
                    (
                        hand.match_id,
                        hand.agent_id,
                        hand.dealer_upcard,
                        json.dumps(hand.player_cards),
                        json.dumps(hand.dealer_cards),
                        hand.outcome.value,
                        hand.reward,
                    ),
                )

            await conn.execute(
                "UPDATE agents SET elo = %s, updated_at = NOW() WHERE id = %s",
                (new_elo_a, agent_a.id),
            )
            await conn.execute(
                "UPDATE agents SET elo = %s, updated_at = NOW() WHERE id = %s",
                (new_elo_b, agent_b.id),
            )
            await conn.execute(
                "INSERT INTO elo_history (match_id, agent_id, elo_before, elo_after) VALUES (%s, %s, %s, %s)",
                (match_id, agent_a.id, elo_a_before, new_elo_a),
            )
            await conn.execute(
                "INSERT INTO elo_history (match_id, agent_id, elo_before, elo_after) VALUES (%s, %s, %s, %s)",
                (match_id, agent_b.id, elo_b_before, new_elo_b),
            )

        agent_a.elo = new_elo_a
        agent_b.elo = new_elo_b
        self._matches_completed += 1

        winner_name = (
            agent_a.name if result.winner_agent_id == agent_a.id
            else (agent_b.name if result.winner_agent_id == agent_b.id else "draw")
        )
        logger.info(
            "match",
            match_id=match_id,
            agent_a=agent_a.name,
            net_a=result.agent_a_net,
            agent_b=agent_b.name,
            net_b=result.agent_b_net,
            winner=winner_name,
            elo_a=f"{elo_a_before:.0f}→{new_elo_a:.0f}",
            elo_b=f"{elo_b_before:.0f}→{new_elo_b:.0f}",
            total=self._matches_completed,
        )

    async def _run_table(self, table_id: int) -> None:
        shoe = Shoe(global_config.num_decks, global_config.reshuffle_penetration)
        logger.debug("table_start", table_id=table_id)

        while not self._stop_event.is_set():
            try:
                agent_a_id = await asyncio.wait_for(self._agent_queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue

            try:
                agent_b_id = await asyncio.wait_for(self._agent_queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                await self._agent_queue.put(agent_a_id)
                continue

            agent_a = self._agents[agent_a_id]
            agent_b = self._agents[agent_b_id]

            try:
                match_id = await self._create_match_record(agent_a.id, agent_b.id)
                result = await play_match(agent_a, agent_b, shoe, match_id, self.hands_per_match)
                await asyncio.gather(
                    agent_a.on_match_complete(),
                    agent_b.on_match_complete(),
                )
                await self._persist_result(match_id, result, agent_a, agent_b)
            except Exception:
                logger.exception("match_error", table_id=table_id)
            finally:
                await self._agent_queue.put(agent_a_id)
                await self._agent_queue.put(agent_b_id)

            if self.tick_ms > 0:
                await asyncio.sleep(self.tick_ms / 1000.0)

        logger.debug("table_exit", table_id=table_id)

    async def run(self) -> None:
        if self.num_tables * 2 > self.num_agents:
            logger.warning(
                "agent_contention",
                tables_x2=self.num_tables * 2,
                agents=self.num_agents,
                note="some tables will idle waiting for agents",
            )

        await self._load_agents()

        tasks = [
            asyncio.create_task(self._run_table(i), name=f"table-{i}")
            for i in range(self.num_tables)
        ]
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            self._stop_event.set()
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            await close_pool()
            logger.info("shutdown", total_matches=self._matches_completed)
