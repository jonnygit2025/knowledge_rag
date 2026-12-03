"""Token prices and conservative cost estimates (pure functions).

Default prices are list prices in USD per million tokens, verified on 27/11/2026 for the
first-party Anthropic API. They can be overridden in config.yaml under `pricing`.
"""

DEFAULT_PRICES = {
    # Haiku 5.5 is priced by prompt length: above 100K input tokens every rate is higher.
    "claude-haiku-5-5": {
        "input": 0.10,
        "output": 0.50,
        "long_threshold": 100_000,
        "long_input": 0.50,
        "long_output": 2.50,
    },
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0},
    "claude-opus-5-5": {"input": 4.0, "output": 20.0},
}


def price_for(model, overrides=None):
    table = {**DEFAULT_PRICES, **(overrides or {})}
    return table.get(model)


def estimate_tokens(text):
    # Deliberately pessimistic (about 3 characters per token) so the budget errs on the safe side.
    return len(text) // 3 + 1


def cost_usd(price, input_tokens, output_tokens, cache_read=0, cache_write=0):
    long = price.get("long_threshold") and input_tokens + cache_read > price["long_threshold"]
    rate_in = price.get("long_input", price["input"]) if long else price["input"]
    rate_out = price.get("long_output", price["output"]) if long else price["output"]
    # Cache writes cost more than input; cache reads less. Charge both at input rate x1.25
    # (writes) and x0.1 (reads), matching Anthropic's published multipliers.
    total = (
        input_tokens * rate_in
        + cache_write * rate_in * 1.25
        + cache_read * rate_in * 0.1
        + output_tokens * rate_out
    )
    return total / 1_000_000


def cost_eur(price, usage, usd_to_eur):
    return usd_to_eur * cost_usd(
        price,
        int(usage.get("input_tokens", 0) or 0),
        int(usage.get("output_tokens", 0) or 0),
        int(usage.get("cache_read_input_tokens", 0) or 0),
        int(usage.get("cache_creation_input_tokens", 0) or 0),
    )
