CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS agents (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    type        TEXT NOT NULL,
    elo         DOUBLE PRECISION NOT NULL DEFAULT 1200,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS matches (
    id               SERIAL PRIMARY KEY,
    started_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at      TIMESTAMPTZ,
    agent_a_id       INT NOT NULL REFERENCES agents(id),
    agent_b_id       INT NOT NULL REFERENCES agents(id),
    agent_a_net      INT NOT NULL DEFAULT 0,
    agent_b_net      INT NOT NULL DEFAULT 0,
    winner_agent_id  INT REFERENCES agents(id)
);

CREATE TABLE IF NOT EXISTS hands (
    id            SERIAL PRIMARY KEY,
    match_id      INT NOT NULL REFERENCES matches(id),
    agent_id      INT NOT NULL REFERENCES agents(id),
    dealer_upcard INT NOT NULL,
    player_cards  JSONB NOT NULL,
    dealer_cards  JSONB NOT NULL,
    outcome       TEXT NOT NULL,
    reward        INT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS elo_history (
    id         SERIAL PRIMARY KEY,
    match_id   INT NOT NULL REFERENCES matches(id),
    agent_id   INT NOT NULL REFERENCES agents(id),
    elo_before DOUBLE PRECISION NOT NULL,
    elo_after  DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS memories (
    id           SERIAL PRIMARY KEY,
    agent_id     INT NOT NULL REFERENCES agents(id),
    state_vector vector(3) NOT NULL,
    action       TEXT NOT NULL,
    reward       INT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS memories_hnsw_idx
    ON memories USING hnsw (state_vector vector_l2_ops);

CREATE TABLE IF NOT EXISTS q_values (
    agent_id   INT NOT NULL REFERENCES agents(id),
    state_key  TEXT NOT NULL,
    action     TEXT NOT NULL,
    q_value    DOUBLE PRECISION NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (agent_id, state_key, action)
);
