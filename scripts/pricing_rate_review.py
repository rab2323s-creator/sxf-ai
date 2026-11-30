"""Handle source-backed uncertainty without rewriting stored billing history."""

from datetime import date


def active_rate_reviews(model: dict, billing_date: str | date) -> list[dict]:
    target = billing_date.isoformat() if isinstance(billing_date, date) else billing_date
    return [review for review in model.get("rate_reviews", ()) if target >= review["observed_at"]]


def reviewed_standard_period(model: dict, period: dict | None, billing_date: str | date) -> dict | None:
    if period is None:
        return None
    blocked = {review["dimension"] for review in active_rate_reviews(model, billing_date)}
    if not blocked:
        return period
    if "rates" in period:
        return {**period, "rates": {key: value for key, value in period["rates"].items() if key not in blocked}}
    return {key: value for key, value in period.items() if key not in blocked}
