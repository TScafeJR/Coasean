import random

from blackjack_arena.agents.base import AgentRecord, BaseAgent


class RandomAgent(BaseAgent):
    async def decide(self, player_cards: list, dealer_upcard: object) -> str:
        return random.choice(["hit", "stand"])
