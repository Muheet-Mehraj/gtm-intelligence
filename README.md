# GTM Intelligence

> Multi-agent outbound intelligence engine. Takes a natural language ICP query and returns enriched, scored target accounts with personalized GTM strategy — through iterative self-correction, not single-pass generation.

---

## 🌐 Live Demo

| Component | Production URL |
|---|---|
| **Web UI & Backend API** | https://gtm-intelligence.onrender.com |
| **WebSocket Stream** | wss://gtm-intelligence.onrender.com/ws/run |

> ⚠️ **Cold start:** The application is hosted on Render's free tier as a unified service. The container may take **30–50 seconds to wake up** on the first request. If the webpage or streaming socket connection times out initially, please refresh after a few moments.

---  

## Why this system

Most GTM tooling produces static outputs: run a query, get a list, move on. Real GTM teams don't work that way — they validate, refine, and adapt based on feedback before acting.

This system is designed to mirror that workflow. It combines data retrieval, ICP scoring, and strategy generation inside a critic-driven feedback loop that iteratively improves its own outputs. If results are weak, misaligned, or hallucinated, the system catches it and re-plans — without human intervention.

The result is a pipeline that behaves less like a prompt chain and more like a junior analyst that checks its own work.

---

## Example

**Input**
```json
{ "query": "Find AI companies hiring aggressively" }

```

**Output (single result)**

```json
{
  "company": "ScaleAI",
  "signals": ["growth_funding", "hiring_aggressively", "high_intent"],
  "open_roles": ["Account Executive", "SDR", "RevOps Manager", "VP Sales"],
  "apollo_intent_score": 0.91,
  "growth_trajectory": "late hypergrowth",
  "icp_score": 1.0,
  "why_this_result": "Series E + rapid SDR hiring + high outbound intent",
  "recommended_angle": "Help scale outbound efficiency before headcount growth outpaces pipeline"
}

```

**Reasoning trace**

```
planner: strategy=signal_driven, industry=AI, region=global
retrieval: 8 candidate accounts found
enrichment: ranked 8 records — top: ScaleAI (1.00) → bottom: DataRobot (0.74)
critic: PASS — relevance OK, signals present, no hallucinations
pipeline complete — confidence: 0.87, retries: 0

```

---

## Architecture
![GTM Intelligence Architecture](./docs/architecture.png)
---

## MCP Integration

The retrieval agent connects to real data sources via the **Model Context Protocol (MCP)**:

| MCP Server | What it does |
| --- | --- |
| Gmail MCP | Searches inbox for emails mentioning target companies or industry keywords — extracts buying signals, hiring mentions, and funding references |
| Google Drive MCP | Scans documents (CRM exports, prospect lists, research docs, meeting notes) for company intel and sales targets |

Real records from MCP are merged with the mock/Explorium dataset and deduplicated by company name. Each MCP-sourced record carries a `data_source` field (`"gmail"` or `"gdrive"`) and is passed through the same enrichment, ICP scoring, and GTM strategy pipeline as all other records.

MCP failures are isolated — if Gmail or Drive is unavailable, the pipeline continues with mock data and logs the skip reason in the reasoning trace. This ensures MCP never crashes the pipeline.

```
tools/mcp_retrieval.py   ← MCP tool (Gmail + Drive)
agents/retrieval.py      ← merges MCP results with mock data

```

---

## Design Decisions

**Critic-driven retry loop over single-pass output**
Most pipelines trust their own output. This system doesn't. The Critic agent validates results before they reach the user — checking for hallucinations, region/industry mismatches, missing signals, and low relevance. On failure, it generates structured feedback (not just a flag) that the Planner uses to re-plan. This makes the system self-correcting without manual intervention.

**Heuristic scoring over hardcoded ranking**
Retrieval and enrichment use weighted multi-factor scoring — signal weights, employee bands, funding stage, intent scores — rather than fixed ordering. This means results are ranked by genuine ICP fit, not position in a database.

**Soft matching and fallback hierarchy**
Strict filters can over-constrain queries and return nothing useful. The retrieval layer degrades gracefully: exact match → soft industry/region match → diverse sample fallback. This prevents empty results from propagating through the pipeline.

**Simulated real-world data imperfections**
The system is built to handle missing fields, schema inconsistencies, and partial API failures — not just clean inputs. Enrichment exceptions skip the affected record and continue; GTM failures surface an error without crashing the run. This reflects how production data actually behaves.

**MCP as an additive layer, not a dependency**
The MCP retrieval tool augments results without blocking the pipeline. If no matching emails or documents are found, the system proceeds normally. This makes MCP a genuine signal amplifier rather than a fragile integration point.

**Retry cap at 3 cycles**
Unlimited retries would mask bad queries and inflate latency. Three cycles is enough to recover from retrieval misses and soft failures while forcing the system to surface a hard stop (`FAIL`) when the query is genuinely unanswerable.

---

## Handling Ambiguity

Vague or incomplete queries are a real input condition, not an edge case. The system handles them through three mechanisms:

* **Soft matching in retrieval** — when strict filters return too few candidates, the retrieval layer expands to broader keyword and region matching before falling back to a diverse sample
* **Filter relaxation on retry** — if the Critic rejects results as too narrow or misaligned, the Planner can widen region scope, relax industry constraints, or shift entity type on the next pass
* **Confidence signalling** — every pipeline run produces a `confidence` score (0.0–1.0) so downstream consumers know how much to trust the output

---

## Key Features

### Multi-Agent Orchestration

Five specialized agents with clear separation of concerns:

* **Planner** — converts natural language query into a structured execution plan (`entity_type`, `filters`, `tasks`, `strategy`, `confidence`)
* **Retrieval** — fetches and scores candidate companies using industry + region + keyword matching with soft fallback; merges real signals from Gmail + Drive via MCP
* **Enrichment** — computes ICP scores, buying signals, insights, and `why_this_result` explanations per account
* **Critic** — validates results for relevance, hallucinations, region/industry mismatch, quality, and signal presence; generates structured feedback for replanning
* **GTM Strategy** — generates personalized email hooks, multi-persona messaging, and competitive positioning

### Critic Feedback Loop

The Critic is not just a validator — it is a feedback engine. It returns `PASS | RETRY | FAIL` with a structured reason. On `RETRY`, that reason is stored in `state.memory["critic_feedback"]` and passed directly to the Planner, which uses it to adjust region, industry, or search scope before re-running the full pipeline. The full reasoning trace is preserved across all retry cycles, giving complete visibility into how the system corrected itself.

### Memory System

* **SessionMemory** — TTL-based exact query cache (5 min). Repeat queries return instantly without re-running the pipeline.
* **VectorStore** — keyword-similarity store of past query→result pairs. Similar future queries are augmented with relevant past records and signals, improving retrieval quality over time.

### ICP Scoring Engine

Multi-factor scoring in `enrichment.py`:

* Signal weights (`growth_funding`, `mid_market_growth`, `enterprise_scale`, `early_stage_team`, `hiring_aggressively`, `churn_risk`, `late_stage`)
* Employee band scoring
* Funding stage scoring
* Apollo intent score boost
* Explorium GTM fit boost
* Churn risk adjustment

### Buying Signal Detection

Signals detected per company: `growth_funding`, `mid_market_growth`, `enterprise_scale`, `early_stage_team`, `hiring_aggressively`, `churn_risk`, `late_stage`.

### Multi-Persona Targeting

GTM Strategy agent generates tailored messaging for VP Sales, CEO, and CTO — each with persona-specific pain points, value props, hooks, and CTAs.

### Competitive Intelligence

Per-company competitive stack inference and positioning strategy based on industry and detected signals.

### Real-time Streaming via WebSocket

The frontend connects to `/ws/run` and receives live `agent_update` events as each pipeline step completes — showing agent status, retry indicators, and confidence updates in real time.

---

## Failure Handling

The system is designed to degrade gracefully under real-world conditions — partial data, API failures, and over-constrained queries are all handled explicitly rather than crashing the run.

| Failure Mode | Response |
| --- | --- |
| Empty retrieval | Soft fallback → industry/region soft match → diverse sample |
| MCP unavailable | Log and skip — pipeline continues with mock data |
| Critic RETRY | Planner re-plans with structured feedback; up to 3 attempts |
| Critic FAIL | Hard stop, return errors |
| Enrichment exception | Skip record, continue pipeline |
| GTM exception | Return empty strategy, surface error |
| Critic crash | Default to PASS, log warning |

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| Backend & Server | FastAPI + Python + Uvicorn |
| WebSocket | FastAPI WebSocket |
| Rate Limiting | slowapi |
| MCP Integration | Anthropic MCP client — Gmail + Google Drive |
| Frontend | React + TypeScript + Vite |
| Memory | In-memory TTL cache + keyword vector store |
| Observability | Structured logging + reasoning trace + span tracer |

---

## Project Structure

```
backend/
├── agents/
│   ├── planner.py        # query → structured plan
│   ├── retrieval.py      # plan → data + MCP merge
│   ├── enrichment.py     # signals, ICP scoring, insights
│   ├── critic.py         # validation + retry logic
│   └── gtm_strategy.py   # hooks, emails, personas, competitive
├── orchestrator/
│   ├── runner.py         # execution loop + retry handling
│   └── state.py          # shared AgentState dataclass
├── memory/
│   ├── short_term.py     # TTL session cache
│   └── vector_store.py   # keyword similarity store
├── tools/
│   ├── mcp_retrieval.py  # Gmail + Drive via MCP
│   ├── explorium.py      # Explorium mock
│   ├── apollo.py         # Apollo mock
│   └── scoring.py        # ICP scoring engine
├── api/
│   ├── main.py           # FastAPI app (Mounts static frontend/dist + WebSocket route)
│   ├── routes.py         # POST /run
│   └── websocket.py      # streaming agent updates
└── observability/
    ├── logger.py
    └── tracer.py

frontend/
├── src/
│   └── App.tsx           # React UI with agent timeline
└── vite.config.js        # Bundled configuration with local proxy loopback

```

---

## Running Locally

```bash
# 1. Start Backend Server (run from project root)
source venv/Scripts/activate        # Windows venv activation
python -m uvicorn backend.api.main:app --reload --port 8000

# 2. Launch Development Frontend (Separate terminal)
cd frontend
npm install
npm run dev

```

* Backend / API routes handle connections on `http://localhost:8000`
* Frontend dev server runs on `http://localhost:5173` (Proxies `/ws` entries locally to port 8000)

---

## Deployment

### Render Configuration (Single Web Service)

The production infrastructure is packaged inside a single web service instance to prevent multi-domain CORS complications and eliminate separate platform dependencies.

* **Platform:** Render (Web Service)
* **Environment / Runtime:** Python 3
* **Root Directory:** *(Leave Blank / Repo Root)*
* **Build Command:**
```bash
cd frontend && npm install && npm run build && cd .. && pip install -r backend/requirements.txt

```


* **Start Command:**
```bash
python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000

```



---

## Current Limitations

* Apollo and Explorium data sources are mocked; real API keys would be drop-in replacements
* MCP retrieval quality depends on available Gmail/Drive context in the connected account
* Agent steps run sequentially — async parallelization is a planned improvement
* Vector memory is in-process only and resets on server restart (pgvector migration planned)

---

## API

### POST `/run`

Rate limited: 20 requests/minute

```json
{ "query": "Find high-growth AI SaaS companies in the US" }

```

### WebSocket `/ws/run`

Send: `{ "query": "..." }`

Receive: stream of `agent_update` events + final `result`

```json
{ "type": "agent_update", "step": "planner", "status": "done", "detail": "..." }
{ "type": "agent_update", "step": "critic",  "status": "retry", "detail": "..." }
{ "type": "result", "data": { "plan": {}, "results": [], "gtm_strategy": {}, "confidence": 0.87 } }

```

---

## Observability

Every pipeline run produces a complete audit trail:

* `reasoning_trace` — human-readable log of every agent decision
* `spans` — structured tracer events per agent
* `errors` — accumulated error list
* `retry_count` — number of critic-triggered replanning cycles
* `confidence` — final pipeline confidence score (0.0–1.0)

## Offline evaluation

From the repository root with Python 3.11:

```sh
python -m pip install -r backend/requirements.txt pytest==8.3.5
python -m pytest -q tests
python -m evaluation.benchmark
```

The [frozen fixture](evaluation/companies.csv) contains 20 selected rows from
[datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies/blob/main/data/constituents.csv)
(source CSV blob `a0c50c9cf956e999dd69ac810e25e435ccdfa9e9`). Headquarters and industries describe that snapshot.
The [40 authored queries](evaluation/queries.json) each identify one ticker in this subset.
No employee counts, funding, or buying signals are supplied. An empty expected signal
list means no evidence in this source, not that the company has no buying intent.

The benchmark runs the retrieval agent's keyword ranking with supplied query terms,
without the planner, random noise, MCP, or live APIs. Precision@1 equals recall@1
because each query has one target. The fallback critic sees the correct record
and the first different ticker separately. Relevance labels judge identity only.
The critic also requires funding, headcount and signals, so it can reject every
relevant record in this sparse fixture. These cases do not measure Groq performance.

The **Backend checks** job writes measured rates and misses to its job summary.
No verified Python run was available when this fixture was added.
This small lookup test does not assess semantic generalization, positive signal
recall or unsupported claims in generated prose. Production retrieval still uses
the demo dataset and optional MCP results.
