"""Presentation of the canonical regional rate observations."""

DIMENSIONS = {
    "input": "Input", "output": "Output", "cached_input": "Implicit cache read",
    "explicit_cache_read": "Explicit cache read", "explicit_cache_creation": "Explicit cache creation",
    "image": "Generated image", "character": "Billed characters", "second": "Billed audio second",
}


def regional_rate_rows(model):
    """Yield the scope, input band, rates and evidence for each observation row."""
    snapshot = model.get("pricing", {}).get("regional")
    if not snapshot:
        return
    native = snapshot.get("native_unit")
    unit = native["display_unit"] if native else model["pricing_basis"]["display_unit"]
    for contract in snapshot["contracts"]:
        bands = contract["bands"] if not native else [{"rates": contract["rates"]}]
        for band in bands:
            bounds = (f'{band["min_input_tokens"]:,}–{band["max_input_tokens"]:,} input tokens'
                      if not native else DIMENSIONS[native["dimension"]])
            yield (contract["scope"], contract["regions"], bounds, band["rates"],
                   snapshot["observed_at"], unit, contract["source_url"])
