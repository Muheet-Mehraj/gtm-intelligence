import pytest

from backend.agents.critic import CriticAgent
from backend.agents.enrichment import EnrichmentAgent
from backend.agents.planner import PlannerAgent
from backend.orchestrator.state import AgentState
from backend.tools.scoring import score_company


def enrich(**fields):
    return EnrichmentAgent.__new__(EnrichmentAgent)._enrich(fields)


@pytest.mark.parametrize("record", [{}, {"employees": None}])
def test_unknown_headcount(record):
    assert score_company(record) == 0
    assert score_company({"employees": 25}) == 0.10
    assert enrich(**record)["confidence"] < enrich(employees=25)["confidence"]


@pytest.mark.parametrize("count,mid", [(200, False), (201, True), (1000, True), (1001, False)])
def test_headcount_is_not_growth(count, mid):
    row = enrich(employees=count, signals=["mid_market_growth"])
    assert ("mid_market_size" in row["signals"]) == mid
    assert "mid_market_growth" not in row["signals"]
    assert "grow" not in row["why_this_result"].lower()
    assert "scaling" not in row["insight"].lower()


def test_hiring_is_not_net_headcount_growth():
    row = enrich(employees=420, signals=["hiring_aggressively"])
    assert "growing" not in row["why_this_result"].lower()
    assert "SDR" not in row["why_this_result"]


@pytest.mark.parametrize("industry,region,verdict", [
    ("fintech", "EU", "PASS"),
    ("fintech", "US", "RETRY"),
    ("health", "EU", "RETRY"),
    ("", "EU", "RETRY"),
    (None, None, "RETRY"),
])
def test_critic(industry, region, verdict):
    state = AgentState(query="fintech companies in Europe")
    state.plan = {"filters": {"industry": "fintech", "region": "EU"}}
    if industry is not None:
        row = enrich(company="Example", industry=industry, region=region,
                     employees=430, funding="Series B")
        state.enriched_results = [row]
        state.signals = row["signals"]
    critic = CriticAgent.__new__(CriticAgent)
    critic._groq_client = None
    assert critic(state).critic_status == verdict


def test_planner_filters():
    planner = PlannerAgent.__new__(PlannerAgent)
    assert planner._extract_industry("payments in europe") == "fintech"
    assert planner._extract_region("payments in europe") == "EU"
