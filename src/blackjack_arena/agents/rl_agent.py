import logging
import random
from dataclasses import dataclass, field

from blackjack_arena.agents.base import AgentRecord, BaseAgent
from blackjack_arena.config import config
from blackjack_arena.db import get_pool
from blackjack_arena.engine import Card, HandResult, hand_value

logger = logging.getLogger(__name__)

ACTIONS = ["hit", "stand"]


def _state_key(player_total: int, dealer_upcard: int, is_soft: bool) -> str:
    return f"{player_total}_{dealer_upcard}_{1 if is_soft else 0}"


def _vec_str(state_vec: list[float]) -> str:
    return "[" + ",".join(str(x) for x in state_vec) + "]"


@dataclass
class _QWrite:
    state_key: str
    action: str
    q_value: float


@dataclass
class _MemWrite:
    vec_str: str
    action: str
    reward: int


class RLAgent(BaseAgent):
    """Tabular Q-learning agent with pgvector memory bias for unexplored states.

    State: (player_total, dealer_upcard, is_soft_as_int) — 3-dimensional vector.
    Actions: hit, stand.
    Q-update: backward TD(0) pass over the hand trajectory after each hand.
    DB writes are buffered during the match and flushed once per match to keep
    all tables scheduling agents at a comparable rate.
    """

    def __init__(self, record: AgentRecord) -> None:
        super().__init__(record)
        self._q: dict[str, dict[str, float]] = {}
        self._epsilon: float = config.rl_epsilon
        self._trajectory: list[tuple[str, str, list[float]]] = []
        self._pending_q: list[_QWrite] = []
        self._pending_mem: list[_MemWrite] = []

    async def initialize(self) -> None:
        pool = await get_pool()
        async with pool.connection() as conn:
            cur = await conn.execute(
                "SELECT state_key, action, q_value FROM q_values WHERE agent_id = %s",
                (self.id,),
            )
            rows = await cur.fetchall()
        for state_key, action, q_value in rows:
            if state_key not in self._q:
                self._q[state_key] = {a: 0.0 for a in ACTIONS}
            self._q[state_key][action] = q_value
        logger.debug("Agent %s loaded %d Q-entries from DB", self.name, len(rows))

    def start_hand(self) -> None:
        self._trajectory = []

    async def _memory_bias(self, state_vec: list[float]) -> dict[str, float]:
        """Query top-k nearest memories; return per-action average reward."""
        bias: dict[str, float] = {a: 0.0 for a in ACTIONS}
        try:
            pool = await get_pool()
            async with pool.connection() as conn:
                cur = await conn.execute(
                    """
                    SELECT action, reward
                    FROM memories
                    WHERE agent_id = %s
                    ORDER BY state_vector <-> %s::vector
                    LIMIT %s
                    """,
                    (self.id, _vec_str(state_vec), config.rl_memory_k),
                )
                rows = await cur.fetchall()
            totals: dict[str, float] = {a: 0.0 for a in ACTIONS}
            counts: dict[str, int] = {a: 0 for a in ACTIONS}
            for action, reward in rows:
                if action in totals:
                    totals[action] += reward
                    counts[action] += 1
            for a in ACTIONS:
                if counts[a] > 0:
                    bias[a] = totals[a] / counts[a]
        except Exception:
            logger.exception("Agent %s memory bias query failed", self.name)
        return bias

    async def decide(self, player_cards: list[Card], dealer_upcard: Card) -> str:
        total, is_soft = hand_value(player_cards)
        sk = _state_key(total, dealer_upcard.value(), is_soft)
        state_vec = [float(total), float(dealer_upcard.value()), float(1 if is_soft else 0)]

        if random.random() < self._epsilon:
            action = random.choice(ACTIONS)
        else:
            q_vals = self._q.get(sk)
            if q_vals:
                action = max(ACTIONS, key=lambda a: q_vals.get(a, 0.0))
            else:
                bias = await self._memory_bias(state_vec)
                action = max(ACTIONS, key=lambda a: bias[a])

        self._trajectory.append((sk, action, state_vec))
        return action

    async def on_hand_complete(self, result: HandResult) -> None:  # type: ignore[override]
        """Update in-memory Q-table and buffer writes — no DB I/O here."""
        if not isinstance(result, HandResult):
            return

        final_reward = float(result.reward)
        traj = self._trajectory
        n = len(traj)
        if n == 0:
            self._decay_epsilon()
            return

        for i in range(n - 1, -1, -1):
            sk, action, state_vec = traj[i]
            if sk not in self._q:
                self._q[sk] = {a: 0.0 for a in ACTIONS}

            if i == n - 1:
                target = final_reward
            else:
                next_sk = traj[i + 1][0]
                next_q_vals = self._q.get(next_sk, {a: 0.0 for a in ACTIONS})
                target = config.rl_gamma * max(next_q_vals.values())

            old_q = self._q[sk].get(action, 0.0)
            new_q = old_q + config.rl_alpha * (target - old_q)
            self._q[sk][action] = new_q

            self._pending_q.append(_QWrite(sk, action, new_q))
            self._pending_mem.append(_MemWrite(_vec_str(state_vec), action, int(final_reward)))

        self._trajectory = []
        self._decay_epsilon()

    async def on_match_complete(self) -> None:
        """Flush all buffered Q-value and memory writes in one DB transaction."""
        if not self._pending_q and not self._pending_mem:
            return
        try:
            pool = await get_pool()
            async with pool.connection() as conn:
                for w in self._pending_q:
                    await conn.execute(
                        """
                        INSERT INTO q_values (agent_id, state_key, action, q_value, updated_at)
                        VALUES (%s, %s, %s, %s, NOW())
                        ON CONFLICT (agent_id, state_key, action)
                        DO UPDATE SET q_value = EXCLUDED.q_value, updated_at = NOW()
                        """,
                        (self.id, w.state_key, w.action, w.q_value),
                    )
                for w in self._pending_mem:
                    await conn.execute(
                        """
                        INSERT INTO memories (agent_id, state_vector, action, reward, created_at)
                        VALUES (%s, %s::vector, %s, %s, NOW())
                        """,
                        (self.id, w.vec_str, w.action, w.reward),
                    )
        except Exception:
            logger.exception("Agent %s batch write failed", self.name)
        finally:
            self._pending_q.clear()
            self._pending_mem.clear()

    def _decay_epsilon(self) -> None:
        self._epsilon = max(config.rl_epsilon_min, self._epsilon * config.rl_epsilon_decay)
