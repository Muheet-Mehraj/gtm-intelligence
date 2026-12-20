"""Only select known chat models advertised to the deployment's own account."""
import os
from functools import lru_cache

PREFERENCE = ("openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant",
              "meta-llama/llama-4-scout-17b-16e-instruct", "openai/gpt-oss-120b")


def select_model(models):
    available = {m.id for m in models if getattr(m, "active", True) is not False}
    for model in PREFERENCE:
        if model in available:
            return model
    raise RuntimeError("No supported Groq model advertised. Configure GROQ_MODEL.")


@lru_cache(maxsize=1)
def current_model():
    override = os.getenv("GROQ_MODEL")
    if override:
        return override
    from groq import Groq
    with Groq(timeout=10, max_retries=1) as client:
        return select_model(client.models.list().data)


def options(model):
    if model.startswith("openai/gpt-oss-"):
        return {"extra_body": {"reasoning_effort": "low", "include_reasoning": False},
                "max_tokens": 1800}
    return {"max_tokens": 600}
