"""Read-only PaySim EDA, audit threshold research, and retrospective label analysis."""

import argparse
from decimal import Decimal
from hashlib import file_digest
import json
from pathlib import Path
import re
from time import perf_counter

import numpy as np
import pandas as pd
import yaml
from sqlalchemy import text

from src.database import ROOT, database_engine
from src.eda_plots import make_figures
from src.paysim_balances import RECEIVER_SIGNS, SENDER_SIGNS

REPORTS = ROOT / "data/reports/eda"
WORKING = ROOT / "data/processed/working_transactions.csv"
BALANCES = [f"{side}_{time}_balance" for side in ("sender", "receiver") for time in ("opening", "closing")]
NUMERIC = ["amount", *BALANCES]
FEATURES = ["simulation_hour", "transaction_type", "currency", "sender_id", "receiver_id", *NUMERIC]


def describe(values):
    values = pd.Series(values).dropna().astype(float)
    if values.empty:
        return {"count": 0}
    q1, median, q3, p90, p95, p99 = np.quantile(values, [.25, .5, .75, .90, .95, .99])
    return {
        "count": len(values), "mean": values.mean(), "median": median,
        "stddev": values.std(ddof=1), "minimum": values.min(), "maximum": values.max(),
        "q1": q1, "q3": q3, "iqr": q3 - q1, "skewness": values.skew(),
        "p90": p90, "p95": p95, "p99": p99,
    }


def group_summary(frame, field):
    return frame.groupby(field, sort=True)["amount"].agg(
        rows="size", total_amount="sum", average_amount="mean", median="median"
    )


def threshold_research(features, minimum_group):
    """Uses only transaction types and amounts. Label fields are prohibited."""
    if set(features.columns) != {"transaction_type", "amount"}:
        raise ValueError("Threshold research expects transaction_type and amount only.")
    rows = []
    for kind, group in features.groupby("transaction_type", sort=True):
        values = group["amount"].astype(float)
        stats = describe(values)
        candidates = {"P95": stats["p95"], "P99": stats["p99"]}
        candidates.update({f"IQR {k:.1f}": stats["q3"] + k * stats["iqr"] for k in (1.5, 2, 3)})
        for method, threshold in candidates.items():
            status = ("insufficient_group" if len(values) < minimum_group else
                      "zero_iqr" if method.startswith("IQR") and stats["iqr"] == 0 else "candidate")
            exceeds = int(values.gt(threshold).sum()) if status == "candidate" else None
            rows.append({
                "transaction_type": kind, "method": method, "group_rows": len(values),
                "q1": stats["q1"], "q3": stats["q3"], "iqr": stats["iqr"],
                "threshold": threshold if status == "candidate" else None,
                "exceeds": exceeds, "exceeds_pct": 100 * exceeds / len(values) if exceeds is not None else None,
                "status": status,
            })
    return pd.DataFrame(rows)


def customer_side(frame, side):
    field = "sender_id" if side == "sender" else "receiver_id"
    return frame[field].str.startswith("C", na=False)


def balance_reconciliation(frame, tolerance):
    """Return eligible legs with exact Decimal residuals before float plotting."""
    limit = Decimal(str(tolerance))
    results = []
    for side, mapping in (("sender", SENDER_SIGNS), ("receiver", RECEIVER_SIGNS)):
        opening, closing = (f"{side}_{time}_balance" for time in ("opening", "closing"))
        mask = (customer_side(frame, side) & frame["transaction_type"].isin(mapping)
                & frame[[opening, closing, "amount"]].notna().all(axis=1))
        legs = frame.loc[mask, ["source_row_id", "transaction_type"]].copy()
        legs["side"] = side
        signs = frame.loc[mask, "transaction_type"].map(mapping)
        expected = frame.loc[mask, opening] + frame.loc[mask, "amount"] * signs
        difference = frame.loc[mask, closing] - expected
        legs["expected_closing"] = expected
        legs["observed_closing"] = frame.loc[mask, closing]
        legs["difference"] = difference
        legs["exact"] = difference.eq(0)
        legs["near_nonzero"] = ~legs["exact"] & difference.abs().le(limit)
        legs["outside"] = difference.abs().gt(limit)
        results.append(legs)
    return pd.concat(results, ignore_index=True)


def reconciliation_summary(legs, fields):
    rows = []
    for keys, group in legs.groupby(fields, sort=True):
        values = group["difference"].astype(float)
        row = dict(zip(fields, keys, strict=True))
        row.update(
            applicable=len(group), exact=int(group["exact"].sum()),
            near_nonzero=int(group["near_nonzero"].sum()), outside=int(group["outside"].sum()),
            median_difference=values.median(), minimum_difference=values.min(),
            maximum_difference=values.max(), p95_absolute_difference=values.abs().quantile(.95),
            q1_difference=values.quantile(.25), q3_difference=values.quantile(.75),
        )
        rows.append(row)
    return pd.DataFrame(rows)


def quality_review(frame):
    quality = {
        "missing": frame.isna().sum().to_dict(),
        "python_types": frame.dtypes.astype(str).to_dict(),
        "exact_duplicate_feature_rows_beyond_first": int(frame.duplicated(FEATURES).sum()),
        "duplicate_source_ids": int(frame["source_row_id"].duplicated().sum()),
        "zero_amounts": int(frame["amount"].eq(0).sum()),
        "balances": {},
    }
    for column in BALANCES:
        side = column.split("_")[0]
        available = customer_side(frame, side) & frame[column].notna()
        quality["balances"][column] = {
            "raw_zero": int(frame[column].eq(0).sum()),
            "raw_negative": int(frame[column].lt(0).sum()),
            "customer_values": int(available.sum()),
            "customer_zero": int(frame.loc[available, column].eq(0).sum()),
            "customer_negative": int(frame.loc[available, column].lt(0).sum()),
        }
    accounts = []
    for side in ("sender", "receiver"):
        field = f"{side}_id"
        prefixes = frame[field].str[0].map({"C": "customer", "M": "merchant"}).fillna("other")
        counts = frame.assign(account_kind=prefixes).groupby("account_kind")[field].agg(
            rows="size", unique_accounts="nunique"
        )
        accounts.append(counts.reset_index().assign(side=side))
    return quality, pd.concat(accounts, ignore_index=True)


def read_sql_blocks():
    source = (ROOT / "database/eda_queries.sql").read_text(encoding="utf-8-sig")
    parts = re.split(r"(?m)^-- name: (\w+)\s*$", source)
    return {name: text(query.strip().replace(":'dataset_id'::uuid", "CAST(:dataset_id AS uuid)"))
            for name, query in zip(parts[1::2], parts[2::2], strict=True)}


def verify_sql(frame, tables):
    for index, name in (("transaction_type", "transaction_types"), ("simulation_hour", "hourly")):
        python = group_summary(frame, index)
        sql = tables[name].set_index(index).sort_index()
        if not python["rows"].equals(sql["rows"]) or list(python["total_amount"]) != list(sql["total_amount"]):
            raise ValueError(f"Python and PostgreSQL counts or exact monetary totals differ: {name}")
        np.testing.assert_allclose(python["average_amount"].astype(float), sql["average_amount"].astype(float))
        np.testing.assert_allclose(python["median"].astype(float), sql["median"].astype(float))
    for quantile in ("q1", "q3", "p95", "p99"):
        sql = tables["transaction_types"].set_index("transaction_type")[quantile].sort_index()
        python = frame.groupby("transaction_type")["amount"].apply(lambda values: describe(values)[quantile])
        np.testing.assert_allclose(python, sql)
    if sum(frame["amount"]) != tables["overview"].iloc[0]["total_amount"]:
        raise ValueError("Exact PostgreSQL and Python totals differ.")


def fraud_analysis(connection, dataset_id, frame, legs):
    labels = pd.read_sql(text("""
        SELECT source_row_id, is_fraud, is_flagged_fraud
        FROM evaluation_labels
        WHERE dataset_id = CAST(:dataset_id AS uuid) AND transaction_source_row_id IS NOT NULL
    """), connection, params={"dataset_id": dataset_id})
    joined = frame[["source_row_id", "amount", "transaction_type", "simulation_hour"]].merge(
        labels, on="source_row_id", validate="one_to_one"
    )
    if len(joined) != len(frame):
        raise ValueError("Evaluation label coverage differs from working transaction count.")
    by_type = joined.assign(fraud_amount=joined["amount"].where(joined["is_fraud"], Decimal(0))).groupby(
        "transaction_type"
    ).agg(rows=("amount", "size"), fraud_count=("is_fraud", "sum"), fraud_amount=("fraud_amount", "sum"))
    hourly = joined.groupby("simulation_hour")["is_fraud"].agg(rows="size", fraud_count="sum")
    for data in (by_type, hourly):
        data["fraud_pct"] = 100 * data["fraud_count"] / data["rows"]
    distributions = pd.DataFrame([
        dict(is_fraud=label, **describe(group["amount"])) for label, group in joined.groupby("is_fraud")
    ])
    balances = legs.merge(labels[["source_row_id", "is_fraud"]], on="source_row_id", validate="many_to_one")
    return {
        "fraud_by_type": by_type.reset_index(), "fraud_by_hour": hourly.reset_index(),
        "fraud_amount_distributions": distributions,
        "fraud_balance_reconciliation": reconciliation_summary(balances, ["is_fraud", "side", "transaction_type"]),
    }, {
        "rows": len(joined), "fraud_count": int(joined["is_fraud"].sum()),
        "flagged_count": int(joined["is_flagged_fraud"].sum()), "fraud_pct": 100 * joined["is_fraud"].mean(),
    }, joined[["amount", "is_fraud"]]


def capacity_benchmark(raw, working, frame_bytes, relation_bytes, baseline_rows):
    """Scan raw bytes once; retain only counts and sizes for each proposed range."""
    ranges = [(1, 24), (1, 48), (11, 48), (49, 96)]
    totals = {hours: [0, 0] for hours in ranges}
    start = perf_counter()
    with raw.open("rb") as stream:
        next(stream)
        for line in stream:
            step = int(line.split(b",", 1)[0])
            for hours in ranges:
                if hours[0] <= step <= hours[1]:
                    totals[hours][0] += 1
                    totals[hours][1] += len(line)
    elapsed = perf_counter() - start
    return pd.DataFrame([
        {"start": a, "end": b, "rows": count, "raw_row_bytes": size,
         "projected_pandas_frame_bytes": round(frame_bytes * count / baseline_rows),
         "projected_working_csv_bytes": round(working * count / baseline_rows),
         "projected_pg_relations_bytes": round(relation_bytes * count / baseline_rows),
         "shared_raw_scan_seconds": elapsed}
        for (a, b), (count, size) in totals.items()
    ])


def run(output, dataset_id=None):
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    options = config["eda"]
    engine = database_engine()
    started = perf_counter()
    try:
        with engine.connect() as connection, connection.begin():
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            if dataset_id is None:
                with WORKING.open("rb") as stream:
                    digest = file_digest(stream, "sha256").hexdigest()
                dataset_id = str(connection.execute(text(
                    "SELECT dataset_id FROM datasets WHERE source_sha256 = :digest AND source_kind = 'paysim'"
                ), {"digest": digest}).scalar_one())
            params = {"dataset_id": dataset_id}
            blocks = read_sql_blocks()
            sql_types = pd.read_sql(text("""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'clean_transactions'
                ORDER BY ordinal_position
            """), connection)
            overview = pd.read_sql(blocks.pop("overview"), connection, params=params, coerce_float=False)
            if overview.iloc[0]["rows"] != options["expected_rows"]:
                raise ValueError("Loaded PaySim development dataset count differs from config.yaml.")
            frame = pd.read_sql(text("""
                SELECT * FROM clean_transactions WHERE dataset_id = CAST(:dataset_id AS uuid)
                ORDER BY source_row_id COLLATE "C"
            """), connection, params=params, coerce_float=False)
            tables = {"overview": overview, "sql_types": sql_types}
            for name, query in blocks.items():
                tables[name] = pd.read_sql(query, connection, params=params, coerce_float=False)
            verify_sql(frame, tables)
            quality, tables["account_kinds"] = quality_review(frame)
            numeric = frame[NUMERIC].astype(float)
            for field in BALANCES:
                numeric[field] = numeric[field].where(customer_side(frame, field.split("_")[0]))
            tables["distributions"] = pd.DataFrame([dict(field=field, **describe(numeric[field])) for field in NUMERIC])
            tables["pearson"] = numeric.corr().rename_axis("field").reset_index()
            tables["spearman"] = numeric.corr(method="spearman").rename_axis("field").reset_index()
            tables["correlation_pair_counts"] = (
                numeric.notna().astype("int64").T.dot(numeric.notna().astype("int64"))
                .rename_axis("field").reset_index()
            )
            tables["thresholds"] = threshold_research(frame[["transaction_type", "amount"]], options["minimum_threshold_group"])
            legs = balance_reconciliation(frame, options["balance_tolerance"])
            tables["balance_reconciliation"] = reconciliation_summary(legs, ["side", "transaction_type"])
            tables["balance_legs"] = legs
            tables["repeated_payment_candidates"] = repeated_payment_candidates(tables["repeated_payments"])
            tables["account_concentration"] = account_concentration(tables["accounts"])
            for rank in ("value_rank", "frequency_rank"):
                tables[f"top_20_accounts_by_{rank.removesuffix('_rank')}"] = (
                    tables["accounts"].loc[lambda data: data[rank].le(20)].sort_values(["side", rank])
                )
            working_bytes = WORKING.stat().st_size + WORKING.with_name("working_evaluation_labels.csv").stat().st_size
            relation_bytes = connection.execute(text("""
                SELECT pg_total_relation_size('transactions') + pg_total_relation_size('evaluation_labels')
            """)).scalar_one()
            frame_bytes = int(frame.memory_usage(deep=True).sum())
            # The retrospective branch runs only after all label-free thresholds are computed.
            retrospective, fraud, labeled_amounts = fraud_analysis(connection, dataset_id, frame, legs)
            tables.update(retrospective)
    finally:
        engine.dispose()
    tables["capacity"] = capacity_benchmark(
        ROOT / config["source_csv"], working_bytes, frame_bytes, relation_bytes, len(frame)
    )
    (output / "tables").mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(output / "tables" / f"{name}.csv", index=False)
    figures = make_figures(output / "figures", frame, numeric, labeled_amounts, tables, options)
    summary = {
        "dataset_id": dataset_id, "simulation_hours": [int(frame["simulation_hour"].min()),
                                                        int(frame["simulation_hour"].max())],
        "rows": len(frame), "total_amount": str(overview.iloc[0]["total_amount"]), "currency": None,
        "quality": quality, "balance_tolerance": options["balance_tolerance"],
        "fraud_retrospective": fraud, "sql_cross_checks": "passed", "sql_blocks_executed": ["overview", *blocks],
        "benchmark_baseline": {"pandas_frame_bytes": frame_bytes, "postgres_relation_bytes": relation_bytes,
                               "working_csv_bytes": working_bytes},
        "tables": list(tables), "figures": figures, "elapsed_seconds": perf_counter() - started,
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False, default=str) + "\n",
                                         encoding="utf-8")
    return summary


def repeated_payment_candidates(pairs):
    rows = []
    for minimum_count in (2, 3, 5):
        totals = pairs.loc[pairs["rows"].ge(minimum_count), "total_amount"].astype(float)
        candidate = len(totals) >= 100
        p99 = totals.quantile(.99) if candidate else None
        rows.append({
            "minimum_payments": minimum_count, "observed_groups": len(totals),
            "aggregate_p99": p99,
            "groups_above_aggregate_p99": int(totals.gt(p99).sum()) if candidate else None,
            "status": "exploratory_candidate" if candidate else "insufficient_groups",
        })
    return pd.DataFrame(rows)


def account_concentration(accounts):
    rows = []
    for side, group in accounts.groupby("side", sort=True):
        item = {"side": side, "unique": len(group), "repeated": int(group["rows"].gt(1).sum()),
                "maximum_frequency": int(group["rows"].max()),
                "top_10_share_pct": float(group.loc[group["value_rank"].le(10), "share_pct"].sum()),
                "top_20_share_pct": float(group.loc[group["value_rank"].le(20), "share_pct"].sum()),
                "value_hhi_0_to_10000": float((group["share_pct"].astype(float) ** 2).sum())}
        rows.append(item)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPORTS)
    args = parser.parse_args()
    summary = run(args.output)
    print(f"Analyzed {summary['rows']:,} rows in {summary['elapsed_seconds']:.2f} seconds.")
    print(args.output / "summary.json")


if __name__ == "__main__":
    main()
