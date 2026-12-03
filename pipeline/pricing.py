"""Dated token-cost estimates; missing billing evidence remains unknown."""
from decimal import Decimal, InvalidOperation


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Missing or invalid token count")
    return value


def _rate(value):
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError("Missing or invalid price")
    return number


def estimate_response_cost(raw, pricing, request=None):
    """Use returned usage, including disjoint cache reads/writes and output.

    Reasoning tokens are already included in output_tokens. Validation failures
    do not erase response costs. Unsupported tiers/models are never guessed.
    """
    request = request or {}
    result = {"pricing_version": pricing["version"], "currency": pricing["currency"],
              "model": raw.get("model"), "estimated_cost_usd": None,
              "known_cost_usd": 0.0, "complete": False, "components": {}, "issues": []}
    gateway = ((raw.get("provider_metadata") or raw.get("providerMetadata") or {}).get("gateway") or {})
    if gateway.get("cost") is not None and pricing.get("gateway_reported_cost", True):
        # The gateway bills per call and reports the amount; that figure beats any catalog estimate,
        # so it is used even for a model the pricing table does not list. A custom extraction route
        # off the gateway (pipeline.extraction_route) sets gateway_reported_cost false: its host's
        # response metadata is not a Vercel bill.
        try:
            cost = float(_rate(gateway["cost"]))
        except (InvalidOperation, TypeError, ValueError):
            result["issues"].append("Gateway-reported cost unreadable")
            return result
        result.update(known_cost_usd=cost, estimated_cost_usd=cost, complete=True, billing_mode="gateway_reported",
                      components={"gateway_reported": {"cost_usd": cost}},
                      gateway_reported={k: str(gateway[k]) for k in ("cost", "marketCost", "surchargeCost", "gatewayCost") if k in gateway})
        return result
    rates = pricing["models"].get(raw.get("model"))
    if rates is None:
        result["issues"].append("No price configured for returned model")
        return result
    tier = raw.get("service_tier") or request.get("service_tier", "default")
    if tier not in ("default", "standard"):
        result["issues"].append(f"Unpriced service tier: {tier}")
        return result
    try:
        usage = raw["usage"]
        inputs = _count(usage["input_tokens"])
        outputs = _count(usage["output_tokens"])
        if rates.get("billing_mode") in {"all_input", "cache_read"}:
            components = {}
            if rates["billing_mode"] == "cache_read":
                cached = _count(usage["input_tokens_details"]["cached_tokens"])
                if cached > inputs:
                    raise ValueError("Cache reads exceed input total")
                buckets = (("ordinary_input", inputs - cached, "input"),
                           ("cached_input", cached, "cached_input"), ("output", outputs, "output"))
            else:
                buckets = (("input", inputs, "input"), ("output", outputs, "output"))
            for name, tokens, rate_key in buckets:
                rate = _rate(rates[rate_key])
                components[name] = {"tokens": tokens, "usd_per_million": str(rate),
                                   "cost_usd": float(Decimal(tokens) * rate / 1_000_000)}
            total = sum((Decimal(str(c["cost_usd"])) for c in components.values()), Decimal(0))
            result.update(components=components, known_cost_usd=float(total),
                          estimated_cost_usd=float(total), complete=True,
                          billing_mode=rates["billing_mode"], pricing_note=rates.get("note"))
            return result
        details = usage["input_tokens_details"]
        cached = _count(details["cached_tokens"])
        writes = _count(details["cache_write_tokens"])
        ordinary = inputs - cached - writes
        if ordinary < 0:
            raise ValueError("Cache subsets exceed input total")
        long = inputs > rates["long_context_threshold"]
        input_multiplier = _rate(rates["long_context_input_multiplier"]) if long else Decimal(1)
        output_multiplier = _rate(rates["long_context_output_multiplier"]) if long else Decimal(1)
        components = {}

        def add(name, tokens, price, multiplier):
            rate = _rate(price) * multiplier
            cost = Decimal(tokens) * rate / 1_000_000
            components[name] = {"tokens": tokens, "usd_per_million": str(rate), "cost_usd": float(cost)}

        add("ordinary_input", ordinary, rates["input"], input_multiplier)
        add("cached_input", cached, rates["cached_input"], input_multiplier)
        add("output", outputs, rates["output"], output_multiplier)
        if writes:
            split = details.get("cache_write_tokens_details")
            if split is not None:
                buckets = {"30m": _count(split["ttl_30m_tokens"]),
                           "12h": _count(split["ttl_12h_tokens"])}
                if sum(buckets.values()) != writes:
                    raise ValueError("Cache-write tier counts differ from total")
            else:
                # Returned options take precedence; legacy retention is retained
                # as its own label, never silently treated as the default TTL.
                options = raw.get("prompt_cache_options") or request.get("prompt_cache_options") or {}
                ttl = (options.get("ttl") or raw.get("prompt_cache_retention")
                       or request.get("prompt_cache_retention") or rates["default_cache_write_ttl"])
                buckets = {ttl: writes}
            for ttl, tokens in buckets.items():
                if not tokens:
                    continue
                price = rates["cache_write"].get(ttl)
                if price is None:
                    components[f"cache_write_{ttl}"] = {
                        "tokens": tokens, "usd_per_million": None, "cost_usd": None}
                    result["issues"].append(f"No cache-write price configured for retention {ttl}")
                else:
                    add(f"cache_write_{ttl}", tokens, price, input_multiplier)
        total = sum((Decimal(str(c["cost_usd"])) for c in components.values()
                     if c["cost_usd"] is not None), Decimal(0))
        result.update(components=components, known_cost_usd=float(total),
                      complete=not result["issues"], long_context=long)
        if result["complete"]:
            result["estimated_cost_usd"] = float(total)
    except (KeyError, TypeError, ValueError, InvalidOperation):
        result["issues"].append("Missing or inconsistent usage/pricing; cost not estimated")
    return result


def summarize_costs(attempts):
    """Keep a known subtotal without presenting it as the complete run cost."""
    estimates = [attempt.get("cost_estimate") for attempt in attempts]
    unknown = sum(not estimate or not estimate["complete"] for estimate in estimates)
    known = sum((Decimal(str(estimate["known_cost_usd"])) for estimate in estimates
                 if estimate), Decimal(0))
    return {"estimated_cost_usd": float(known) if attempts and not unknown else None,
            "known_cost_usd": float(known), "unpriced_attempts": unknown,
            "cost_status": "not_run" if not attempts else "partial" if unknown else "estimated"}


def estimate_jev_cost(raw, pricing):
    """Price one native Gateway decision response; billing metadata is separate.

    Native evaluate uses camelCase usage. Its shared-state/question tokens are
    already counted by the provider: never multiply usage by the block count.
    Gateway cost fields are overlapping accounting views, not additive charges.
    """
    result = {"pricing_version": pricing["version"], "currency": pricing["currency"],
              "model": raw.get("model"), "estimated_cost_usd": None,
              "known_cost_usd": 0.0, "complete": False, "components": {}, "issues": [],
              "gateway_reported": {}}
    metadata = raw.get("providerMetadata") or {}
    if not isinstance(metadata, dict):
        result["issues"].append("Invalid Gateway provider metadata; billing metadata unavailable")
        metadata = {}
    gateway = metadata.get("gateway") or {}
    if not isinstance(gateway, dict):
        result["issues"].append("Invalid Gateway cost metadata; billing metadata unavailable")
        gateway = {}
    for key in ("cost", "marketCost", "surchargeCost", "gatewayCost"):
        if key in gateway:
            try:
                result["gateway_reported"][key] = str(_rate(gateway[key]))
            except (InvalidOperation, TypeError, ValueError):
                result["issues"].append(f"Invalid Gateway accounting field: {key}")
    for key in ("generationId", "routing"):
        if key in gateway:
            result["gateway_reported"][key] = gateway[key]
    rates = pricing["models"].get(raw.get("model"))
    if rates is None:
        result["issues"].append("No price configured for returned Jev model")
        return result
    try:
        usage = raw["usage"]
        total = Decimal(0)
        for name, usage_key in (("input", "inputTokens"), ("output", "outputTokens")):
            tokens, rate = _count(usage[usage_key]), _rate(rates[name])
            amount = Decimal(tokens) * rate / 1_000_000
            total += amount
            result["components"][name] = {"tokens": tokens, "usd_per_million": str(rate),
                                          "cost_usd": float(amount)}
        result.update(known_cost_usd=float(total), estimated_cost_usd=float(total), complete=True)
    except (KeyError, TypeError, ValueError, InvalidOperation):
        result["issues"].append("Missing or inconsistent Jev usage/pricing; cost not estimated")
    return result
