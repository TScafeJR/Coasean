from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from blackjack_arena.agents.base import BaseAgent


class Outcome(str, Enum):
    WIN = "win"
    LOSS = "loss"
    PUSH = "push"


@dataclass(frozen=True)
class Card:
    suit: str
    rank: str

    def value(self) -> int:
        if self.rank in ("J", "Q", "K"):
            return 10
        if self.rank == "A":
            return 11
        return int(self.rank)

    def is_ace(self) -> bool:
        return self.rank == "A"

    def __str__(self) -> str:
        return f"{self.rank}{self.suit}"


class Shoe:
    SUITS = ["♠", "♥", "♦", "♣"]
    RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]

    def __init__(self, num_decks: int = 6, reshuffle_penetration: float = 0.75) -> None:
        self.num_decks = num_decks
        self.reshuffle_penetration = reshuffle_penetration
        self._build()

    def _build(self) -> None:
        self._cards: list[Card] = [
            Card(suit, rank)
            for _ in range(self.num_decks)
            for suit in self.SUITS
            for rank in self.RANKS
        ]
        random.shuffle(self._cards)
        self._total = len(self._cards)

    def draw(self) -> Card:
        remaining_fraction = len(self._cards) / self._total
        if remaining_fraction < (1.0 - self.reshuffle_penetration):
            self._build()
        return self._cards.pop()


def hand_value(cards: list[Card]) -> tuple[int, bool]:
    """Returns (total, is_soft) where is_soft=True when an Ace counts as 11."""
    total = sum(c.value() for c in cards)
    aces = sum(1 for c in cards if c.is_ace())
    while total > 21 and aces:
        total -= 10
        aces -= 1
    is_soft = aces > 0
    return total, is_soft


def is_blackjack(cards: list[Card]) -> bool:
    return len(cards) == 2 and hand_value(cards)[0] == 21


@dataclass
class HandResult:
    agent_id: int
    match_id: int
    dealer_upcard: int
    player_cards: list[str]
    dealer_cards: list[str]
    outcome: Outcome
    reward: int


@dataclass
class MatchResult:
    agent_a_id: int
    agent_b_id: int
    agent_a_net: int
    agent_b_net: int
    winner_agent_id: int | None
    hand_results: list[HandResult]
    started_at: datetime
    finished_at: datetime


async def play_hand(agent: BaseAgent, shoe: Shoe, match_id: int) -> HandResult:
    agent.start_hand()

    player_cards: list[Card] = [shoe.draw(), shoe.draw()]
    dealer_cards: list[Card] = [shoe.draw(), shoe.draw()]
    dealer_upcard = dealer_cards[0]

    player_bj = is_blackjack(player_cards)
    dealer_bj = is_blackjack(dealer_cards)

    if player_bj or dealer_bj:
        if player_bj and dealer_bj:
            outcome, reward = Outcome.PUSH, 0
        elif player_bj:
            outcome, reward = Outcome.WIN, 1
        else:
            outcome, reward = Outcome.LOSS, -1
    else:
        while True:
            total, _ = hand_value(player_cards)
            if total >= 21:
                break
            action = await agent.decide(player_cards, dealer_upcard)
            if action == "stand":
                break
            player_cards.append(shoe.draw())

        player_total, _ = hand_value(player_cards)

        if player_total > 21:
            outcome, reward = Outcome.LOSS, -1
        else:
            while True:
                dtotal, _ = hand_value(dealer_cards)
                if dtotal >= 17:
                    break
                dealer_cards.append(shoe.draw())

            dealer_total, _ = hand_value(dealer_cards)

            if dealer_total > 21 or player_total > dealer_total:
                outcome, reward = Outcome.WIN, 1
            elif player_total < dealer_total:
                outcome, reward = Outcome.LOSS, -1
            else:
                outcome, reward = Outcome.PUSH, 0

    result = HandResult(
        agent_id=agent.id,
        match_id=match_id,
        dealer_upcard=dealer_upcard.value(),
        player_cards=[str(c) for c in player_cards],
        dealer_cards=[str(c) for c in dealer_cards],
        outcome=outcome,
        reward=reward,
    )
    await agent.on_hand_complete(result)
    return result


async def play_match(
    agent_a: BaseAgent,
    agent_b: BaseAgent,
    shoe: Shoe,
    match_id: int,
    hands_per_match: int,
) -> MatchResult:
    started_at = datetime.now(tz=timezone.utc)
    hand_results: list[HandResult] = []
    agent_a_net = 0
    agent_b_net = 0

    for _ in range(hands_per_match):
        result_a = await play_hand(agent_a, shoe, match_id)
        result_b = await play_hand(agent_b, shoe, match_id)
        hand_results.extend([result_a, result_b])
        agent_a_net += result_a.reward
        agent_b_net += result_b.reward

    if agent_a_net > agent_b_net:
        winner_agent_id: int | None = agent_a.id
    elif agent_b_net > agent_a_net:
        winner_agent_id = agent_b.id
    else:
        winner_agent_id = None

    return MatchResult(
        agent_a_id=agent_a.id,
        agent_b_id=agent_b.id,
        agent_a_net=agent_a_net,
        agent_b_net=agent_b_net,
        winner_agent_id=winner_agent_id,
        hand_results=hand_results,
        started_at=started_at,
        finished_at=datetime.now(tz=timezone.utc),
    )
