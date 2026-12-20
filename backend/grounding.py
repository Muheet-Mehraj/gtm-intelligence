from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Filters(BaseModel):
    industry: str
    region: str
    keywords: list[str]


class Plan(BaseModel):
    filters: Filters
    strategy: str
    confidence: float = Field(ge=0, le=1)
    tasks: list[str]


class Verdict(BaseModel):
    verdict: Literal["PASS", "RETRY", "FAIL"]
    confidence: float = Field(ge=0, le=1)
    adjust: dict = Field(default_factory=dict)


class Company(BaseModel):
    model_config = ConfigDict(extra="forbid", str_min_length=1)
    company: str
    ticker: str
    industry: str
    segment: str
    headquarters: str
    exchange: str


class Account(Company):
    why_this_result: str
    recommended_angle: str
    insight: str
    citations: dict[str, dict[str, str]]
    icp_score: float = Field(ge=0, le=1)
    shap_base_logit: float
    shap_logit: dict[str, float]
    signals: list[str]
    confidence: float = Field(ge=0, le=1)
    data_source: str


def claims(row):
    return {
        "why_this_result": ("segment", f"{row['company']} is classified under {row['segment']}."),
        "recommended_angle": ("industry", f"Ask about current priorities in {row['industry']}."),
        "insight": ("headquarters", f"Headquarters: {row['headquarters']}."),
    }


def render(row, score):
    Company.model_validate(row)
    fields = claims(row)
    return Account(**row, **score, **{k: text for k, (_, text) in fields.items()},
                   signals=[], confidence=0.4, data_source="public_snapshot",
                   citations={k: dict(ticker=row["ticker"], field=field, quote=row[field])
                              for k, (field, _) in fields.items()}).model_dump()


def supported(account, source, key):
    field, expected = claims(source)[key]
    return (account.get("ticker") == source["ticker"] and
            account.get("company") == source["company"] and account.get(key) == expected and
            account.get("citations", {}).get(key) == dict(
                ticker=source["ticker"], field=field, quote=source[field]))


def check(account, source):
    Account.model_validate(account)
    if (any(account.get(k) != v for k, v in source.items()) or account["signals"]
            or not all(supported(account, source, key) for key in claims(source))):
        raise ValueError("Unsupported account claims")
