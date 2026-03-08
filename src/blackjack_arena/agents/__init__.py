from blackjack_arena.agents.base import AgentRecord, BaseAgent
from blackjack_arena.agents.basic_strategy_agent import BasicStrategyAgent
from blackjack_arena.agents.random_agent import RandomAgent
from blackjack_arena.agents.rl_agent import RLAgent

__all__ = ["BaseAgent", "AgentRecord", "RandomAgent", "BasicStrategyAgent", "RLAgent", "create_agent"]


def create_agent(agent_id: int, name: str, agent_type: str, elo: float) -> BaseAgent:
    record = AgentRecord(id=agent_id, name=name, type=agent_type, elo=elo)
    match agent_type:
        case "random":
            return RandomAgent(record)
        case "basic":
            return BasicStrategyAgent(record)
        case "rl":
            return RLAgent(record)
        case _:
            raise ValueError(f"Unknown agent type: {agent_type!r}")
