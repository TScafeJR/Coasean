## Monitoring Progress

```sql
-- Current ELO rankings
SELECT name, type, elo, updated_at
FROM agents
ORDER BY elo DESC;

-- ELO change over time for a specific agent
SELECT e.created_at, e.elo_before, e.elo_after, e.elo_after - e.elo_before AS delta
FROM elo_history e
WHERE e.agent_id = 1
ORDER BY e.created_at DESC
LIMIT 20;

-- Recent match outcomes
SELECT m.id, a.name AS agent_a, m.agent_a_net, b.name AS agent_b, m.agent_b_net,
       w.name AS winner, m.finished_at
FROM matches m
JOIN agents a ON a.id = m.agent_a_id
JOIN agents b ON b.id = m.agent_b_id
LEFT JOIN agents w ON w.id = m.winner_agent_id
ORDER BY m.finished_at DESC
LIMIT 10;

-- RL agent Q-value count (learning progress)
SELECT a.name, COUNT(*) AS q_entries
FROM q_values q
JOIN agents a ON a.id = q.agent_id
GROUP BY a.name
ORDER BY q_entries DESC;

-- RL agent memory count
SELECT a.name, COUNT(*) AS memories
FROM memories m
JOIN agents a ON a.id = m.agent_id
GROUP BY a.name
ORDER BY memories DESC;

-- Win rates by agent type
SELECT a.type,
       COUNT(*) FILTER (WHERE m.winner_agent_id = a.id) AS wins,
       COUNT(*) FILTER (WHERE m.winner_agent_id IS NULL) AS draws,
       COUNT(*) AS total_matches_played
FROM matches m
JOIN agents a ON a.id IN (m.agent_a_id, m.agent_b_id)
WHERE m.finished_at IS NOT NULL
GROUP BY a.type;
```

