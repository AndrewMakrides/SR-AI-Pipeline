"""Native decision accounting is independent of extraction response accounting."""
import copy

import pytest

from pipeline.pricing import estimate_jev_cost, summarize_costs


PRICES = {"version": "test-jev", "currency": "USD", "models": {
    "typesafe-ai/jev-1.14.0": {"input": "0.042", "output": "0"}}}


def raw():
    return {"model": "typesafe-ai/jev-1.14.0",
            "usage": {"inputTokens": 10000, "outputTokens": 81},
            "providerMetadata": {"gateway": {
                "cost": "0.00042", "marketCost": "0.00042",
                "gatewayCost": "0.00042", "surchargeCost": "0", "generationId": "test"}}}


def test_shared_question_tokens_and_overlapping_gateway_costs_not_multiplied():
    response = raw()
    original = copy.deepcopy(response)
    cost = estimate_jev_cost(response, PRICES)
    assert cost["complete"] and cost["estimated_cost_usd"] == pytest.approx(.00042)
    assert cost["components"]["output"]["cost_usd"] == 0
    assert cost["gateway_reported"]["gatewayCost"] == "0.00042"
    assert response == original
    assert summarize_costs([{"cost_estimate": cost}])["estimated_cost_usd"] == pytest.approx(.00042)


@pytest.mark.parametrize("value", [None, -1, True, "100", 1.1])
def test_unknown_or_invalid_usage_never_becomes_free(value):
    response = raw()
    response["usage"]["inputTokens"] = value
    cost = estimate_jev_cost(response, PRICES)
    assert not cost["complete"] and cost["estimated_cost_usd"] is None
    assert cost["gateway_reported"]["cost"] == "0.00042"


def test_reported_gateway_cost_and_estimate_are_distinct():
    response = raw()
    response["providerMetadata"]["gateway"]["cost"] = "0.0005"
    cost = estimate_jev_cost(response, PRICES)
    assert cost["estimated_cost_usd"] == .00042
    assert cost["gateway_reported"]["cost"] == "0.0005"
    response["model"] = "unknown"
    assert not estimate_jev_cost(response, PRICES)["complete"]


def test_combined_attempt_costs_include_invalid_output_and_unknown_transport():
    cost = estimate_jev_cost(raw(), PRICES)
    extraction = {"complete": True, "known_cost_usd": .003, "estimated_cost_usd": .003}
    attempts = [{"status": "invalid_response", "cost_estimate": cost}, {"cost_estimate": extraction}]
    assert summarize_costs(attempts)["estimated_cost_usd"] == pytest.approx(.00342)
    attempts.append({"status": "transport_error"})
    combined = summarize_costs(attempts)
    assert combined["estimated_cost_usd"] is None
    assert combined["known_cost_usd"] == pytest.approx(.00342)
    assert combined["unpriced_attempts"] == 1


@pytest.mark.parametrize("metadata", ["malformed", {"gateway": "malformed"}])
def test_malformed_optional_gateway_metadata_preserves_usage_estimate(metadata):
    response = raw()
    response["providerMetadata"] = metadata
    cost = estimate_jev_cost(response, PRICES)
    assert cost["estimated_cost_usd"] == .00042
    assert cost["gateway_reported"] == {} and cost["issues"]
