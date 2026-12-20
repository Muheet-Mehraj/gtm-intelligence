"""Shared public-snapshot pipeline for HTTP and streaming clients."""
import hashlib
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

from backend.agents.critic import CriticAgent
from backend.agents.planner import PlannerAgent
from backend.grounding import Company, Plan, check, render
from backend.memory.short_term import SessionMemory
from backend.memory.vector_store import DATA, VectorStore, companies
from backend.orchestrator.state import AgentState
from backend.tools.fit import Campaign

logger = logging.getLogger(__name__)


class Query(BaseModel):
    query: str = Field(min_length=1, max_length=500, pattern=r"\S")


class Outreach(BaseModel):
    hooks: list[dict[str, str]]
    angles: list[dict[str, str]]
    email_snippets: list[dict[str, str]]


def outreach(rows):
    return Outreach(
        hooks=[dict(company=r["company"], hook=r["why_this_result"]) for r in rows],
        angles=[dict(company=r["company"], angle=r["recommended_angle"]) for r in rows],
        email_snippets=[dict(company=r["company"], email=f"What are your priorities in {r['industry']}?")
                        for r in rows]).model_dump()


@lru_cache(maxsize=2)
def resources(directory):
    rows = companies()
    for row in rows:
        Company.model_validate(row)
    store = VectorStore(rows, directory)
    campaign = Campaign(rows)
    version = "public-v6" + os.getenv("GROQ_MODEL", "auto") + store.version + hashlib.sha256((DATA / "fit.csv").read_bytes()).hexdigest()
    return store, campaign, SessionMemory(directory, version + str(bool(os.getenv("GROQ_API_KEY"))))


class Runner:
    def run(self, query, emit=lambda *args: None):
        query = Query(query=query.strip()).query
        start = time.perf_counter()
        root = Path(os.getenv("GTM_DATA_DIR", ".gtm"))
        store, campaign, cache = resources(root)
        tokens = 0
        spans = []
        attempts = []

        def finish(result, hit):
            seconds = round(time.perf_counter() - start, 4)
            logger.info("gtm cache_hit=%s tokens=%d latency_s=%s", hit, tokens, seconds)
            return dict(result, cache_hit=hit, total_latency_s=seconds, tokens=tokens, spans=spans, attempts=attempts)

        cached = cache.get(query)
        if cached is not None:
            emit("retrieval", "done", "Loaded cached public results", {})
            return finish(cached, True)

        state = AgentState(query=query)
        planner, critic = PlannerAgent(), CriticAgent()
        llm_agents = set()

        def done(name, detail, payload):
            spans.append(dict(agent=name, elapsed_s=round(time.perf_counter()-start, 4)))
            state.add_trace(detail)
            emit(name, "done", detail, payload)

        # Public queries never import private message text or past users' results.
        with ThreadPoolExecutor(max_workers=4) as pool:
            for attempt in range(2):
                state.retry_count = attempt
                emit("planner", "running", "Planning search", {})
                future = pool.submit(planner, state)
                rows = store.search(query, method="keyword" if attempt else "hybrid")
                state = future.result()
                plan = state.plan
                Plan.model_validate(plan)
                usage = plan.pop("usage", {})
                tokens += usage.get("tokens_in", 0) + usage.get("tokens_out", 0)
                if usage:
                    llm_agents.add("planner")
                done("planner", "Search plan ready", plan)
                region = plan["filters"]["region"].lower()
                if region in {"eu", "uk", "apac", "europe"}:
                    rows = []
                elif region in {"us", "usa"}:
                    rows = [r for r in rows if re.search(r", (?:[A-Za-z ]+)$", r["headquarters"])
                            and r["headquarters"].split(", ")[-1] in US_STATES]
                state.raw_results = rows
                done("retrieval", f"{len(rows)} public records", {"count": len(rows)})
                accounts = list(pool.map(lambda r: render(r, campaign.explain(r)), rows))
                for account, source in zip(accounts, rows):
                    check(account, source)
                state.memory["snapshot_verified"] = True
                state.enriched_results = accounts
                done("enrichment", "Citations checked", {"count": len(accounts)})
                state.memory["metrics"] = {}
                state = critic(state)
                metrics = state.memory["metrics"].get("critic", {})
                tokens += metrics.get("tokens_in", 0) + metrics.get("tokens_out", 0)
                attempts.append(dict(planner=usage, filters=plan["filters"], critic=metrics,
                                     verdict=state.critic_status, candidates=[r["ticker"] for r in rows]))
                if metrics.get("verified"):
                    llm_agents.add("critic")
                done("critic", state.critic_status, {"verdict": state.critic_status})
                if state.critic_status != "RETRY":
                    break
                if attempt == 0:
                    state.reset_for_retry()

        approved = accounts if state.critic_status == "PASS" else []
        visible = approved
        if not approved and len(rows) == 1:
            # Keep a fully matched directory fact distinct from outreach approval.
            source = rows[0]
            terms = set(store.analyze(query))
            exact = query.lstrip("$").upper() == source["ticker"]
            if exact or (terms and terms.issubset(store.analyze(" ".join(source.values())))):
                verified = render(source, campaign.explain(source))
                check(verified, source)
                verified.pop("recommended_angle")
                verified["citations"].pop("recommended_angle")
                visible = [verified]
        for account, source in zip(visible, rows):
            account["match_reasons"] = store.match_reasons(query, source)
        strategy = outreach(approved)
        done("gtm_strategy", "Prepared cited outreach" if approved else "Outreach withheld", strategy)
        result = dict(plan=plan, results=visible, directory_only=bool(visible and not approved), signals=[], gtm_strategy=strategy,
                      critic_status=state.critic_status, confidence=0.4 if approved else 0.0,
                      reasoning_trace=state.reasoning_trace, errors=state.errors,
                      retry_count=state.retry_count, llm_agents=sorted(llm_agents))
        if approved and not state.errors:
            cache.set(query, result)
        return finish(result, False)


US_STATES = set("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|District of Columbia|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming".split("|"))
