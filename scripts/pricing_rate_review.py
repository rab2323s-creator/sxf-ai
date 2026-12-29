"""Handle rate observations without rewriting or inventing effective periods."""

from datetime import date, datetime, timezone


def active_rate_reviews(model: dict, billing_date: str | date) -> list[dict]:
    target = billing_date.isoformat() if isinstance(billing_date, date) else billing_date
    return [review for review in model.get("rate_reviews", ()) if target >= review["observed_at"]]


def latest_standard_observation(model: dict, day: str) -> dict | None:
    """For official rechecks: compare against the latest known amount, not the old schedule."""
    observations = model.get("pricing", {}).get("standard_observations", [])
    return next((row for row in reversed(observations) if row["observed_at"] <= day), None)


def observation_rates(observation: dict, checked_at=None) -> dict:
    rates = observation["rates"]
    payload = rates if "input" in rates and "output" in rates else {"rates": rates}
    return {**payload, "observed_at": observation["observed_at"],
            "effective_from": None, "source_url": observation["source_url"],
            "checked_at": checked_at or observation["observed_at"]}


def standard_observation_period(pricing, period, billing_date, today=None):
    """Use a snapshot today or on an evidenced observation/recheck date only.

    The interval between a previous verified rate and its newly observed
    replacement is unknown. A historical or future gap is not a quote.
    """
    target = billing_date.isoformat() if isinstance(billing_date, date) else billing_date
    current = today or datetime.now(timezone.utc).date().isoformat()
    if isinstance(current, date):
        current = current.isoformat()
    observations = pricing.get("standard_observations", [])
    if not observations:
        return period
    exact = next((row for row in reversed(observations) if target == row["observed_at"]), None)
    if exact: return observation_rates(exact)
    if target <= observations[0]["previous_verified_at"]:
        return period
    for index, row in enumerate(observations):
        if target == row["observed_at"]:
            return observation_rates(row)
        if index and target == row["previous_verified_at"]:
            return observation_rates(observations[index - 1], target)
    if target == current and target >= observations[-1]["observed_at"]:
        return observation_rates(observations[-1])
    return None


def reviewed_standard_period(model: dict, period: dict | None, billing_date: str | date, today=None) -> dict | None:
    period = standard_observation_period(model.get("pricing", {}), period, billing_date, today)
    if period is None:
        return None
    blocked = {review["dimension"] for review in active_rate_reviews(model, billing_date)}
    if not blocked:
        return period
    if "rates" in period:
        return {**period, "rates": {key: value for key, value in period["rates"].items() if key not in blocked}}
    return {key: value for key, value in period.items() if key not in blocked}
