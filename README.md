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

The public API isolates Gmail and Drive by excluding private connectors altogether. It does not merge historical user results, mock Apollo or Explorium attributes, or raw external instructions. Legacy agents remain available for offline comparison. Generated text uses restricted templates. Each rationale, angle and headquarters statement must match the source ticker, field, quote and template before the critic sees it. A failed review withholds outreach. If a single record matches every indexed query term or the exact ticker, verified directory fields remain visible with a notice. Fixed confidence 0.4 denotes sparse data and is not calibrated.

## Private search (local CLI only)

Set `GTM_PRIVATE_MCP=1` in a trusted local shell and run `python -m backend.private_search MSFT`. No HTTP or WebSocket route can enable this mode. Use separate read-only bearer tokens for dedicated HTTPS MCP servers. Keep credentials out of the repository and public deployment.

| Source | Environment settings | Required search tool | Result array |
|---|---|---|---|
| Gmail | `GTM_GMAIL_MCP_URL`, `GTM_GMAIL_TOKEN` | `search_gmail_messages` | `messages` |
| Drive | `GTM_DRIVE_MCP_URL`, `GTM_DRIVE_TOKEN` | `search_drive_files` | `files` |

Each server must support Streamable HTTP with a string `query` argument and return the array in structured content or JSON text. Other tool schemas require an adapter. The CLI sends only an unambiguous directory company name in a search expression. It prints up to five resource IDs per provider. No message bodies or private files enter prompts, logs, or the shared response cache. Tests simulate the protocol. Live provider access has not been verified.

## Search and scoring

Planning overlaps retrieval. The runner scores accounts concurrently. TF-IDF is projected into 128-dimensional latent semantic analysis embeddings and indexed by FAISS inner product after normalization. Hybrid ranking uses 70% lexical and 30% semantic similarity. Exact tickers and company names take priority. An identified company in a longer query suppresses unrelated peers. Otherwise a record needs at least two thirds of the meaningful query terms and lexical cosine similarity of at least 0.12. Only the top listing per SEC issuer is retained, with no padding to five results. A retry uses lexical retrieval. The planner's region filter restricts supported results, while free-text industry terms contribute to ranking.

Set `GTM_DATA_DIR` to a **private writable persistent directory** (default `.gtm`). FAISS and projection weights reload there after restart. SQLite stores up to 500 successful responses for 15 minutes using a versioned query hash. Responses may contain query text. Ephemeral hosting loses this directory on redeploy. Restrict access to trusted processes. Logs include latency, cache status and reported LLM tokens.

[59 explicitly assigned campaign labels](backend/data/fit.csv) describe a hypothetical software, IT services and payments campaign. Thirty positive examples include application software and payment processors. The 29 negatives include consumer products, energy, banks and other sectors. Logistic regression uses binary sector and segment words. The score estimates fit to this rubric. It does not estimate conversion. Exact interventional linear SHAP terms sum with the training-background base value to the model logit. The client shows the largest contributions.

## Reproduce the evaluation

```sh
python -m pytest -q tests
python -m evaluation.benchmark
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

| First-attempt diagnostic | Observed result |
|---|---:|
| Planner keyword replay, correct first ticker | 35/39 (89.7%) |
| Planner retained a query term with global or US region | 37/39 (94.9%) |
| Critic matched the expected verdict | 13/37 (35.1%) |
| End-to-end first ticker after retries | 28/40 (70%) |

The planner has no manually labeled filter set. Keyword replay searches its proposed keywords and checks the first ticker against the label. This is a proxy for plan quality. Production retrieval runs concurrently on the original query. One first-attempt plan used fallback. Only genuine first-attempt model verdicts count toward critic accuracy. The label requires PASS if the target occurs anywhere in the candidate batch and RETRY otherwise. Among 36 positive batches the model passed 12, retried 21 and failed 3. It retried the only negative batch. That single negative cannot establish a reliable false-accept rate. Three cases lacked a verified first-attempt model verdict, including two empty candidate lists.

Median server latency was 16.69 seconds, with a 63.22-second maximum on the first run. Rate-limit waits and retries are included. The app reported 77,229 tokens across 40 runs, with a median of 2,121. Usage is reported by the app and can exclude unsuccessful or unparsed calls. These timings reflect the tested deployment and quota.

Recompute the summary offline with `python -m evaluation.report evaluation/results/groq.jsonl`. To run a new metered pass against the deployed app use `python -m evaluation.live > runs.jsonl`. The server reads `GROQ_API_KEY`. Set `GROQ_MODEL` to pin a model, or allow automatic selection from supported models advertised by the account. Cache hits and heuristic fallbacks are excluded from model accuracy.
