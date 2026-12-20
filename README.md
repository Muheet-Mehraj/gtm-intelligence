# GTM Intelligence

**Public-company directory search with cited outreach questions**

Search 500 public companies by name, ticker, sector, sub-industry or headquarters. Each card explains why the company matched. Open it to inspect the evidence, see how a sample campaign scores the company and read a suggested question when outreach is approved.

[Live demo](https://gtm-intelligence.onrender.com) · [API docs](https://gtm-intelligence.onrender.com/docs) · [Local setup](#run-locally) · [Evaluation](#evaluation) · [Live Groq results](#live-groq-evaluation)

## Live demo

Render may take 30–50 seconds to wake up. The first search can take longer while the server prepares the index or waits for Groq. Try one of these searches.

| Query | What to look for |
|---|---|
| `Microsoft software` | Microsoft (MSFT) alone. The name match suppresses unrelated software companies. |
| `$MSFT` | A direct ticker lookup. |
| `Payment processing` | A sub-industry match across Block, Visa, Mastercard, Corpay and Fiserv. |
| `Seattle broadline` | Amazon matches both its headquarters and its retail classification. |
| `Alphabet` | A single issuer card even though the snapshot contains two share classes. |

These examples describe retrieval from the bundled snapshot. The reviewer can request a retry or withhold outreach.

### Reading a result

- **Relevance** is the default ordering. Sort by **Campaign fit (demo rubric)** or **Name** without rerunning the search.
- **Company cards** show industry, headquarters, segment, ticker, confidence and the fields that matched. Cards expand to fit wrapped text. Scroll the results panel to reach later companies on desktop or mobile. “None listed” means the snapshot has no headquarters value.
- **Evidence** shows the cited field, quote and ticker. **Fit** shows the six largest SHAP contributions by magnitude. **Trace** shows which steps ran. **Email** presents a suggested question when approved. The app sends no email.
- **Directory only** means the source supports a single match but the reviewer did not approve outreach. You can still inspect the record. If no verified match survives, try an exact ticker.

## Architecture

The React client streams progress from FastAPI. Both public routes call the same [runner](backend/orchestrator/runner.py). The public search uses a frozen snapshot and never queries a visitor’s inbox or files.

```mermaid
flowchart TD
    A["React client or API consumer"] --> B["FastAPI · POST /run or WS /ws/run"]
    B --> C{"SQLite cache hit?"}
    C -->|Yes| R["Return result"]
    C -->|No| P["Planner · Groq or rules"]
    C -->|No| S["Directory search · TF-IDF and FAISS"]
    D[("Public company CSV")] --> S
    P --> F["Apply region filter"]
    S --> F
    F --> E["Score accounts and verify citations"]
    E --> J{"Critic verdict"}
    J -->|PASS| O["Prepare outreach and cache eligible results"]
    J -->|First RETRY| T["Replan and use lexical search once"]
    T --> F
    J -->|FAIL or final RETRY| W["Withhold outreach"]
    W --> V["Return one fully matched record or no results"]
    O --> R
    V --> R
```

1. **Plan and search concurrently.** The planner suggests filters. Retrieval uses the original query, so a keyword rewrite cannot replace what the user typed.
2. **Filter and score.** The runner applies supported region filters and scores candidates concurrently. Relevance measures the match to the query. Campaign fit measures similarity to labeled accounts.
3. **Check the evidence.** [Pydantic schemas and deterministic checks](backend/grounding.py) verify the record, field, quote and template before review. Groq can plan and judge. Factual explanations and suggested questions come from templates.
4. **Review and respond.** A first `RETRY` allows one more attempt. If review does not pass, a single candidate can still appear when it matches the exact ticker or all analyzed query terms. The response omits the outreach angle and email in this case.

## Run locally

Use Python 3.11 and Node.js 22 to match CI. The default search requires no API key.

```sh
git clone https://github.com/Muheet-Mehraj/gtm-intelligence.git
cd gtm-intelligence
python -m venv venv
```

Activate the environment in PowerShell with `.\venv\Scripts\Activate.ps1` or in Bash with `source venv/bin/activate`. Start the backend from the repository root.

```sh
python -m pip install -r backend/requirements.txt pytest==8.3.5
python -m uvicorn backend.api.main:app --reload --port 8000
```

In a second terminal, start the development client from the repository root.

```sh
cd frontend
npm ci
npm run dev
```

Open [the client](http://localhost:5173) and [FastAPI docs](http://localhost:8000/docs). Vite proxies `/ws` to port 8000. If the page opens but search does not start, confirm that both processes are running and the WebSocket connection can reach the backend.

### Configuration and deployment

| Setting | Behavior |
|---|---|
| `GROQ_API_KEY` | Optional server secret. Enables sending queries and public record summaries to Groq. Without it, planning and review use local rules. |
| `GROQ_MODEL` | Optional model override. By default the server selects a [supported chat model](backend/agents/groq_model.py) advertised to the account. |
| `GTM_DATA_DIR` | Writable directory for the FAISS index, projection weights and SQLite cache. Defaults to `.gtm`. |
| `GTM_PRIVATE_MCP` | Disabled by default. Only the [local private CLI](#private-search-local-cli-only) reads this flag. |

For a single service, run `npm ci` and `npm run build` inside `frontend/` before starting FastAPI. The server checks for `frontend/dist` at startup. If the root URL shows a status object instead of the app, build the client and restart the server.

On Render, use the repository root, install the backend requirements and build the frontend. Start with `python -m uvicorn backend.api.main:app --host 0.0.0.0 --port $PORT`. Mount persistent storage at `GTM_DATA_DIR` to retain the cache and index across redeployments. Keep that directory private. Cached responses and logs can include query text.

## API

Send a nonblank query of up to 500 characters. Both transports use the same JSON request body.

```json
{"query": "Microsoft software"}
```

**HTTP** · `POST /run` returns one JSON response. The route limits requests to 20 per minute per remote address. Try it locally in PowerShell.

```powershell
$result = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/run' -ContentType 'application/json' -Body '{"query":"Microsoft software"}'
$result.results | Select-Object company, ticker, match_reasons, recommended_angle
```

**WebSocket** · Connect to `ws://localhost:8000/ws/run` locally or `wss://gtm-intelligence.onrender.com/ws/run` for the demo. Send the request once. Each `agent_update` carries a step, status, detail and data. The final `result` carries the response under `data`. An `error` event indicates that the request could not complete.

| Response fields | How to interpret them |
|---|---|
| `results[].match_reasons`, `results[].citations` | Matched terms and the source fields supporting each explanation. |
| `results[].icp_score`, `results[].shap_logit` | The API retains the original score key. The UI calls it campaign fit. |
| `critic_status`, `directory_only`, `gtm_strategy` | Check approval before using an outreach suggestion. A visible record alone does not imply approval. |
| `attempts`, `retry_count`, `reasoning_trace` | Candidate tickers, model usage, verdicts and processing steps. |
| `cache_hit`, `tokens`, `total_latency_s` | Per-request measurements. A cache hit can show only a retrieval event. Zero tokens can also mean a fallback. |

This excerpt shows the source for Microsoft’s classification. The quote supports the classification only.

```json
{
  "company": "Microsoft",
  "ticker": "MSFT",
  "why_this_result": "Microsoft is classified under Systems Software.",
  "citations": {
    "why_this_result": {
      "ticker": "MSFT",
      "field": "segment",
      "quote": "Systems Software"
    }
  }
}
```

## Data and evidence

Dataset license — [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies/blob/main/datapackage.json) credits [Wikipedia contributors](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies) and [SEC exchange data](https://www.sec.gov/files/company_tickers_exchange.json). The source snapshot and selected 20-row extract are distributed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

The [snapshot](backend/data/companies.csv) is a copy of [S&P 500 constituents](https://github.com/datasets/s-and-p-500-companies) from CSV blob `a0c50c9cf956e999dd69ac810e25e435ccdfa9e9`. It covers 503 listed securities across 500 distinct SEC issuer identifiers, including multiple share classes. It contains no headcount history, funding, hiring activity or intent. Headquarters describe locations, not sales territory. The sample does not represent all companies.

The public runner excludes private connectors, mock Apollo and Explorium attributes, and past users’ results from candidate generation. Legacy agents remain available for offline comparison. The **40% confidence** shown on a public card is a fixed placeholder for sparse data. It has no statistical calibration.

## Private search (local CLI only)

Set `GTM_PRIVATE_MCP=1` in a trusted local shell and run `python -m backend.private_search MSFT`. No HTTP or WebSocket route can enable this mode. Use separate read-only bearer tokens for dedicated HTTPS MCP servers. Keep credentials out of the repository and public deployment.

| Source | Environment settings | Required search tool | Result array |
|---|---|---|---|
| Gmail | `GTM_GMAIL_MCP_URL`, `GTM_GMAIL_TOKEN` | `search_gmail_messages` | `messages` |
| Drive | `GTM_DRIVE_MCP_URL`, `GTM_DRIVE_TOKEN` | `search_drive_files` | `files` |

Each server must support Streamable HTTP with a string `query` argument and return the array in structured content or JSON text. Other tool schemas require an adapter. The CLI sends only an unambiguous directory company name in a search expression. It prints up to five resource IDs per provider. No message bodies or private files enter prompts, logs, or the shared response cache. Tests simulate the protocol. Live provider access has not been verified.

## Search and scoring

### Retrieval and ranking

[The search index](backend/memory/vector_store.py) projects TF-IDF into 128-dimensional latent semantic analysis embeddings and uses FAISS inner product search on normalized vectors. Hybrid ranking uses 70% lexical and 30% semantic similarity. Exact tickers and company names take priority. An identified company in a longer query suppresses unrelated peers. Otherwise a record needs at least two thirds of the meaningful query terms and lexical cosine similarity of at least 0.12. Only the top listing per SEC issuer is retained, with no padding to five results. A retry uses lexical retrieval. The US filter checks headquarters against US states and Washington, DC. Explicit EU, UK and APAC filters currently return no rows. Industry terms contribute to ranking through the query text.

### Cache and persistence

The FAISS index and projection weights reload from `GTM_DATA_DIR` after restart. SQLite stores up to 500 successful responses for 15 minutes using a versioned query hash. Responses may contain query text. Ephemeral hosting loses this directory on redeploy. Restrict access to trusted processes. Logs include latency, cache status and reported LLM tokens.

### Campaign fit

[59 explicitly assigned campaign labels](backend/data/fit.csv) describe a hypothetical software, IT services and payments campaign. Thirty positive examples include application software and payment processors. The 29 negatives include consumer products, energy, banks and other sectors. Logistic regression uses binary sector and segment words. The score estimates fit to this rubric. It does not estimate conversion. Exact interventional linear SHAP terms sum with the training-background base value to the model logit. The client shows the largest contributions.

## Evaluation

The offline benchmark measures which companies retrieval finds. The live test measures what survives planning, review and retries. The two answer different questions.

| Test | Result | Scope |
|---|---:|---|
| Hybrid retrieval | 36/40 first, 39/40 in the top five | One labeled ticker per authored query |
| FinanceBench | 19/20 first | Issuer identification from externally written questions |
| Live Groq pipeline | 28/40 first | Historical run before the directory-only change |
| Live critic | 13/37 correct | Verified first-attempt decisions, including three failures |

### Reproduce the offline checks

```sh
python -m pytest -q tests
python -m evaluation.benchmark
python -m evaluation.report evaluation/results/groq.jsonl
```

[Measured results](evaluation/results/directory.json) for [the relevance update](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/4) on 40 [authored queries](evaluation/queries.json) with one labeled ticker per query. The queries were designed for a 20-company subset, so other plausible answers in the full snapshot can count as misses. This is a lookup benchmark, with no independent test of broad intent or positive buying signals.

| Full snapshot | Precision and recall at 1 | Recall at 5 | Precision at 5 |
|---|---:|---:|---:|
| Original keyword ranker | 87.5% | 97.5% | 19.5% |
| TF-IDF | 90% | 97.5% | 19.5% |
| LSA + FAISS | 55% | 97.5% | 19.5% |
| Hybrid | 90% | 97.5% | 19.5% |

The hybrid search returned 69 cards across 40 searches, down from 197 on commit `52c395f`. Both versions found 39 labeled targets. Precision among displayed cards improved from 19.8% to 56.5%. Fixed precision at five divides by 200 even when fewer cards are shown. The single-label rubric may penalize valid alternatives. Pure semantic search is an unfiltered comparison.

### Independent company-identification test

[FinanceBench results](evaluation/results/financebench.json) use the first question per distinct in-directory company in [source order](https://github.com/patronus-ai/financebench/tree/cc39aeb4afdf33909ee1412188bf89035950c2eb), stopping at 20. We mapped each source company to its ticker before evaluating. The unmodified questions are from Patronus AI's FinanceBench, not custom directory searches. The task is identifying the issuer, not answering financial questions. Many contain explicit names. The questions are independent, but the companies can overlap the original set.

The intended ticker ranked first in **19/20** and appeared in the first five in **19/20**. One Coca-Cola question produced no results. To reproduce, download `data/financebench_open_source.jsonl` at the linked revision and run `python -m evaluation.external /path/to/financebench_open_source.jsonl`. No third-party question text is bundled.

### Fallback critic and scoring

The legacy 20-company test returned 100% precision at 1 but retried all 40 relevant records because funding and headcount were unavailable. The public fallback critic passed 0/40 incorrect accounts and retried 0/40 correct ones. These are paired single-record tests with simple negatives. They do not measure Groq.

Both checked text fields were supported on 40 clean records (0/80 errors). Adding a false funding claim to one field per record yielded 40/80 unsupported fields with validation off. With validation on, all 40 altered records were rejected, so zero false claims escaped and no altered records survived. This measures rejection of synthetic errors, not an observed LLM hallucination rate.

Five-fold stratified out-of-fold ROC AUC was 1.00 for the learned score and 0.50 for the old weights. The labels closely track the same industry words the model uses, and the old score has no usable intent, funding or employee inputs here. This comparison cannot establish generalization to real deals. Validate on separately collected account outcomes before using this as a revenue forecast.

## Live Groq evaluation

[Measured deployment 23babb1](https://github.com/Muheet-Mehraj/gtm-intelligence/commit/23babb1cb66db328184cfe03bf460ca3450acfab) ran 40 uncached requests with Groq's `openai/gpt-oss-20b`. See [per-query latency, usage, filters and verdicts](evaluation/results/groq.jsonl) and [summary](evaluation/results/groq-summary.json). This run predates the directory-only display for unapproved outreach.

| Live diagnostic | Observed result |
|---|---:|
| First plan, correct first ticker on keyword replay | 35/39 (89.7%) |
| Planner retained a query term with global or US region | 37/39 (94.9%) |
| First critic verdict matched the label | 13/37 (35.1%) |
| End-to-end first ticker after retries | 28/40 (70%) |

The planner has no manually labeled filter set. Keyword replay searches its proposed keywords and checks the first ticker against the label. This is a proxy for plan quality. Production retrieval runs concurrently on the original query. One first-attempt plan used fallback. Only genuine first-attempt model verdicts count toward critic accuracy. The label requires PASS if the target occurs anywhere in the candidate batch and RETRY otherwise. Among 36 positive batches the model passed 12, retried 21 and failed 3. It retried the only negative batch. That single negative cannot establish a reliable false-accept rate. Three cases lacked a verified first-attempt model verdict, including two empty candidate lists.

Median server latency was 16.69 seconds, with a 63.22-second maximum on the first run. Rate-limit waits and retries are included. The app reported 77,229 tokens across 40 runs, with a median of 2,121. Usage is reported by the app and can exclude unsuccessful or unparsed calls. These timings reflect the tested deployment and quota.

Recompute the summary offline with `python -m evaluation.report evaluation/results/groq.jsonl`. To run a new metered pass against the deployed app use `python -m evaluation.live > runs.jsonl`. The server reads `GROQ_API_KEY`. Set `GROQ_MODEL` to pin a model, or allow automatic selection from supported models advertised by the account. Cache hits and heuristic fallbacks are excluded from model accuracy.

## Testing and CI

[Backend checks](.github/workflows/backend.yml) run on pushes and pull requests. They execute the Python suite, publish the offline metrics in the job summary and build the React client. [Verify demo](.github/workflows/demo-check.yml) tests the locally served build in Chromium on pull requests. Manual dispatch also tests the live site.

The latest local run passed **26 Python tests**. The [browser regression](tests/browser_smoke.py) checks Microsoft as a single result, the Evidence and Fit tabs, Alphabet share-class grouping and five payment-processing cards. At 1514 × 720 and 390 × 844 it checks that metadata and match reasons fit inside each card and that the last reason can scroll into view.

To repeat the browser check, start the built client through FastAPI on port 8000. Run these commands from the repository root in the active Python environment.

```sh
python -m pip install playwright==1.51.0
python -m playwright install chromium
python tests/browser_smoke.py http://127.0.0.1:8000
```

For a frontend dependency and build check, run `npm ci`, `npm audit` and `npm run build` in `frontend/`. The audit after the [lockfile update](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/4) reported zero vulnerabilities, down from 25. Advisory databases change, so rerun the audit before a release.

## Project history

| Change | What shipped |
|---|---|
| [Public directory and evaluation](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/1) | Frozen records, CI, model explanations and citation checks. Regression tests cover missing headcount, size versus growth and single-result reviews. |
| [Demo and recovery](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/2) | Tagged the original demo and added browser checks. |
| [Company cards](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/3) | One card per issuer, matched fields, clearer score labels and cold-start guidance. |
| [Relevance and private search](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/4) | Exact identity ranking, minimum match thresholds, FinanceBench evaluation and an opt-in local MCP client. |
| [Groq compatibility](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/5) and [live measurements](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/6) | Account-aware model selection, per-query reports and a directory-only result when review withholds outreach. |
| [Card layout fix](https://github.com/Muheet-Mehraj/gtm-intelligence/pull/7) | Cards retain their full height, metadata wraps and the results panel scrolls on desktop and mobile. |

<details>
<summary>Original demo architecture and recovery instructions</summary>

The [v1-demo tag](https://github.com/Muheet-Mehraj/gtm-intelligence/tree/v1-demo) preserves the original implementation. Its mock dataset and integrated Gmail and Drive paths appear in the historical diagram below. The current public service uses the snapshot and the separate private CLI described above.

```sh
git fetch --tags
git worktree add --detach ../gtm-v1 v1-demo
```

![Original v1 demo architecture](./docs/architecture.png)

</details>
