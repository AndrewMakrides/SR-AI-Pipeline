"""Offline pricing arithmetic, unknown-cost handling and extraction integration."""
import copy

import pytest

from pipeline.pricing import estimate_response_cost, summarize_costs

# A fixed price table with cached-input, cache-write and long-context rates, so every
# branch of the cost arithmetic is exercised. Test data only, not a production price.
API_PRICING = {
    "version": "openai-standard-2026-10-20",
    "currency": "USD",
    "verified_on": "2026-10-20",
    "sources": [
        "https://developers.openai.com/api/docs/models/gpt-5.6-terra",
        "https://developers.openai.com/api/docs/guides/prompt-caching",
    ],
    "models": {
        "gpt-5.6-terra": {
            "input": "2.00",
            "cached_input": "0.20",
            "output": "12.00",
            "cache_write": {"30m": "2.50", "12h": "5.00"},
            "default_cache_write_ttl": "30m",
            "long_context_threshold": 272_000,
            "long_context_input_multiplier": "2",
            "long_context_output_multiplier": "1.5",
        },
    },
}


def response(inputs=1000, cached=400, writes=100, outputs=50, **extra):
    return {"model": "gpt-5.6-terra", "service_tier": "default",
            "usage": {"input_tokens": inputs,
                      "input_tokens_details": {"cached_tokens": cached, "cache_write_tokens": writes},
                      "output_tokens": outputs,
                      "output_tokens_details": {"reasoning_tokens": 20}},
            **extra}


def test_disjoint_token_costs_and_no_reasoning_double_count():
    raw = response()
    before = copy.deepcopy(raw)
    cost = estimate_response_cost(raw, API_PRICING)
    # 500 ordinary * $2 + 400 cached * $.2 + 100 writes * $2.5
    # + 50 total output (including reasoning) * $12, all per million.
    assert cost["estimated_cost_usd"] == pytest.approx(0.00193)
    assert cost["complete"]
    assert raw == before


def test_mixed_cache_write_lifetimes():
    raw = response()
    raw["usage"]["input_tokens_details"]["cache_write_tokens_details"] = {
        "ttl_30m_tokens": 40, "ttl_12h_tokens": 60}
    assert estimate_response_cost(raw, API_PRICING)["estimated_cost_usd"] == pytest.approx(0.00208)


def test_explicit_cache_write_ttl_and_returned_precedence():
    cost = estimate_response_cost(response(), API_PRICING, {"prompt_cache_options": {"ttl": "12h"}})
    assert cost["estimated_cost_usd"] == pytest.approx(0.00218)
    raw = response(prompt_cache_options={"ttl": "30m"})
    assert estimate_response_cost(raw, API_PRICING, {"prompt_cache_options": {"ttl": "12h"}})[
        "estimated_cost_usd"] == pytest.approx(0.00193)


def test_legacy_retention_is_unknown_only_when_writes_are_billed():
    cost = estimate_response_cost(response(prompt_cache_retention="24h"), API_PRICING)
    assert cost["estimated_cost_usd"] is None
    assert cost["known_cost_usd"] == pytest.approx(0.00168)
    assert "24h" in cost["issues"][0]
    assert estimate_response_cost(response(writes=0, prompt_cache_retention="24h"), API_PRICING)["complete"]


def test_editable_pricing_table_and_explicit_legacy_override():
    pricing = copy.deepcopy(API_PRICING)
    pricing["models"]["gpt-5.6-terra"]["cache_write"]["24h"] = "3.00"
    pricing["version"] = "controlled-test-rate"
    cost = estimate_response_cost(response(prompt_cache_retention="24h"), pricing)
    assert cost["estimated_cost_usd"] == pytest.approx(0.00198)
    assert cost["pricing_version"] == "controlled-test-rate"


@pytest.mark.parametrize("tokens,input_multiplier,output_multiplier", [
    (272000, 1, 1), (272001, 2, 1.5)])
def test_long_context_rates_apply_to_entire_request(tokens, input_multiplier, output_multiplier):
    cost = estimate_response_cost(response(inputs=tokens, cached=0, writes=0), API_PRICING)
    expected = (tokens * 2 * input_multiplier + 50 * 12 * output_multiplier) / 1_000_000
    assert cost["estimated_cost_usd"] == pytest.approx(expected)


@pytest.mark.parametrize("updates", [
    {"model": "unconfigured-model"}, {"service_tier": "priority"}, {"usage": None},
])
def test_unknown_models_tiers_and_usage_are_not_zero(updates):
    cost = estimate_response_cost(response(**updates), API_PRICING)
    assert cost["estimated_cost_usd"] is None and not cost["complete"]


@pytest.mark.parametrize("value", [None, -1, True, "1000", 1.5])
def test_invalid_token_counts(value):
    assert estimate_response_cost(response(inputs=value), API_PRICING)["estimated_cost_usd"] is None


def test_missing_and_inconsistent_cache_counts():
    raw = response(cached=950, writes=100)
    assert estimate_response_cost(raw, API_PRICING)["estimated_cost_usd"] is None
    raw = response()
    del raw["usage"]["input_tokens_details"]["cache_write_tokens"]
    assert estimate_response_cost(raw, API_PRICING)["estimated_cost_usd"] is None
    raw = response()
    raw["usage"]["input_tokens_details"]["cache_write_tokens_details"] = {
        "ttl_30m_tokens": 40, "ttl_12h_tokens": 40}
    assert estimate_response_cost(raw, API_PRICING)["estimated_cost_usd"] is None


def test_retry_and_partial_totals_preserve_unknown_attempts():
    priced = {"cost_estimate": estimate_response_cost(response(), API_PRICING)}
    assert summarize_costs([priced, priced])["estimated_cost_usd"] == pytest.approx(0.00386)
    total = summarize_costs([{"status": "transport_error"}, priced])
    assert total["estimated_cost_usd"] is None
    assert total["known_cost_usd"] == pytest.approx(0.00193)
    assert total["unpriced_attempts"] == 1
    assert total["cost_status"] == "partial"
    assert summarize_costs([])["cost_status"] == "not_run"
    assert summarize_costs([])["estimated_cost_usd"] is None


def test_nebius_account_rates_separate_cache_reads_without_double_counting():
    from config import NEBIUS_API_PRICING
    from pipeline.pricing import estimate_response_cost
    raw = {"model": "deepseek-ai/DeepSeek-V4.1-Flash",
           "usage": {"input_tokens": 10000, "output_tokens": 2000,
                     "input_tokens_details": {"cached_tokens": 9000},
                     "output_tokens_details": {"reasoning_tokens": 1000}}}
    cost = estimate_response_cost(raw, NEBIUS_API_PRICING)
    assert cost["complete"]
    assert cost["estimated_cost_usd"] == 0.00279
    assert set(cost["components"]) == {"ordinary_input", "cached_input", "output"}
    assert "effective 2026-10-20" in cost["pricing_note"]
    del raw["usage"]["output_tokens"]
    assert not estimate_response_cost(raw, NEBIUS_API_PRICING)["complete"]


def test_nebius_missing_or_invalid_cache_count_is_not_free():
    from config import NEBIUS_API_PRICING
    from pipeline.pricing import estimate_response_cost
    for details in ({}, {"cached_tokens": -1}, {"cached_tokens": 101}):
        raw = {"model": "deepseek-ai/DeepSeek-V4.1-Flash",
               "usage": {"input_tokens": 100, "output_tokens": 20,
                         "input_tokens_details": details}}
        assert not estimate_response_cost(raw, NEBIUS_API_PRICING)["complete"]


def test_historical_nebius_catalog_snapshot_can_still_be_repriced():
    from pipeline.pricing import estimate_response_cost
    prices = {"version": "historical", "currency": "USD", "models": {
        "deepseek-ai/DeepSeek-V4.1-Flash": {
            "billing_mode": "all_input", "input": "0.30", "output": "1.20"}}}
    raw = {"model": "deepseek-ai/DeepSeek-V4.1-Flash",
           "usage": {"input_tokens": 10000, "output_tokens": 2000}}
    assert estimate_response_cost(raw, prices)["estimated_cost_usd"] == 0.0054


def test_gateway_reported_cost_counts_for_a_model_missing_from_the_table():
    from pipeline.pricing import estimate_response_cost
    prices = {"version": "fictional", "currency": "USD", "models": {}}
    raw = {"model": "fictional/unlisted-model", "usage": {"input_tokens": 10, "output_tokens": 2},
           "provider_metadata": {"gateway": {"cost": "0.0004"}}}
    cost = estimate_response_cost(raw, prices)
    assert cost["complete"] is True and cost["known_cost_usd"] == 0.0004 and not cost["issues"]
    assert not estimate_response_cost({**raw, "provider_metadata": {}}, prices)["complete"]
