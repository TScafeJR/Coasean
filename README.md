# Autonomous Blackjack Arena

A multi-agent blackjack simulation: 15–25 autonomous agents compete in concurrent matches, with ELO ratings and tabular Q-learning persisted to Postgres + pgvector.

---

## Defaults

| Parameter | Default | Notes |
|---|---|---|
| Agents | 20 | Configurable 15–25 |
| Tables | 8 | Concurrent matches |
| Hands per match | 25 | Per match |
| Decks in shoe | 6 | Standard |
| Reshuffle penetration | 75% | Reshuffle when 75% dealt |
| Starting ELO | 1200 | Elo K-factor = 32 |
| RL ε (epsilon) | 0.15 | Decays to 0.01 |
| RL α (alpha) | 0.1 | Learning rate |
| RL γ (gamma) | 0.95 | Discount factor |
| Memory k | 5 | Nearest-neighbor memories used as bias |

---

## State Representation (RL Agent)

- `player_total` — exact hand value (4–21)
- `dealer_upcard` — visible dealer card value (2–11)
- `is_soft` — 1 if player holds a soft ace counting as 11, else 0

State key (Q-table): `"{player_total}_{dealer_upcard}_{is_soft}"`, e.g. `"17_7_0"`.

Memory vector (pgvector): `[player_total, dealer_upcard, is_soft_as_int]` — 3 floats stored in an HNSW index.

When Q-values are missing for a state, the agent queries the k nearest memories and uses per-action average reward as a bias to choose an action.

---

## Setup

```bash
# 1. Clone and enter directory
cd blackjack-arena

# 2. Create virtual environment
python3.11 -m venv .venv
source .venv/bin/activate

# 3. Install package and dependencies
pip install -e .

# 4. Configure environment
cp .env.example .env
# Edit .env and set DATABASE_URL
```

---

## Commands

```bash
# Apply database schema (idempotent)
python -m blackjack_arena.cli apply-schema

# Seed agents (20 total: 5 random, 5 basic strategy, 10 RL)
python -m blackjack_arena.cli seed --agents 20 --mix "random=5,basic=5,rl=10"

# Run the arena (runs until Ctrl+C)
python -m blackjack_arena.cli run --agents 20 --tables 8 --hands-per-match 25 --tick-ms 0
```

---

## Changing Agent Count and Concurrency

```bash
# 25 agents, 10 concurrent tables
python -m blackjack_arena.cli seed --agents 25 --mix "random=5,basic=10,rl=10"
python -m blackjack_arena.cli run --agents 25 --tables 10 --hands-per-match 50

# Slower simulation (100ms between matches per table)
python -m blackjack_arena.cli run --agents 20 --tables 6 --hands-per-match 25 --tick-ms 100
```

> **Constraint**: `tables * 2 <= agents` for all tables to be active simultaneously. If tables × 2 > agents, some tables will idle while waiting for agents to finish other matches. This is not a bug — just a throughput consideration.

---
