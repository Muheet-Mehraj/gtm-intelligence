# GTM Intelligence

Search a frozen public-company directory by name, headquarters, sector or sub-industry. Results include a suggested outreach question, source citations and an explained campaign-fit score. Try **Microsoft software** or **Seattle restaurants**.

## 🌐 Live Demo

[Open GTM Intelligence](https://gtm-intelligence.onrender.com) · [API docs](https://gtm-intelligence.onrender.com/docs)

The WebSocket endpoint is `wss://gtm-intelligence.onrender.com/ws/run`. Allow 30–50 seconds for a Render cold start before retrying.

## Architecture

The current HTTP and WebSocket routes share one runner. Planning and public-company search run concurrently. Each candidate receives a campaign-fit explanation and source citations. The critic reviews verified outputs before the client displays outreach suggestions.

The diagram below documents the [original demo at v1-demo](https://github.com/Muheet-Mehraj/gtm-intelligence/tree/v1-demo). To recover that version in a separate directory, run `git fetch --tags` followed by `git worktree add --detach ../gtm-v1 v1-demo`. Its mock data and Gmail/Drive paths are historical. The current demo uses the same public snapshot as the benchmark corpus.

![Original GTM Intelligence architecture](./docs/architecture.png)

## Run locally

Use Python 3.11 and Node 22. Run the backend from the repository root.

```sh
python -m pip install -r backend/requirements.txt pytest==8.3.5
python -m uvicorn backend.api.main:app --reload --port 8000
```

In a second terminal run `cd frontend`, `npm ci` and `npm run dev`. The development client uses port 5173. For a single service, build with `cd frontend && npm ci && npm run build` before starting Uvicorn from the root. On Render, bind to `0.0.0.0` and use `--port $PORT`.

Both POST `/run` and WebSocket `/ws/run` accept `{"query":"Microsoft software"}`. Streaming emits `agent_update` events before the final `result`. Queries are limited to 500 characters. The optional `GROQ_API_KEY` sends queries and public record summaries to Groq for planning and criticism. Without it the pipeline runs offline.

## Data and evidence

Dataset license — [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies/blob/main/datapackage.json) credits [Wikipedia contributors](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies) and [SEC exchange data](https://www.sec.gov/files/company_tickers_exchange.json). The source snapshot and selected 20-row extract are distributed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

The [snapshot](backend/data/companies.csv) is a copy of [S&P 500 constituents](https://github.com/datasets/s-and-p-500-companies) from CSV blob `a0c50c9cf956e999dd69ac810e25e435ccdfa9e9`. It covers 503 listed securities, including multiple share classes. It contains no headcount history, funding, hiring activity or intent. Headquarters describe locations, not sales territory. The sample does not represent all companies.

The public API isolates Gmail and Drive by excluding private connectors altogether. It does not merge historical user results, mock Apollo or Explorium attributes, or raw external instructions. Legacy agents remain available for offline comparison. Generated text uses restricted templates. Each rationale, angle and headquarters statement must match the source ticker, field, quote and template before the critic sees it. A failed review yields no approved accounts. Fixed confidence 0.4 denotes sparse data and is not calibrated.

## Search and scoring

Planning overlaps retrieval. The runner scores accounts concurrently. TF-IDF is projected into 128-dimensional latent semantic analysis embeddings and indexed by FAISS inner product after normalization. Hybrid ranking uses 70% lexical and 30% semantic similarity with lexical overlap required. A retry uses lexical retrieval. The planner's region filter restricts supported results, while free-text industry terms contribute to ranking.

Set `GTM_DATA_DIR` to a **private writable persistent directory** (default `.gtm`). FAISS and projection weights reload there after restart. SQLite stores up to 500 successful responses for 15 minutes using a versioned query hash. Responses may contain query text. Ephemeral hosting loses this directory on redeploy. Restrict access to trusted processes. Logs include latency, cache status and reported LLM tokens.

[59 explicitly assigned campaign labels](backend/data/fit.csv) describe a hypothetical software, IT services and payments campaign. Thirty positive examples include application software and payment processors. The 29 negatives include consumer products, energy, banks and other sectors. Logistic regression uses binary sector and segment words. The score estimates fit to this rubric. It does not estimate conversion. Exact interventional linear SHAP terms sum with the training-background base value to the model logit. The client shows the largest contributions.

## Reproduce the evaluation

```sh
python -m pytest -q tests
python -m evaluation.benchmark
```

[Measured CI run](https://github.com/Muheet-Mehraj/gtm-intelligence/actions/runs/50605105925) on 40 [authored queries](evaluation/queries.json) with one labeled ticker per query. The queries were designed for a 20-company subset, so other plausible answers in the full snapshot can count as misses. This is a lookup benchmark, with no independent test of broad intent or positive buying signals.

| Full snapshot | Precision and recall at 1 | Recall at 5 | Precision at 5 |
|---|---:|---:|---:|
| Original keyword ranker | 87.5% | 97.5% | 19.5% |
| TF-IDF | 90% | 97.5% | 19.5% |
| LSA + FAISS | 55% | 97.5% | 19.5% |
| Hybrid | 90% | 97.5% | 19.5% |

The legacy 20-company test returned 100% precision at 1 but retried all 40 relevant records because funding and headcount were unavailable. The public fallback critic passed 0/40 incorrect accounts and retried 0/40 correct ones. These are paired single-record tests with simple negatives. They do not measure Groq.

Both checked text fields were supported on 40 clean records (0/80 errors). Adding a false funding claim to one field per record yielded 40/80 unsupported fields with validation off. With validation on, all 40 altered records were rejected, so zero false claims escaped and no altered records survived. This measures rejection of synthetic errors, not an observed LLM hallucination rate.

Five-fold stratified out-of-fold ROC AUC was 1.00 for the learned score and 0.50 for the old weights. The labels closely track the same industry words the model uses, and the old score has no usable intent, funding or employee inputs here. This comparison cannot establish generalization to real deals. Validate on separately collected account outcomes before using this as a revenue forecast.
