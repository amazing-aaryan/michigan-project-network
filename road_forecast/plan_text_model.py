"""Serve the frozen 180-day plans-plus-text model with stdlib inference."""

from datetime import date
from hashlib import sha256
import json
from math import exp, isfinite, log1p
from pathlib import Path
import re


def model_digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def load_model(path=Path(__file__).with_name("plan-text-model.json")):
    fitted = json.loads(path.read_bytes())
    fit = fitted["fit"]
    state = {key: fit[key] for key in ("coefficient", "intercept", "feature_names", "classes")}
    if model_digest(state) != fit["weights_sha256"] or fit["classes"] != [0, 1]:
        raise ValueError("Plans-plus-text model failed verification")
    return fitted


def sigmoid(value):
    return 1 / (1 + exp(-value))


def fiscal_inputs(funds, origin, fiscal_start_month):
    """Select the first published program year still relevant at the cutoff."""
    fiscal_year = origin.year + int(origin.month >= fiscal_start_month)
    years = {int(year): amount for year, amount in funds.items()}
    selected = min((year for year in years if year >= fiscal_year), default=None)
    amount = years.get(selected)
    if type(amount) not in (int, float) or not isfinite(amount) or amount < 0:
        amount = None
    return selected, amount, selected - fiscal_year if selected is not None else 5


def encode_features(patterns, title, origin, plan_day, days_to_ad, signals, *, amount=0, fiscal_gap=5):
    valid = [item for item in signals if 0 <= (origin - date.fromisoformat(item["day"])).days <= 730]
    dates = ([date.fromisoformat(plan_day)] if plan_day else []) + [date.fromisoformat(item["day"]) for item in valid]
    latest = max(dates, default=origin)
    if latest > origin:
        raise ValueError("A forecast source is dated after the cutoff")
    text = " ".join([title, *(item.get("passage") or item.get("quote") or "" for item in valid)]).lower()
    features = [1., 0., float(plan_day is not None), float(days_to_ad is not None),
                max(-365, min(days_to_ad, 365)) / 365 if days_to_ad is not None else 0.,
                min(fiscal_gap, 5) / 5, log1p(max(amount, 0)) / 20,
                min((origin - latest).days, 730) / 730,
                min(sum(item["kind"] == "minutes" for item in valid), 5) / 5,
                min(sum(item["kind"] == "news" for item in valid), 5) / 5]
    features.extend(float(bool(re.search(pattern, text))) for pattern in patterns)
    return features


def feature_vector(fit, title, window, origin, plan_day, signals, amount, fiscal_gap):
    due = (date.fromisoformat(window["central"]) - origin).days if window else None
    return encode_features(fit["feature_names"][10:], title, origin, plan_day, due, signals,
                           amount=amount, fiscal_gap=fiscal_gap)


def linear_score(fit, features):
    value = fit["intercept"][0] + sum(weight * feature for weight, feature in
                                      zip(fit["coefficient"][0], features, strict=True))
    return sigmoid(value)


def predict(fit, title, window, origin, plan_day, signals=(), *, amount=0, fiscal_gap=5):
    """Use the same dated input order and transforms as the backtested text arm."""
    return linear_score(fit, feature_vector(fit, title, window, origin, plan_day, signals, amount, fiscal_gap))


def explain_prediction(fit, title, window, origin, plan_day, signals=(), *, amount=0, fiscal_gap=5):
    values = feature_vector(fit, title, window, origin, plan_day, signals, amount, fiscal_gap)
    terms = [{"feature": name, "value": value, "weight": weight, "contribution": value * weight}
             for name, value, weight in zip(fit["feature_names"], values, fit["coefficient"][0], strict=True)]
    intercept = fit["intercept"][0]
    logit = intercept + sum(term["contribution"] for term in terms)
    return {"score": sigmoid(logit), "intercept": intercept, "logit": logit, "terms": terms,
            "as_of": origin.isoformat()}
