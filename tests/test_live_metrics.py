from evaluation.live import probe

CASE = {"query": "Microsoft software", "ticker": "MSFT"}


def observation(candidates, verdict, verified=True):
    return dict(total_latency_s=0.2, tokens=100, cache_hit=False, results=[],
                attempts=[dict(planner={"tokens_in": 45}, critic={"verified": verified},
                               filters={"keywords": ["Microsoft"], "region": "US"},
                               candidates=candidates, verdict=verdict)])


def test_false_accept_and_false_retry():
    assert probe(CASE, observation(["MSFT"], "FAIL"))["critic_ok"] is False
    assert probe(CASE, observation(["TWLO"], "PASS"))["critic_ok"] is False
    assert probe(CASE, observation(["MSFT"], "RETRY"))["critic_ok"] is False
    assert probe(CASE, observation(["MSFT"], "PASS"))["planner_ok"] is True


def test_fallback_or_cached_is_unscored():
    assert probe(CASE, observation(["MSFT"], "PASS", False))["critic_ok"] is None
    cached = observation([], "PASS")
    cached.update(attempts=[], cache_hit=True)
    row = probe(CASE, cached)
    assert row["planner_ok"] is None and row["critic_ok"] is None


def test_choose_available_model():
    from types import SimpleNamespace
    import pytest
    from backend.agents.groq_model import select_model, options
    chosen = select_model([SimpleNamespace(id="llama-3.1-8b-instant", active=False),
                           SimpleNamespace(id="openai/gpt-oss-20b", active=True)])
    assert chosen == "openai/gpt-oss-20b"
    assert options(chosen)["extra_body"]["include_reasoning"] is False
    with pytest.raises(RuntimeError):
        select_model([SimpleNamespace(id="unknown")])
