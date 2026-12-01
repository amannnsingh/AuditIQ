"""Deterministic, label-free financial controls over canonical transactions."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from time import perf_counter

from src.paysim_balances import RECEIVER_SIGNS, SENDER_SIGNS


def populated(row, fields):
    return all(row.get(key) is not None and row[key] != "" for key in fields)


def decimal_number(value):
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Expected a nonnegative finite number.") from exc
    if not result.is_finite() or result < 0:
        raise ValueError("Expected a nonnegative finite number.")
    return result


@dataclass(frozen=True)
class Finding:
    source_row_id: str
    finding_key: str
    observed_value: Decimal
    explanation: str
    evidence: dict
    expected_value: Decimal | None = None
    threshold: Decimal | None = None
    classification: str = "review"


@dataclass
class Outcome:
    evaluated: set = field(default_factory=set)
    findings: list = field(default_factory=list)
    status: str = "applicable"
    reason: str | None = None
    not_applicable: int = 0
    duration: float = 0
    details: dict = field(default_factory=dict)

    @property
    def flagged(self):
        return {finding.source_row_id for finding in self.findings}

    def record_status(self, source_row_id):
        if self.status in {"disabled", "error"}:
            return self.status
        if source_row_id not in self.evaluated:
            return "not_applicable"
        return "flagged" if source_row_id in self.flagged else "passed"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    name: str
    required: tuple
    optional: tuple
    defaults: dict
    evaluator: object
    version: int = 1

    def execute(self, rows, parameters, context):
        started = perf_counter()
        if not parameters["enabled"]:
            return Outcome(status="disabled", reason="Disabled by configuration.",
                           duration=perf_counter() - started)
        outcome = self.evaluator(rows, parameters, context)
        outcome.not_applicable = len(rows) - len(outcome.evaluated)
        if not outcome.evaluated:
            outcome.status = "not_applicable"
            outcome.reason = outcome.reason or "No records satisfied this control's applicability requirements."
        elif outcome.not_applicable:
            outcome.status = "partial"
            outcome.reason = outcome.reason or "Some records lacked applicable inputs or thresholds."
        outcome.duration = perf_counter() - started
        return outcome


def duplicates(rows, parameters, _context):
    fields = parameters["match_fields"]
    groups = defaultdict(list)
    outcome = Outcome()
    for row in rows:
        if populated(row, fields):
            outcome.evaluated.add(row["source_row_id"])
            key = tuple(row[name] for name in fields) + (row.get("currency"),)
            groups[key].append(row)
    for members in groups.values():
        if len(members) < 2:
            continue
        ids = sorted(row["source_row_id"] for row in members)
        group_id = sha256(json.dumps(ids).encode()).hexdigest()
        for row in members:
            outcome.findings.append(Finding(
                row["source_row_id"], "match", row["amount"],
                "This row shares the configured business matching fields with another source row.",
                {"group_id": group_id, "group_size": len(ids), "related_source_row_ids": ids,
                 "matching_values": {name: row[name] for name in fields}, "currency": row.get("currency")},
            ))
    return outcome


def amount_outliers(rows, parameters, context, unusual):
    outcome = Outcome()
    excluded = Counter()
    for row in rows:
        if not populated(row, ("transaction_type", "amount")):
            excluded["missing_type_or_amount"] += 1
            continue
        kind = row["transaction_type"]
        override = parameters["fixed_thresholds"].get(kind)
        calibration = context["thresholds"].get(kind)
        evidence = {
            "transaction_type": kind, "currency": row.get("currency"),
            "calibration_profile_id": context.get("profile_id"), "method": "fixed" if override is not None else "calibrated",
        }
        if override is not None:
            threshold = decimal_number(override)
        elif not calibration:
            excluded["unknown_type" if context.get("profile_id") else "missing_calibration"] += 1
            continue
        elif calibration["sample_count"] < context["minimum_sample"]:
            excluded["insufficient_sample"] += 1
            continue
        elif row.get("currency") != context.get("calibration_currency"):
            excluded["calibration_currency_mismatch"] += 1
            continue
        else:
            if unusual:
                if calibration["q3"] is None or calibration["iqr"] is None or calibration["iqr"] <= 0:
                    excluded["missing_quartile_or_nonpositive_iqr"] += 1
                    continue
                threshold = calibration["q3"] + decimal_number(parameters["multiplier"]) * calibration["iqr"]
            else:
                threshold = calibration["p99"]
                if threshold is None:
                    excluded["missing_p99"] += 1
                    continue
        if unusual:
            evidence.update({key: calibration.get(key) if calibration else None for key in ("q1", "q3", "iqr")})
            evidence["multiplier"] = str(parameters["multiplier"])
        outcome.evaluated.add(row["source_row_id"])
        amount = row["amount"]
        if amount > threshold:
            excess = amount - threshold
            evidence.update(amount=amount, threshold=threshold, absolute_excess=excess,
                            percentage_excess=100 * excess / threshold if threshold else None)
            outcome.findings.append(Finding(
                row["source_row_id"], "amount", amount,
                "Amount exceeds the applied upper IQR fence." if unusual
                else "Amount exceeds the applied high-value threshold.",
                evidence, threshold=threshold,
            ))
    if excluded:
        outcome.details["not_applicable_reasons"] = dict(sorted(excluded.items()))
    return outcome


def high_value(rows, parameters, context):
    return amount_outliers(rows, parameters, context, unusual=False)


def unusual_amount(rows, parameters, context):
    return amount_outliers(rows, parameters, context, unusual=True)


def reconciliation(rows, parameters, context):
    outcome = Outcome()
    if context.get("source_kind") != "paysim":
        outcome.reason = "PaySim balance semantics are required."
        return outcome
    tolerance = decimal_number(parameters["tolerance"])
    legs = defaultdict(lambda: {"evaluated": 0, "flagged": 0})
    for row in rows:
        if not populated(row, ("transaction_type", "amount")):
            continue
        for side, mapping in (("sender", SENDER_SIGNS), ("receiver", RECEIVER_SIGNS)):
            sign = mapping.get(row["transaction_type"])
            account = row.get(f"{side}_id")
            opening, observed = (row.get(f"{side}_{field}_balance") for field in ("opening", "closing"))
            if sign is None or not account or not account.startswith("C") or opening is None or observed is None:
                continue
            outcome.evaluated.add(row["source_row_id"])
            counts = legs[(row["transaction_type"], side)]
            counts["evaluated"] += 1
            expected = opening + sign * row["amount"]
            residual = observed - expected
            if abs(residual) > tolerance:
                counts["flagged"] += 1
                outcome.findings.append(Finding(
                    row["source_row_id"], side, observed,
                    f"The {side} closing balance differs from the PaySim posting expectation beyond tolerance.",
                    {"leg": side, "opening_balance": opening, "expected_closing": expected,
                     "observed_closing": observed, "signed_residual": residual,
                     "absolute_residual": abs(residual), "tolerance": tolerance},
                    expected_value=expected, threshold=tolerance, classification="diagnostic",
                ))
    outcome.details["legs"] = [
        dict(counts, transaction_type=kind, leg=side, passed=counts["evaluated"] - counts["flagged"])
        for (kind, side), counts in sorted(legs.items())
    ]
    return outcome


def repeated_payments(rows, parameters, _context):
    outcome = Outcome()
    if parameters["aggregate_threshold"] is None:
        outcome.reason = "An aggregate threshold must be configured using suitable calibration evidence."
        return outcome
    history = {row["simulation_hour"] for row in rows if row.get("simulation_hour") is not None}
    width = parameters["window_hours"]
    complete = set()
    consecutive = 0
    previous = None
    for hour in sorted(history):
        consecutive = consecutive + 1 if previous is not None and hour == previous + 1 else 1
        if consecutive >= width:
            complete.add(hour)
        previous = hour
    if not complete:
        outcome.reason = "No complete rolling history for the configured number of hours."
        return outcome
    groups = defaultdict(lambda: defaultdict(list))
    individual = decimal_number(parameters["individual_threshold"])
    aggregate = decimal_number(parameters["aggregate_threshold"])
    for row in rows:
        if (populated(row, ("sender_id", "receiver_id", "simulation_hour", "transaction_type", "amount"))
                and row["transaction_type"] in parameters["transaction_types"] and row["amount"] >= individual):
            key = (row["sender_id"], row["receiver_id"], row.get("currency"))
            groups[key][row["simulation_hour"]].append(row)
    for (sender, receiver, currency), hourly in groups.items():
        recent = deque()
        total = Decimal(0)
        count = 0
        for hour, members in sorted(hourly.items()):
            hour_total = sum(row["amount"] for row in members)
            recent.append((hour, members, hour_total))
            total += hour_total
            count += len(members)
            start = hour - width + 1
            while recent[0][0] < start:
                _, expired, expired_total = recent.popleft()
                count -= len(expired)
                total -= expired_total
            if hour not in complete:
                continue
            outcome.evaluated.update(row["source_row_id"] for row in members)
            if count >= parameters["minimum_count"] and total > aggregate:
                related = sorted(row["source_row_id"] for _, bucket, _ in recent for row in bucket)
                evidence = {"sender_id": sender, "receiver_id": receiver, "currency": currency,
                            "first_hour_inclusive": start, "last_hour_inclusive": hour,
                            "contributing_source_row_ids": related, "aggregate_amount": total,
                            "count": count, "individual_threshold": individual,
                            "aggregate_threshold": aggregate}
                for row in members:
                    outcome.findings.append(Finding(
                        row["source_row_id"], "rolling", total,
                        "The complete rolling window meets the group count and exceeds the aggregate threshold.",
                        evidence, threshold=aggregate,
                    ))
    return outcome


RULES = {
    rule.rule_id: rule for rule in (
        Rule("R01", "Potential duplicate transactions",
             ("sender_id", "receiver_id", "amount", "transaction_type", "simulation_hour"), ("currency",),
             {"enabled": True, "match_fields": ["sender_id", "receiver_id", "amount", "transaction_type", "simulation_hour"]},
             duplicates),
        Rule("R02", "High-value transactions", ("transaction_type", "amount"), ("currency",),
             {"enabled": True, "fixed_thresholds": {}}, high_value),
        Rule("R03", "Balance reconciliation diagnostics", ("transaction_type", "amount"),
             ("sender_id", "receiver_id", "sender_opening_balance", "sender_closing_balance",
              "receiver_opening_balance", "receiver_closing_balance"),
             {"enabled": True, "tolerance": "0.01"}, reconciliation),
        Rule("R04", "Unusual transaction amounts", ("transaction_type", "amount"), ("currency",),
             {"enabled": True, "multiplier": "2.0", "fixed_thresholds": {}}, unusual_amount),
        Rule("R05", "Repeated aggregate payments",
             ("sender_id", "receiver_id", "transaction_type", "amount", "simulation_hour"), ("currency",),
             {"enabled": False, "transaction_types": ["PAYMENT"], "window_hours": 24, "minimum_count": 3,
              "individual_threshold": "0", "aggregate_threshold": None}, repeated_payments),
    )
}


def configure(selected, overrides):
    if not isinstance(overrides, dict) or set(overrides) - set(RULES):
        raise ValueError("Invalid rule configuration.")
    if not selected or len(set(selected)) != len(selected) or set(selected) - set(RULES):
        raise ValueError("Select each known rule at most once.")
    configuration = {}
    for key in selected:
        defaults = RULES[key].defaults
        extra = overrides.get(key, {})
        if not isinstance(extra, dict) or set(extra) - set(defaults):
            raise ValueError(f"{key} has unknown parameters.")
        values = dict(defaults, **extra)
        if type(values["enabled"]) is not bool:
            raise ValueError(f"{key} enabled must be boolean.")
        for field in ("tolerance", "multiplier", "individual_threshold", "aggregate_threshold"):
            if field in values and (values[field] is not None or field != "aggregate_threshold"):
                values[field] = str(decimal_number(values[field]))
        for field in ("window_hours", "minimum_count"):
            if field in values and (type(values[field]) is not int or values[field] < 1):
                raise ValueError(f"{field} must be a positive integer.")
        if key == "R01":
            fields = values["match_fields"]
            if (not isinstance(fields, list) or not all(isinstance(item, str) for item in fields)
                    or "amount" not in fields or len(fields) != len(set(fields))
                    or set(fields) - set(RULES[key].required)):
                raise ValueError("R01 match_fields must be unique canonical matching fields including amount.")
        if key == "R05":
            types = values["transaction_types"]
            if not isinstance(types, list) or not types or any(not isinstance(item, str) or not item for item in types):
                raise ValueError("R05 transaction_types must be a nonempty list of transaction types.")
        if "fixed_thresholds" in values:
            thresholds = values["fixed_thresholds"]
            if not isinstance(thresholds, dict) or any(not isinstance(kind, str) or not kind for kind in thresholds):
                raise ValueError("Fixed thresholds must be mapped by transaction type.")
            values["fixed_thresholds"] = {kind: str(decimal_number(value)) for kind, value in thresholds.items()}
        configuration[key] = values
    return configuration
