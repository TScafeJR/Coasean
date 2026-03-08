from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from blackjack_arena.engine import Card, HandResult


@dataclass
class AgentRecord:
    id: int
    name: str
    type: str
    elo: float


class BaseAgent(ABC):
    def __init__(self, record: AgentRecord) -> None:
        self.record = record

    @property
    def id(self) -> int:
        return self.record.id

    @property
    def name(self) -> str:
        return self.record.name

    @property
    def elo(self) -> float:
        return self.record.elo

    @elo.setter
    def elo(self, value: float) -> None:
        self.record.elo = value

    def start_hand(self) -> None:
        """Called before each hand begins. Override to reset per-hand state."""

    async def initialize(self) -> None:
        """Called once before the arena starts. Override to load persisted state."""

    @abstractmethod
    async def decide(self, player_cards: list[Card], dealer_upcard: Card) -> str:
        """Return 'hit' or 'stand'."""

    async def on_hand_complete(self, result: HandResult) -> None:
        """Called after each hand resolves. Override for learning."""

    async def on_match_complete(self) -> None:
        """Called after all hands in a match finish. Override to flush batched writes."""
