from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from blackjack_arena.db import close_pool, get_pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    yield
    await close_pool()


app = FastAPI(lifespan=lifespan)


@app.get("/api/elo-history")
async def api_elo_history():
    pool = await get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT
                a.id,
                a.name,
                a.type,
                e.elo_after,
                ROW_NUMBER() OVER (PARTITION BY e.agent_id ORDER BY e.id) AS match_num
            FROM elo_history e
            JOIN agents a ON a.id = e.agent_id
            ORDER BY a.id, e.id
            """
        )
        rows = await cur.fetchall()

    agents: dict[int, dict] = {}
    for agent_id, name, atype, elo_after, match_num in rows:
        if agent_id not in agents:
            agents[agent_id] = {
                "id": agent_id,
                "name": name,
                "type": atype,
                "data": [{"x": 0, "y": 1200.0}],
            }
        agents[agent_id]["data"].append({"x": int(match_num), "y": round(float(elo_after), 1)})

    return JSONResponse({"agents": list(agents.values())})


@app.get("/api/leaderboard")
async def api_leaderboard():
    pool = await get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            WITH match_counts AS (
                SELECT agent_id, COUNT(*) AS cnt
                FROM elo_history
                GROUP BY agent_id
            ),
            win_counts AS (
                SELECT winner_agent_id AS agent_id, COUNT(*) AS cnt
                FROM matches
                WHERE winner_agent_id IS NOT NULL AND finished_at IS NOT NULL
                GROUP BY winner_agent_id
            )
            SELECT
                a.id,
                a.name,
                a.type,
                a.elo,
                COALESCE(mc.cnt, 0) AS matches,
                COALESCE(wc.cnt, 0) AS wins
            FROM agents a
            LEFT JOIN match_counts mc ON mc.agent_id = a.id
            LEFT JOIN win_counts   wc ON wc.agent_id = a.id
            ORDER BY a.elo DESC
            """
        )
        rows = await cur.fetchall()

    return JSONResponse({
        "agents": [
            {
                "id": r[0],
                "name": r[1],
                "type": r[2],
                "elo": round(float(r[3]), 1),
                "matches": int(r[4]),
                "wins": int(r[5]),
            }
            for r in rows
        ]
    })


@app.get("/", response_class=HTMLResponse)
async def index():
    return _HTML


_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Blackjack Arena</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#0d0f18;--surface:#141720;--surface2:#1c2030;
  --border:#252a3d;--text:#dde3f0;--muted:#6b748a;
  --random:#f59e0b;--basic:#38bdf8;--rl:#34d399;
}
body{background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,sans-serif;min-height:100vh}

header{
  display:flex;align-items:center;justify-content:space-between;
  padding:1rem 2rem;border-bottom:1px solid var(--border);
}
.logo{display:flex;align-items:center;gap:.6rem;font-weight:700;font-size:1.1rem;letter-spacing:.04em}
.logo svg{opacity:.85}
.meta{font-size:.72rem;color:var(--muted);text-align:right;line-height:1.7}
.dot{display:inline-block;width:6px;height:6px;border-radius:50%;background:#34d399;margin-right:.35rem;animation:pulse 2s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}

main{max-width:1440px;margin:0 auto;padding:1.5rem 2rem;display:grid;gap:1.25rem}

.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:.75rem}
.stat-card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:.9rem 1.1rem}
.stat-card .label{font-size:.65rem;font-weight:600;text-transform:uppercase;letter-spacing:.1em;color:var(--muted);margin-bottom:.3rem}
.stat-card .value{font-size:1.5rem;font-weight:700;font-variant-numeric:tabular-nums}
.stat-card .sub{font-size:.72rem;color:var(--muted);margin-top:.2rem}

.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:1.25rem}
.card-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;flex-wrap:wrap;gap:.5rem}
.card-title{font-size:.7rem;font-weight:700;text-transform:uppercase;letter-spacing:.12em;color:var(--muted)}

.filters{display:flex;gap:.5rem;flex-wrap:wrap}
.pill{padding:.28rem .8rem;border-radius:999px;border:1px solid var(--border);background:transparent;color:var(--muted);font-size:.75rem;font-weight:600;cursor:pointer;transition:all .15s}
.pill:hover{border-color:var(--text);color:var(--text)}
.pill.on-random{background:rgba(245,158,11,.12);border-color:var(--random);color:var(--random)}
.pill.on-basic {background:rgba(56,189,248,.12);border-color:var(--basic);color:var(--basic)}
.pill.on-rl    {background:rgba(52,211,153,.12);border-color:var(--rl);color:var(--rl)}

.chart-wrap{position:relative;height:400px;margin-top:.75rem}

.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:.83rem}

th{
  font-size:.65rem;font-weight:700;text-transform:uppercase;letter-spacing:.1em;
  color:var(--muted);text-align:left;padding:.55rem .8rem;
  border-bottom:1px solid var(--border);white-space:nowrap;
}
th.r,td.r{text-align:right}
th[data-col]{
  cursor:pointer;user-select:none;
  transition:color .15s;
}
th[data-col]:hover{color:var(--text)}
th[data-col].active{color:var(--text)}
th[data-col] .sort-icon{
  display:inline-block;margin-left:.3em;opacity:0;font-style:normal;
  transition:opacity .15s;font-size:.75em;
}
th[data-col]:hover .sort-icon{opacity:.4}
th[data-col].active .sort-icon{opacity:1}

td{padding:.6rem .8rem;border-bottom:1px solid rgba(37,42,61,.7);white-space:nowrap}
tr:last-child td{border-bottom:none}
tr:hover td{background:rgba(255,255,255,.025)}

.rank{color:var(--muted);font-size:.78rem;font-weight:600;width:2rem}
.rank.gold  {color:#f59e0b}
.rank.silver{color:#94a3b8}
.rank.bronze{color:#b45309}

.badge{display:inline-block;padding:.12rem .5rem;border-radius:999px;font-size:.65rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em}
.badge-random{background:rgba(245,158,11,.12);color:var(--random)}
.badge-basic {background:rgba(56,189,248,.12);color:var(--basic)}
.badge-rl    {background:rgba(52,211,153,.12);color:var(--rl)}

.elo-val{font-weight:700;font-variant-numeric:tabular-nums}
.num{font-variant-numeric:tabular-nums;color:var(--muted)}
.pct{font-variant-numeric:tabular-nums}

.bar-wrap{display:flex;align-items:center;gap:.5rem;min-width:80px}
.bar-bg{flex:1;height:4px;background:var(--surface2);border-radius:2px;overflow:hidden}
.bar-fill{height:100%;border-radius:2px;transition:width .4s ease}
</style>
</head>
<body>

<header>
  <div class="logo">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>
    </svg>
    Blackjack Arena
  </div>
  <div class="meta">
    <span class="dot"></span>live &nbsp;·&nbsp; refreshes every 15 s<br>
    last update: <span id="ts">—</span>
  </div>
</header>

<main>
  <div class="stats">
    <div class="stat-card"><div class="label">Agents</div><div class="value" id="s-agents">—</div></div>
    <div class="stat-card"><div class="label">Matches played</div><div class="value" id="s-matches">—</div></div>
    <div class="stat-card"><div class="label">Top ELO</div><div class="value" id="s-top-elo">—</div><div class="sub" id="s-top-name">—</div></div>
    <div class="stat-card"><div class="label">Lowest ELO</div><div class="value" id="s-low-elo">—</div><div class="sub" id="s-low-name">—</div></div>
  </div>

  <div class="card">
    <div class="card-header">
      <span class="card-title">ELO over time</span>
      <div class="filters" id="filters">
        <button class="pill on-random" data-type="random">Random</button>
        <button class="pill on-basic"  data-type="basic">Basic Strategy</button>
        <button class="pill on-rl"     data-type="rl">RL Agents</button>
      </div>
    </div>
    <div class="chart-wrap"><canvas id="chart"></canvas></div>
  </div>

  <div class="card">
    <div class="card-header">
      <span class="card-title">Leaderboard</span>
      <span style="font-size:.7rem;color:var(--muted)">Click any column header to sort</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th class="r">#</th>
            <th data-col="name"    data-type="str"><span class="col-label">Agent</span><i class="sort-icon">↕</i></th>
            <th data-col="type"    data-type="str"><span class="col-label">Type</span><i class="sort-icon">↕</i></th>
            <th data-col="elo"     data-type="num" class="r active"><span class="col-label">ELO</span><i class="sort-icon">↓</i></th>
            <th data-col="matches" data-type="num" class="r"><span class="col-label">Matches</span><i class="sort-icon">↕</i></th>
            <th data-col="wins"    data-type="num" class="r"><span class="col-label">Wins</span><i class="sort-icon">↕</i></th>
            <th data-col="winPct"  data-type="num" class="r"><span class="col-label">Win %</span><i class="sort-icon">↕</i></th>
            <th style="min-width:120px">Win rate</th>
          </tr>
        </thead>
        <tbody id="tbody"></tbody>
      </table>
    </div>
  </div>
</main>

<script>
const TYPE_HUE = { random: 38, basic: 200, rl: 158 };

function typeColors(type, count) {
  const h = TYPE_HUE[type] ?? 270;
  return Array.from({ length: count }, (_, i) => {
    const l = count === 1 ? 62 : 48 + (i / Math.max(count - 1, 1)) * 22;
    return `hsl(${h},78%,${l}%)`;
  });
}

const CHART_OPTIONS = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'index', axis: 'x', intersect: false },
  scales: {
    x: {
      type: 'linear',
      title: { display: true, text: 'Match #', color: '#6b748a', font: { size: 11 } },
      grid: { color: 'rgba(37,42,61,.7)' },
      ticks: { color: '#6b748a', font: { size: 10 } },
    },
    y: {
      title: { display: true, text: 'ELO', color: '#6b748a', font: { size: 11 } },
      grid: { color: 'rgba(37,42,61,.7)' },
      ticks: { color: '#6b748a', font: { size: 10 } },
    },
  },
  plugins: {
    legend: { display: false },
    tooltip: {
      backgroundColor: '#1c2030',
      borderColor: '#252a3d',
      borderWidth: 1,
      titleColor: '#dde3f0',
      bodyColor: '#6b748a',
      padding: 10,
      callbacks: {
        title: items => `Match ${items[0].parsed.x}`,
        label: item => ` ${item.dataset.label}  ${item.parsed.y.toFixed(1)}`,
      },
    },
  },
};

let chart = null;
let activeTypes = new Set(['random', 'basic', 'rl']);
let historyData = null;

// ── sort state ──────────────────────────────────────────────
let sortCol = 'elo';
let sortDir = -1;   // -1 = descending, 1 = ascending
let tableData = [];

function applySort() {
  tableData.sort((a, b) => {
    const av = a[sortCol], bv = b[sortCol];
    if (typeof av === 'string') return sortDir * av.localeCompare(bv);
    return sortDir * (av - bv);
  });
}

function updateSortHeaders() {
  document.querySelectorAll('th[data-col]').forEach(th => {
    const icon = th.querySelector('.sort-icon');
    if (th.dataset.col === sortCol) {
      th.classList.add('active');
      icon.textContent = sortDir === -1 ? '↓' : '↑';
    } else {
      th.classList.remove('active');
      icon.textContent = '↕';
    }
  });
}

document.querySelectorAll('th[data-col]').forEach(th => {
  th.addEventListener('click', () => {
    const col = th.dataset.col;
    if (sortCol === col) {
      sortDir *= -1;
    } else {
      sortCol = col;
      sortDir = th.dataset.type === 'str' ? 1 : -1;
    }
    applySort();
    renderTable();
    updateSortHeaders();
  });
});

// ── chart ────────────────────────────────────────────────────
function buildDatasets(agents) {
  const byType = {};
  agents.forEach(a => { (byType[a.type] = byType[a.type] || []).push(a); });
  const datasets = [];
  for (const [type, group] of Object.entries(byType)) {
    const colors = typeColors(type, group.length);
    group.forEach((agent, i) => {
      datasets.push({
        label: agent.name,
        data: agent.data,
        borderColor: colors[i],
        backgroundColor: colors[i].replace('hsl', 'hsla').replace(')', ',0.08)'),
        borderWidth: 1.5,
        borderDash: type === 'random' ? [5, 3] : [],
        pointRadius: 0,
        pointHitRadius: 10,
        tension: 0.25,
        hidden: !activeTypes.has(type),
        _type: type,
        parsing: false,
      });
    });
  }
  return datasets;
}

async function refreshChart() {
  const res = await fetch('/api/elo-history');
  historyData = await res.json();
  const datasets = buildDatasets(historyData.agents);
  if (!chart) {
    chart = new Chart(
      document.getElementById('chart').getContext('2d'),
      { type: 'line', data: { datasets }, options: CHART_OPTIONS }
    );
  } else {
    chart.data.datasets = datasets;
    chart.update('none');
  }
}

// ── leaderboard ──────────────────────────────────────────────
function renderTable() {
  const maxWinPct = Math.max(...tableData.map(a => a.winPct), 0.001);
  const color = t => ({ random: '#f59e0b', basic: '#38bdf8', rl: '#34d399' })[t] || '#a78bfa';
  const rankCls = i => ['gold','silver','bronze'][i] ?? '';

  document.getElementById('tbody').innerHTML = tableData.map((a, i) => {
    const pctStr = a.matches > 0 ? a.winPct.toFixed(1) + '%' : '—';
    const barW   = a.matches > 0 ? (a.winPct / maxWinPct * 100).toFixed(1) : 0;
    return `<tr>
      <td class="r rank ${rankCls(i)}">${i + 1}</td>
      <td><strong>${a.name}</strong></td>
      <td><span class="badge badge-${a.type}">${a.type}</span></td>
      <td class="r elo-val">${a.elo.toFixed(1)}</td>
      <td class="r num">${a.matches}</td>
      <td class="r num">${a.wins}</td>
      <td class="r pct">${pctStr}</td>
      <td>
        <div class="bar-wrap">
          <div class="bar-bg"><div class="bar-fill" style="width:${barW}%;background:${color(a.type)}"></div></div>
          <span style="font-size:.72rem;color:var(--muted);min-width:3rem">${pctStr}</span>
        </div>
      </td>
    </tr>`;
  }).join('');
}

async function refreshLeaderboard() {
  const res = await fetch('/api/leaderboard');
  const data = await res.json();
  const agents = data.agents;
  if (!agents.length) return;

  tableData = agents.map(a => ({
    ...a,
    winPct: a.matches > 0 ? a.wins / a.matches * 100 : 0,
  }));
  applySort();

  const byElo = [...agents].sort((a, b) => b.elo - a.elo);
  document.getElementById('s-agents').textContent  = agents.length;
  document.getElementById('s-matches').textContent = (agents.reduce((s, a) => s + a.matches, 0) / 2) | 0;
  document.getElementById('s-top-elo').textContent  = byElo[0].elo.toFixed(1);
  document.getElementById('s-top-name').textContent = byElo[0].name;
  const last = byElo[byElo.length - 1];
  document.getElementById('s-low-elo').textContent  = last.elo.toFixed(1);
  document.getElementById('s-low-name').textContent = last.name;

  renderTable();
}

document.getElementById('filters').addEventListener('click', e => {
  const btn = e.target.closest('[data-type]');
  if (!btn) return;
  const t = btn.dataset.type;
  if (activeTypes.has(t)) { activeTypes.delete(t); btn.className = 'pill'; }
  else                     { activeTypes.add(t);    btn.className = `pill on-${t}`; }
  if (chart) {
    chart.data.datasets.forEach(ds => { ds.hidden = !activeTypes.has(ds._type); });
    chart.update('none');
  }
});

async function refresh() {
  await Promise.all([refreshChart(), refreshLeaderboard()]);
  document.getElementById('ts').textContent = new Date().toLocaleTimeString();
}

refresh();
setInterval(refresh, 15000);
</script>
</body>
</html>"""
