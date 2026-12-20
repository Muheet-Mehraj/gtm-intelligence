"""Offline retrieval and critic probes. Run with python -m evaluation.benchmark."""
import csv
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


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
