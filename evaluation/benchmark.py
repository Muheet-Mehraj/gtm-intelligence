"""Offline retrieval and critic probes. Run with python -m evaluation.benchmark."""
import csv
from tempfile import TemporaryDirectory
from copy import deepcopy

from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import roc_auc_score
import numpy as np

from backend.memory.vector_store import companies, VectorStore
from backend.tools.fit import Campaign, features, labeled, train
from backend.tools.scoring import score_company
from backend.grounding import check, supported, render
import json
from pathlib import Path

from backend.agents.critic import CriticAgent
from backend.agents.enrichment import EnrichmentAgent
from backend.agents.retrieval import RetrievalAgent
from backend.orchestrator.state import AgentState

ROOT = Path(__file__).parent


def snapshot():
    with (ROOT / "companies.csv").open(encoding="utf-8", newline="") as stream:
        return [
            dict(company=r["Security"], ticker=r["Symbol"], industry=r["GICS Sector"],
                 segment=r["GICS Sub-Industry"], headquarters=r["Headquarters Location"],
                 region="US", signals=[])
            for r in csv.DictReader(stream)
        ]


class FrozenRetrieval(RetrievalAgent):
    def __init__(self):
        self.rows = snapshot()

    def _mock_data(self):
        return self.rows


def evaluate():
    cases = json.loads((ROOT / "queries.json").read_text(encoding="utf-8"))
    engine = FrozenRetrieval()
    critic = CriticAgent.__new__(CriticAgent)
    critic._groq_client = None
    enrichment = EnrichmentAgent.__new__(EnrichmentAgent)
    tickers = {r["ticker"] for r in engine.rows}
    assert len(tickers) == 20 and len({c["query"] for c in cases}) == len(cases) == 40
    hits = retries = bad_passes = signal_errors = 0
    misses = []
    for case in cases:
        query, target = case["query"], case["ticker"]
        assert target in tickers
        plan = {"filters": {"keywords": query.split(), "region": "global"}}
        rows = engine._fetch(plan, AgentState(query=query))
        if rows and rows[0]["ticker"] == target:
            hits += 1
        else:
            misses.append(query)
        for good in (True, False):
            source = next(r for r in engine.rows if (r["ticker"] == target) == good)
            row = enrichment._enrich(source)
            if good:
                signal_errors += set(row["signals"]) != set(case["expected_signals"])
            state = AgentState(query=query, plan=plan, enriched_results=[row],
                               signals=row["signals"])
            verdict = critic(state).critic_status
            assert verdict in {"PASS", "RETRY"}, state.errors
            retries += good and verdict == "RETRY"
            bad_passes += not good and verdict == "PASS"
    n = len(cases)
    return {"queries": n, "precision@1": hits / n, "recall@1": hits / n,
            "retry_on_relevant": retries / n, "pass_on_irrelevant": bad_passes / n,
            "unexpected_signal_rate": signal_errors / n, "misses": misses}



def cross_validate(rows):
    data, y = labeled(rows)
    fitted = np.zeros(len(y))
    baseline = [score_company(r) for r in data]
    folds = []
    for train_ids, test_ids in StratifiedKFold(5, shuffle=True, random_state=42).split(data, y):
        model = train([data[i] for i in train_ids], y[train_ids])
        fitted[test_ids] = model.predict_proba([features(data[i]) for i in test_ids])[:, 1]
        folds.append(roc_auc_score(y[test_ids], fitted[test_ids]))
    return dict(n=len(data), positives=int(y.sum()), folds=folds,
                oof_auc=roc_auc_score(y, fitted), hand_auc=roc_auc_score(y, baseline))


def public(directory):
    rows = companies()
    cases = json.loads((ROOT / "queries.json").read_text())
    store = VectorStore(rows, directory)
    campaign = Campaign(rows)
    judge = CriticAgent.__new__(CriticAgent)
    judge._groq_client = None
    by_symbol = {r["ticker"]: r for r in rows}
    hits = {}
    for method in ("keyword", "semantic", "hybrid"):
        rankings = [[r["ticker"] for r in store.search(c["query"], 5, method)] for c in cases]
        hits[method] = {f"recall@{k}": sum(c["ticker"] in ranking[:k]
                        for c, ranking in zip(cases, rankings)) / len(cases) for k in (1, 5)}
        hits[method]["returned"] = sum(map(len, rankings))
        hits[method]["precision_returned"] = sum(
            c["ticker"] in ranking for c, ranking in zip(cases, rankings)
        ) / max(1, hits[method]["returned"])
        hits[method]["precision@5"] = hits[method]["recall@5"] / 5

    # Rerun the pre-upgrade keyword scoring logic on the identical corpus.
    old = FrozenRetrieval()
    old.rows = [dict(r, signals=[], region="global") for r in rows]
    legacy = []
    for case in cases:
        plan = {"filters": {"keywords": case["query"].split(), "region": "global"}}
        legacy.append([r["ticker"] for r in old._fetch(plan, AgentState(query=case["query"]))])
    hits["original"] = {f"recall@{k}": sum(c["ticker"] in ranking[:k]
                        for c, ranking in zip(cases, legacy)) / len(cases) for k in (1, 5)}
    bad_pass = good_retry = clean_errors = blocked = 0
    for i, case in enumerate(cases):
        query = case["query"]
        source = by_symbol[case["ticker"]]
        account = render(source, campaign.explain(source))
        check(account, source)
        for field in ("why_this_result", "recommended_angle"):
            clean_errors += not supported(account, source, field)
        noisy = deepcopy(account)
        noisy[("why_this_result", "recommended_angle")[i % 2]] += " Raised $50M."
        try:
            check(noisy, source)
        except ValueError:
            blocked += 1
        # Alternate the negative account instead of reusing the first company.
        for good, record in [(True, source), (False, by_symbol[cases[(i+2) % len(cases)]["ticker"]])]:
            example = render(record, campaign.explain(record))
            check(example, record)
            state = AgentState(query=query, enriched_results=[example])
            state.memory["snapshot_verified"] = True
            verdict = judge(state).critic_status
            assert verdict in {"PASS", "RETRY"}
            bad_pass += not good and verdict == "PASS"
            good_retry += good and verdict == "RETRY"
    n = len(cases)
    assert blocked == n and clean_errors == 0
    return dict(accounts=len(rows), ranking=hits, cv=cross_validate(rows),
                false_pass=bad_pass/n, false_retry=good_retry/n,
                clean_unsupported=clean_errors/(2*n), injected_off=n/(2*n),
                injected_on=(n-blocked)/(2*n), rejected_records=blocked)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        print(json.dumps({"legacy_fixture": evaluate(), "public": public(directory)}, indent=2))
