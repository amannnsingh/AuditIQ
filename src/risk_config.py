"""Versioned configuration and integer point arithmetic for Audit IQ."""

from hashlib import sha256
import json

from src.audit_rules import RULES

DEFAULT_CONFIGURATION = {
    "method": "weighted-review-v1",
    "version": "risk-v1",
    "weights": {"R01": 30, "R02": 25, "R03": 0, "R04": 25, "R05": 30},
    "amount_group_cap": 40,
    "overall_cap": 100,
    "category_maxima": {"low": 24, "medium": 39, "high": 69, "critical": 100},
}
AMOUNT_RULES = ("R02", "R04")
CATEGORY_ORDER = ("low", "medium", "high", "critical")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False, default=str)


def fingerprint(value):
    return sha256(canonical(value).encode("ascii")).hexdigest()


def validate_configuration(configuration):
    if (not isinstance(configuration, dict) or set(configuration) != set(DEFAULT_CONFIGURATION)
            or configuration["method"] != DEFAULT_CONFIGURATION["method"]
            or not isinstance(configuration["version"], str) or not configuration["version"].strip()):
        raise ValueError("Provide the complete weighted-review-v1 configuration and an explicit version.")
    weights = configuration["weights"]
    if (not isinstance(weights, dict) or set(weights) != set(RULES)
            or any(type(weight) is not int or not 0 <= weight <= 100 for weight in weights.values())
            or weights["R03"] != 0):
        raise ValueError("Each rule needs an integer weight from 0 to 100, with R03 fixed at zero.")
    for key in ("amount_group_cap", "overall_cap"):
        if type(configuration[key]) is not int or not 1 <= configuration[key] <= 100:
            raise ValueError(f"{key} must be an integer from 1 to 100.")
    categories = configuration["category_maxima"]
    if not isinstance(categories, dict) or set(categories) != set(CATEGORY_ORDER):
        raise ValueError("Provide low, medium, high, and critical upper bounds.")
    boundaries = [categories[key] for key in CATEGORY_ORDER]
    if (any(type(bound) is not int for bound in boundaries) or boundaries != sorted(set(boundaries))
            or boundaries[0] < 1 or boundaries[-1] != 100):
        raise ValueError("Positive categories need strictly increasing integer upper bounds ending at 100.")
    return configuration


def apply_caps(contributions, configuration):
    raw = sum(contributions.values())
    amount = sum(contributions[key] for key in AMOUNT_RULES)
    group_adjustment = max(0, amount - configuration["amount_group_cap"])
    overall_adjustment = max(0, raw - group_adjustment - configuration["overall_cap"])
    return raw, group_adjustment, overall_adjustment, raw - group_adjustment - overall_adjustment


def category_for(score, weighted_evaluated, configuration):
    if not weighted_evaluated:
        return "not_evaluated"
    if score == 0:
        return "no_review_trigger"
    return next(key for key in CATEGORY_ORDER if score <= configuration["category_maxima"][key])


def max_attainable(evaluated, configuration):
    contributions = {key: weight if key in evaluated else 0 for key, weight in configuration["weights"].items()}
    return apply_caps(contributions, configuration)[-1]


def score_transaction(review_rules, diagnostic_rules, evaluated, applicable, configuration):
    evaluated = set(evaluated)
    applicable = set(applicable)
    reviews = set(review_rules) & evaluated
    diagnostics = set(diagnostic_rules) & evaluated
    if not evaluated <= applicable:
        raise ValueError("An evaluated control must be applicable.")
    weights = configuration["weights"]
    contributions = {key: weight if key in reviews else 0 for key, weight in weights.items()}
    raw, amount_cut, overall_cut, final = apply_caps(contributions, configuration)
    category = category_for(final, any(weights[key] for key in evaluated), configuration)
    if category == "not_evaluated":
        explanation = "No positive-weight control was evaluated."
    elif final == 0:
        explanation = "Evaluated weighted controls produced no review points."
    else:
        triggers = ", ".join(f"{key} +{contributions[key]}" for key in sorted(reviews) if contributions[key])
        explanation = f"Review triggers {triggers}. Raw {raw}; amount cap −{amount_cut}; overall cap −{overall_cut}; final {final}."
    if diagnostics:
        explanation += f" Diagnostic findings from {', '.join(sorted(diagnostics))} remain separate."
    return {
        "raw_score": raw, "final_score": final, "amount_cap_adjustment": amount_cut,
        "overall_cap_adjustment": overall_cut, "category": category,
        "triggered_review_rules": sorted(reviews), "diagnostic_rules": sorted(diagnostics),
        "evaluated_rules": sorted(evaluated), "applicable_rules": sorted(applicable),
        "contributions": contributions, "configuration_version": configuration["version"],
        "explanation": explanation,
    }
