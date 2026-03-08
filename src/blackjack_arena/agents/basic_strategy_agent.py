from blackjack_arena.agents.base import AgentRecord, BaseAgent
from blackjack_arena.engine import Card, hand_value


def _decide(player_total: int, is_soft: bool, dealer_upcard_val: int) -> str:
    if is_soft:
        if player_total >= 18:
            return "stand"
        return "hit"

    if player_total >= 17:
        return "stand"
    if player_total <= 11:
        return "hit"
    if player_total == 12:
        return "stand" if 4 <= dealer_upcard_val <= 6 else "hit"
    if 13 <= player_total <= 16:
        return "stand" if 2 <= dealer_upcard_val <= 6 else "hit"
    return "hit"


class BasicStrategyAgent(BaseAgent):
    async def decide(self, player_cards: list[Card], dealer_upcard: Card) -> str:
        total, is_soft = hand_value(player_cards)
        return _decide(total, is_soft, dealer_upcard.value())
