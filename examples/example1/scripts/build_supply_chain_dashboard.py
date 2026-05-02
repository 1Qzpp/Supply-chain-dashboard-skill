from __future__ import annotations

import csv
import json
import math
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PROJECT_DIR / "data" / "raw" / "raw_supply_chain_data.csv"

RENAME_MAP = {
    "lead_times": "lead_times_days",
    "lead_time": "supplier_lead_time_days",
    "shipping_times": "shipping_time_days",
    "manufacturing_lead_time": "manufacturing_lead_time_days",
    "defect_rates": "defect_rate_pct",
}

NUMERIC_COLUMNS = {
    "price",
    "availability",
    "number_of_products_sold",
    "revenue_generated",
    "stock_levels",
    "lead_times_days",
    "order_quantities",
    "shipping_time_days",
    "shipping_costs",
    "supplier_lead_time_days",
    "production_volumes",
    "manufacturing_lead_time_days",
    "manufacturing_costs",
    "defect_rate_pct",
    "costs",
}

TITLE_CASE_COLUMNS = {
    "product_type",
    "customer_demographics",
    "shipping_carriers",
    "supplier_name",
    "location",
    "inspection_results",
    "transportation_modes",
    "routes",
}

RISK_FEATURES = [
    "revenue_generated",
    "estimated_contribution_profit",
    "cost_to_revenue_ratio",
    "stock_to_sales_ratio",
    "inventory_turnover_proxy",
    "lead_time_total_proxy_days",
    "defect_rate_pct",
    "shipping_costs",
    "supply_risk_score",
]


def to_snake_case(value: object) -> str:
    text = str(value).strip()
    text = re.sub(r"[^0-9a-zA-Z]+", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_").lower()


def to_float(value: object) -> float:
    text = "" if value is None else str(value).strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * pct
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def min_max(values: list[float]) -> list[float]:
    if not values:
        return []
    low = min(values)
    high = max(values)
    if math.isclose(low, high):
        return [0.0 for _ in values]
    return [(value - low) / (high - low) for value in values]


def money(value: float) -> str:
    return f"${value:,.0f}"


def inventory_health(stock_to_sales_ratio: float) -> str:
    if stock_to_sales_ratio < 0.05:
        return "Critical"
    if stock_to_sales_ratio < 0.12:
        return "Low"
    if stock_to_sales_ratio < 0.30:
        return "Healthy"
    return "Overstock"


def risk_band(score: float) -> str:
    if score >= 70:
        return "High"
    if score >= 55:
        return "Watch"
    return "Stable"


def read_rows(source: Path) -> tuple[list[dict[str, object]], list[str], list[str]]:
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        original_columns = reader.fieldnames or []
        normalized_columns = [RENAME_MAP.get(to_snake_case(col), to_snake_case(col)) for col in original_columns]
        rows: list[dict[str, object]] = []
        for raw_row in reader:
            row: dict[str, object] = {}
            for original, normalized in zip(original_columns, normalized_columns):
                value = raw_row.get(original, "")
                if normalized in NUMERIC_COLUMNS:
                    row[normalized] = to_float(value)
                else:
                    text = str(value).strip()
                    if normalized == "sku":
                        row[normalized] = text.upper()
                    elif normalized in TITLE_CASE_COLUMNS:
                        row[normalized] = text.title()
                    else:
                        row[normalized] = text
            rows.append(row)
    return rows, original_columns, normalized_columns


def enrich_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    for row in rows:
        revenue = float(row.get("revenue_generated", 0))
        sold = float(row.get("number_of_products_sold", 0))
        stock = float(row.get("stock_levels", 0))
        availability = float(row.get("availability", 0))
        logistics_cost = float(row.get("costs", 0))
        manufacturing_cost = float(row.get("manufacturing_costs", 0))
        shipping_cost = float(row.get("shipping_costs", 0))
        defect_rate = float(row.get("defect_rate_pct", 0))
        lead_times = float(row.get("lead_times_days", 0))
        shipping_time = float(row.get("shipping_time_days", 0))
        manufacturing_lead_time = float(row.get("manufacturing_lead_time_days", 0))
        inspection = str(row.get("inspection_results", ""))

        total_cost = logistics_cost + manufacturing_cost + shipping_cost
        stock_to_sales = safe_div(stock, max(sold, 1))
        turnover_proxy = safe_div(sold, max(stock, 1))
        row["estimated_profit"] = round(revenue - logistics_cost, 4)
        row["estimated_contribution_profit"] = round(revenue - total_cost, 4)
        row["estimated_margin_pct"] = round(safe_div(revenue - total_cost, max(revenue, 1)) * 100, 4)
        row["cost_to_revenue_ratio"] = round(safe_div(total_cost, max(revenue, 1)), 4)
        row["revenue_per_unit_reported"] = round(safe_div(revenue, max(sold, 1)), 4)
        row["inventory_gap"] = round(availability - stock, 4)
        row["stock_to_sales_ratio"] = round(stock_to_sales, 4)
        row["inventory_turnover_proxy"] = round(turnover_proxy, 4)
        row["stockout_risk_flag"] = int(stock_to_sales < 0.12)
        row["inventory_health"] = inventory_health(stock_to_sales)
        row["lead_time_total_proxy_days"] = round(lead_times + shipping_time + manufacturing_lead_time, 4)
        row["inspection_score"] = {"Pass": 1.0, "Pending": 0.5, "Fail": 0.0}.get(inspection, 0.5)
        row["quality_pass_flag"] = int(inspection == "Pass")
        row["quality_fail_flag"] = int(inspection == "Fail")
        row["quality_pending_flag"] = int(inspection == "Pending")
        row["defect_volume_proxy"] = round(sold * defect_rate / 100.0, 4)
        row["perfect_order_proxy_flag"] = int(inspection == "Pass" and stock_to_sales >= 0.05)

    components = {
        "low_stock": [1 - value for value in min_max([float(row["stock_to_sales_ratio"]) for row in rows])],
        "lead_time": min_max([float(row["lead_time_total_proxy_days"]) for row in rows]),
        "defect": min_max([float(row.get("defect_rate_pct", 0)) for row in rows]),
        "shipping_cost": min_max([float(row.get("shipping_costs", 0)) for row in rows]),
        "inspection": [1 - float(row.get("inspection_score", 0.5)) for row in rows],
    }
    weights = {"low_stock": 0.35, "lead_time": 0.20, "defect": 0.20, "shipping_cost": 0.10, "inspection": 0.15}
    for index, row in enumerate(rows):
        score = sum(components[name][index] * weights[name] for name in weights) / sum(weights.values()) * 100
        row["supply_risk_score"] = round(score, 4)
        row["risk_band"] = risk_band(score)

    add_anomaly_flags(rows)
    add_operating_segments(rows)
    add_supplier_fields(rows)
    add_action_fields(rows)
    return rows


def add_anomaly_flags(rows: list[dict[str, object]]) -> None:
    bounds: dict[str, tuple[float, float]] = {}
    for column in RISK_FEATURES[:-1]:
        values = [float(row.get(column, 0)) for row in rows]
        q1 = percentile(values, 0.25)
        q3 = percentile(values, 0.75)
        iqr = q3 - q1
        bounds[column] = (q1 - 1.5 * iqr, q3 + 1.5 * iqr)

    for row in rows:
        reasons = []
        for column, (low, high) in bounds.items():
            value = float(row.get(column, 0))
            if value < low or value > high:
                reasons.append(column)
        row["anomaly_flag"] = int(bool(reasons))
        row["anomaly_reasons"] = "; ".join(reasons)


def add_operating_segments(rows: list[dict[str, object]]) -> None:
    for row in rows:
        stock_ratio = float(row.get("stock_to_sales_ratio", 0))
        cost_ratio = float(row.get("cost_to_revenue_ratio", 0))
        defect_rate = float(row.get("defect_rate_pct", 0))
        risk = float(row.get("supply_risk_score", 0))
        if risk >= 70:
            segment = "Priority Recovery"
        elif stock_ratio < 0.12:
            segment = "Replenishment Focus"
        elif cost_ratio >= 0.18:
            segment = "Cost Control"
        elif defect_rate >= 3:
            segment = "Quality Watch"
        else:
            segment = "Stable Flow"
        row["operational_segment"] = segment


def add_supplier_fields(rows: list[dict[str, object]]) -> None:
    supplier_rows: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        supplier_rows[str(row.get("supplier_name", "Unassigned"))].append(row)

    supplier_summary = {}
    for supplier, items in supplier_rows.items():
        supplier_summary[supplier] = {
            "revenue": sum(float(row.get("revenue_generated", 0)) for row in items),
            "avg_risk": safe_div(sum(float(row.get("supply_risk_score", 0)) for row in items), len(items)),
            "fail_rate_pct": safe_div(sum(int(row.get("quality_fail_flag", 0)) for row in items), len(items)) * 100,
            "pending_rate_pct": safe_div(sum(int(row.get("quality_pending_flag", 0)) for row in items), len(items)) * 100,
            "avg_lead_time": safe_div(sum(float(row.get("lead_time_total_proxy_days", 0)) for row in items), len(items)),
            "low_stock_count": sum(int(float(row.get("stock_to_sales_ratio", 0)) < 0.12) for row in items),
        }

    for row in rows:
        summary = supplier_summary[str(row.get("supplier_name", "Unassigned"))]
        row["supplier_revenue"] = round(summary["revenue"], 4)
        row["supplier_avg_risk"] = round(summary["avg_risk"], 4)
        row["supplier_fail_rate_pct"] = round(summary["fail_rate_pct"], 4)
        row["supplier_pending_rate_pct"] = round(summary["pending_rate_pct"], 4)
        row["supplier_avg_lead_time_days"] = round(summary["avg_lead_time"], 4)
        row["supplier_low_stock_count"] = summary["low_stock_count"]
        if summary["avg_risk"] >= 68 or summary["fail_rate_pct"] >= 45:
            action = "supplier remediation"
        elif summary["pending_rate_pct"] >= 40:
            action = "quality closure"
        elif summary["low_stock_count"] >= 8:
            action = "replenishment cadence review"
        else:
            action = "monitor"
        row["supplier_recommended_action"] = action


def add_action_fields(rows: list[dict[str, object]]) -> None:
    revenue_p50 = percentile([float(row.get("revenue_generated", 0)) for row in rows], 0.50)
    cost_ratio_p75 = percentile([float(row.get("cost_to_revenue_ratio", 0)) for row in rows], 0.75)
    location_revenue = group_sum(rows, "location", "revenue_generated")
    top_locations = {item["name"] for item in location_revenue[:2]}

    for row in rows:
        actions: list[str] = []
        score = 0
        if float(row.get("stock_to_sales_ratio", 0)) < 0.12:
            score += 30
            if float(row.get("revenue_generated", 0)) >= revenue_p50:
                score += 10
            actions.append("replenish")
        if str(row.get("inspection_results", "")).lower() == "fail":
            score += 25
            actions.append("quality review")
        elif str(row.get("inspection_results", "")).lower() == "pending":
            score += 18
            actions.append("quality closure")
        if float(row.get("supply_risk_score", 0)) >= 60:
            score += 20
            actions.append("supplier review")
        if float(row.get("cost_to_revenue_ratio", 0)) >= cost_ratio_p75:
            score += 12
            actions.append("transport cost review")
        if str(row.get("location", "")) in top_locations and float(row.get("stock_to_sales_ratio", 0)) < 0.12:
            score += 10
            actions.append("regional protection")

        row["action_priority_score"] = score
        row["recommended_action"] = ", ".join(dict.fromkeys(actions)) if actions else "monitor"


def duplicate_count(rows: list[dict[str, object]]) -> int:
    seen = set()
    duplicates = 0
    for row in rows:
        key = json.dumps(row, sort_keys=True, ensure_ascii=False)
        duplicates += int(key in seen)
        seen.add(key)
    return duplicates


def group_sum(rows: list[dict[str, object]], group: str, value: str) -> list[dict[str, object]]:
    grouped: dict[str, float] = defaultdict(float)
    for row in rows:
        grouped[str(row.get(group, "Unassigned"))] += float(row.get(value, 0))
    return [{"name": key, "value": round(amount, 4)} for key, amount in sorted(grouped.items(), key=lambda item: item[1], reverse=True)]


def group_avg(rows: list[dict[str, object]], group: str, value: str) -> list[dict[str, object]]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get(group, "Unassigned"))].append(float(row.get(value, 0)))
    return [
        {"name": key, "value": round(safe_div(sum(values), len(values)), 4), "count": len(values)}
        for key, values in sorted(grouped.items(), key=lambda item: safe_div(sum(item[1]), len(item[1])), reverse=True)
    ]


def count_by(rows: list[dict[str, object]], field: str) -> dict[str, int]:
    return dict(Counter(str(row.get(field, "Unassigned")) for row in rows))


def build_quality_report(rows: list[dict[str, object]], original_columns: list[str], normalized_columns: list[str]) -> dict[str, object]:
    missing_values = 0
    for row in rows:
        for column in normalized_columns:
            if row.get(column) in ("", None):
                missing_values += 1

    return {
        "source": {"rows": len(rows), "columns": len(original_columns), "original_columns": original_columns},
        "cleaned": {
            "rows": len(rows),
            "columns": len(rows[0]) if rows else 0,
            "normalized_columns": normalized_columns,
            "missing_values": missing_values,
            "duplicate_rows": duplicate_count(rows),
        },
        "field_detection": {
            "date_fields": [],
            "geography_field": "location",
            "sku_field": "sku",
            "category_field": "product_type",
            "supplier_field": "supplier_name",
            "transport_fields": ["transportation_modes", "routes", "shipping_carriers"],
            "quality_fields": ["inspection_results", "defect_rate_pct"],
        },
        "cleaning_actions": [
            "Normalized source columns to snake_case and preserved a raw CSV copy.",
            "Kept similarly named lead-time fields separate instead of forcing a merge.",
            "Preserved source-provided revenue_generated as the authoritative revenue field.",
            "Added inventory, quality, cost, margin, exposure, risk, anomaly, supplier, and action-priority fields.",
        ],
        "source_limitations": [
            "No reliable date field exists, so time trend, seasonality, forecasting, and time-based late-rate tracking are not shown.",
            "No delivery status or order completeness field exists, so actual on-time delivery and actual perfect order rate are not claimed.",
            "No verified supervised target variable exists; prediction models are documented as unsupported rather than invented.",
            "The map is a schematic city operations drill-down based on location names, not an exact geographic boundary file.",
            "Source-provided revenue_generated is used as reported and is not recomputed from price multiplied by quantity.",
        ],
    }


def supplier_management(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    suppliers: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        suppliers[str(row.get("supplier_name", "Unassigned"))].append(row)

    result = []
    for supplier, items in suppliers.items():
        result.append(
            {
                "supplier": supplier,
                "records": len(items),
                "revenue": round(sum(float(row.get("revenue_generated", 0)) for row in items), 4),
                "avg_risk": round(safe_div(sum(float(row.get("supply_risk_score", 0)) for row in items), len(items)), 4),
                "fail_rate_pct": round(safe_div(sum(int(row.get("quality_fail_flag", 0)) for row in items), len(items)) * 100, 4),
                "pending_rate_pct": round(safe_div(sum(int(row.get("quality_pending_flag", 0)) for row in items), len(items)) * 100, 4),
                "avg_lead_time": round(safe_div(sum(float(row.get("lead_time_total_proxy_days", 0)) for row in items), len(items)), 4),
                "low_stock_count": sum(int(float(row.get("stock_to_sales_ratio", 0)) < 0.12) for row in items),
                "recommended_action": items[0].get("supplier_recommended_action", "monitor"),
            }
        )
    return sorted(result, key=lambda item: (item["avg_risk"], item["fail_rate_pct"], item["revenue"]), reverse=True)


def route_carrier_heatmap(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row.get("routes", "Unassigned")), str(row.get("shipping_carriers", "Unassigned")))].append(row)
    result = []
    for (route, carrier), items in grouped.items():
        result.append(
            {
                "route": route,
                "carrier": carrier,
                "records": len(items),
                "avg_cost_to_revenue_ratio": round(safe_div(sum(float(row.get("cost_to_revenue_ratio", 0)) for row in items), len(items)), 4),
                "avg_shipping_cost": round(safe_div(sum(float(row.get("shipping_costs", 0)) for row in items), len(items)), 4),
                "avg_margin_pct": round(safe_div(sum(float(row.get("estimated_margin_pct", 0)) for row in items), len(items)), 4),
            }
        )
    return sorted(result, key=lambda item: item["avg_cost_to_revenue_ratio"], reverse=True)


def transport_modes(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("transportation_modes", "Unassigned"))].append(row)
    result = []
    for mode, items in grouped.items():
        result.append(
            {
                "mode": mode,
                "records": len(items),
                "revenue": round(sum(float(row.get("revenue_generated", 0)) for row in items), 4),
                "avg_cost_to_revenue_ratio": round(safe_div(sum(float(row.get("cost_to_revenue_ratio", 0)) for row in items), len(items)), 4),
                "avg_margin_pct": round(safe_div(sum(float(row.get("estimated_margin_pct", 0)) for row in items), len(items)), 4),
                "avg_shipping_cost": round(safe_div(sum(float(row.get("shipping_costs", 0)) for row in items), len(items)), 4),
            }
        )
    return sorted(result, key=lambda item: item["avg_cost_to_revenue_ratio"], reverse=True)


def location_profiles(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("location", "Unassigned"))].append(row)
    result = []
    for location, items in grouped.items():
        result.append(
            {
                "location": location,
                "records": len(items),
                "revenue": round(sum(float(row.get("revenue_generated", 0)) for row in items), 4),
                "low_stock_count": sum(int(float(row.get("stock_to_sales_ratio", 0)) < 0.12) for row in items),
                "fail_count": sum(int(row.get("quality_fail_flag", 0)) for row in items),
                "pending_count": sum(int(row.get("quality_pending_flag", 0)) for row in items),
                "avg_risk": round(safe_div(sum(float(row.get("supply_risk_score", 0)) for row in items), len(items)), 4),
            }
        )
    return sorted(result, key=lambda item: item["revenue"], reverse=True)


def build_evidence(rows: list[dict[str, object]]) -> dict[str, object]:
    low_stock = [row for row in rows if float(row.get("stock_to_sales_ratio", 0)) < 0.12]
    fail = [row for row in rows if str(row.get("inspection_results", "")).lower() == "fail"]
    pending = [row for row in rows if str(row.get("inspection_results", "")).lower() == "pending"]
    high_supplier_risk = [row for row in rows if float(row.get("supplier_avg_risk", 0)) >= 65 or float(row.get("supply_risk_score", 0)) >= 60]
    anomaly = [row for row in rows if int(row.get("anomaly_flag", 0)) == 1]
    priorities = sorted(rows, key=lambda row: (float(row.get("action_priority_score", 0)), float(row.get("revenue_generated", 0))), reverse=True)

    insights = build_insights(rows, low_stock, fail, pending, high_supplier_risk, anomaly)
    return {
        "descriptive_operations_analytics": {
            "revenue_by_product": group_sum(rows, "product_type", "revenue_generated"),
            "revenue_by_location": group_sum(rows, "location", "revenue_generated"),
            "supplier_risk": group_avg(rows, "supplier_name", "supply_risk_score"),
            "inspection_distribution": count_by(rows, "inspection_results"),
            "inventory_health_distribution": count_by(rows, "inventory_health"),
            "operational_segment_distribution": count_by(rows, "operational_segment"),
        },
        "revenue_exposure": {
            "low_stock_records": len(low_stock),
            "low_stock_revenue_exposure": round(sum(float(row.get("revenue_generated", 0)) for row in low_stock), 4),
            "inspection_fail_records": len(fail),
            "inspection_fail_revenue_exposure": round(sum(float(row.get("revenue_generated", 0)) for row in fail), 4),
            "pending_quality_records": len(pending),
            "pending_quality_revenue_exposure": round(sum(float(row.get("revenue_generated", 0)) for row in pending), 4),
            "high_risk_supplier_records": len(high_supplier_risk),
            "high_risk_supplier_revenue_exposure": round(sum(float(row.get("revenue_generated", 0)) for row in high_supplier_risk), 4),
            "anomaly_records": len(anomaly),
            "anomaly_revenue_exposure": round(sum(float(row.get("revenue_generated", 0)) for row in anomaly), 4),
        },
        "supplier_management": supplier_management(rows),
        "transport_modes": transport_modes(rows),
        "route_carrier_heatmap": route_carrier_heatmap(rows),
        "location_profiles": location_profiles(rows),
        "priority_actions": [
            {
                "sku": row.get("sku", ""),
                "product_type": row.get("product_type", ""),
                "location": row.get("location", ""),
                "supplier_name": row.get("supplier_name", ""),
                "revenue_generated": row.get("revenue_generated", 0),
                "inventory_health": row.get("inventory_health", ""),
                "inspection_results": row.get("inspection_results", ""),
                "supply_risk_score": row.get("supply_risk_score", 0),
                "action_priority_score": row.get("action_priority_score", 0),
                "recommended_action": row.get("recommended_action", ""),
                "anomaly_reasons": row.get("anomaly_reasons", ""),
            }
            for row in priorities[:20]
        ],
        "operating_insights": insights,
        "model_applicability": {
            "prediction_status": "unsupported_without_verified_target",
            "method": "descriptive operations analysis, transparent scoring, segmentation, and anomaly review",
            "leakage_check": [
                "Current dashboard scoring uses operating fields for triage and does not claim future prediction.",
                "No future demand, actual late-delivery, actual order-failure, or stockout outcome target is present.",
                "If prediction is added later, every feature must be confirmed as available at decision time.",
            ],
        },
    }


def build_insights(
    rows: list[dict[str, object]],
    low_stock: list[dict[str, object]],
    fail: list[dict[str, object]],
    pending: list[dict[str, object]],
    high_supplier_risk: list[dict[str, object]],
    anomaly: list[dict[str, object]],
) -> list[str]:
    product_revenue = group_sum(rows, "product_type", "revenue_generated")
    location_revenue = group_sum(rows, "location", "revenue_generated")
    supplier_rank = supplier_management(rows)
    transport_rank = transport_modes(rows)
    insights = []
    if product_revenue:
        top = product_revenue[0]
        insights.append(f"{top['name']} is the largest revenue category at {money(top['value'])}; protect its replenishment and quality workflow first.")
    if low_stock:
        low_rev = sum(float(row.get("revenue_generated", 0)) for row in low_stock)
        insights.append(f"Low and critical inventory records expose {money(low_rev)} of revenue across {len(low_stock)} records; prioritize high-revenue low-stock SKUs.")
    if fail or pending:
        fail_rev = sum(float(row.get("revenue_generated", 0)) for row in fail)
        pending_rev = sum(float(row.get("revenue_generated", 0)) for row in pending)
        insights.append(f"Quality workflow is material: Fail exposes {money(fail_rev)} and Pending exposes {money(pending_rev)}; Pending should be treated as unresolved risk.")
    if supplier_rank:
        supplier = supplier_rank[0]
        insights.append(f"{supplier['supplier']} is the top remediation candidate with average risk {supplier['avg_risk']:.1f}, fail rate {supplier['fail_rate_pct']:.1f}%, and action '{supplier['recommended_action']}'.")
    if location_revenue:
        city = location_revenue[0]
        insights.append(f"{city['name']} leads city revenue at {money(city['value'])}; use city drill-down to protect service and inventory in that region.")
    if transport_rank:
        mode = transport_rank[0]
        insights.append(f"{mode['mode']} has the highest average cost-to-revenue ratio at {mode['avg_cost_to_revenue_ratio']:.1%}; review lane and carrier economics before renegotiation.")
    if anomaly:
        insights.append(f"{len(anomaly)} records are flagged for exception review; they are investigation queues, not records to delete.")
    return insights[:6]


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        return
    fieldnames: list[str] = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                fieldnames.append(key)
                seen.add(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def has_value(rows: list[dict[str, object]], field: str) -> bool:
    return any(row.get(field) not in (None, "") for row in rows)


def dashboard_theme_title(rows: list[dict[str, object]]) -> str:
    has_inventory = has_value(rows, "stock_levels") or has_value(rows, "inventory_health")
    has_quality = has_value(rows, "inspection_results") or has_value(rows, "defect_rate_pct")
    has_supplier = has_value(rows, "supplier_name")
    has_transport = has_value(rows, "transportation_modes") or has_value(rows, "shipping_carriers") or has_value(rows, "routes")
    has_region = has_value(rows, "location")
    low_exposure = sum(float(row.get("revenue_generated", 0)) for row in rows if float(row.get("stock_to_sales_ratio", 0)) < 0.12)
    quality_exposure = sum(
        float(row.get("revenue_generated", 0))
        for row in rows
        if str(row.get("inspection_results", "")) in {"Fail", "Pending"}
    )
    supplier_exposure = sum(
        float(row.get("revenue_generated", 0))
        for row in rows
        if float(row.get("supplier_avg_risk", 0)) >= 65 or float(row.get("supply_risk_score", 0)) >= 60
    )

    title = "供应链运营风险与行动优先级看板"
    if has_transport and not has_inventory and not has_quality:
        title = "供应链运输成本与路线效率看板"
    if has_region and has_inventory and low_exposure >= quality_exposure:
        title = "区域收入暴露与补货优先级看板"
    if has_inventory and not has_quality:
        title = "SKU 补货压力与库存健康看板"
    if has_quality and quality_exposure > low_exposure:
        title = "质量闭环与供应风险看板"
    if has_supplier and supplier_exposure >= max(low_exposure, quality_exposure):
        title = "供应商风险与履约质量分析看板"
    if has_inventory and has_quality and has_supplier and supplier_exposure < max(low_exposure, quality_exposure) * 1.2:
        title = "供应链库存、质量与供应商风险分析看板"
    if has_inventory and has_quality and has_supplier and has_transport:
        title = "供应链运营风险与成本控制看板"
    return title


def build_html(records: list[dict[str, object]], quality: dict[str, object], evidence: dict[str, object]) -> str:
    records_json = json.dumps(records, ensure_ascii=False, separators=(",", ":"))
    quality_json = json.dumps(quality, ensure_ascii=False, separators=(",", ":"))
    evidence_json = json.dumps(evidence, ensure_ascii=False, separators=(",", ":"))
    initial_title = dashboard_theme_title(records)
    html = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>__DASHBOARD_TITLE__</title>
  <style>
    :root {
      --bg: #f3f4f6;
      --panel: #ffffff;
      --text: #111827;
      --muted: #5b6472;
      --line: #d8dde6;
      --dark: #161616;
      --gold: #f2c811;
      --blue: #2563eb;
      --teal: #0f9f9f;
      --orange: #ea580c;
      --red: #dc2626;
      --green: #15803d;
      --purple: #6d5bd0;
      --radius: 8px;
      --shadow: 0 10px 24px rgba(15, 23, 42, 0.08);
    }
    * { box-sizing: border-box; }
    body { margin: 0; background: var(--bg); color: var(--text); font-family: "Segoe UI", "Microsoft YaHei", Arial, sans-serif; letter-spacing: 0; }
    .appbar { padding: 15px 22px 14px; background: var(--dark); color: #fff; border-bottom: 4px solid var(--gold); }
    .appbar h1 { margin: 0; max-width: 980px; font-size: 23px; line-height: 1.22; }
    .page { max-width: 1520px; margin: 0 auto; padding: 16px 18px 30px; }
    .panel { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 14px; min-width: 0; }
    .panel h2, .panel h3 { margin: 0; line-height: 1.25; }
    .panel h2 { font-size: 17px; }
    .panel h3 { font-size: 14px; }
    .panel p { margin: 6px 0 0; color: var(--muted); font-size: 12px; line-height: 1.5; }
    .tabs { display: inline-flex; gap: 6px; margin-bottom: 12px; padding: 4px; background: #e7ebf2; border: 1px solid #d8dde6; border-radius: 8px; }
    .tab-button { width: auto; min-height: 32px; border: 0; border-radius: 6px; padding: 6px 14px; background: transparent; color: #334155; }
    .tab-button.active { background: #111827; color: #fff; }
    .page-view { display: none; }
    .page-view.active { display: block; }
    .overview-grid { display: grid; grid-template-columns: minmax(320px, 0.82fr) minmax(560px, 1.38fr) minmax(360px, 1fr); grid-template-areas: "summary kpis actions" "mix kpis actions" "visuals visuals actions"; gap: 12px; align-items: start; }
    .overview-summary { grid-area: summary; }
    .overview-kpis { grid-area: kpis; }
    .overview-actions { grid-area: actions; }
    .overview-mix { grid-area: mix; }
    .overview-visuals { grid-area: visuals; display: grid; grid-template-columns: repeat(4, minmax(210px, 1fr)); gap: 12px; }
    .summary-list { margin: 10px 0 0; padding-left: 20px; }
    .summary-list li { margin-bottom: 8px; color: #1f2937; font-size: 13px; line-height: 1.45; }
    .risk-cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-top: 10px; }
    .risk-card { border: 1px solid #e5e7eb; border-radius: 6px; padding: 10px; background: #f8fafc; }
    .risk-card span { display: block; color: var(--muted); font-size: 11px; font-weight: 800; }
    .risk-card strong { display: block; margin-top: 5px; font-size: 16px; }
    .overview-mix .risk-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .focus-grid { display: grid; grid-template-columns: minmax(360px, 1fr) minmax(360px, 1fr); gap: 12px; margin-bottom: 12px; }
    .filters { display: grid; grid-template-columns: repeat(8, minmax(112px, 1fr)) 94px; gap: 10px; align-items: end; margin-bottom: 12px; }
    label { display: grid; gap: 4px; color: var(--muted); font-size: 11px; font-weight: 700; }
    select, button { width: 100%; min-height: 32px; border: 1px solid #cbd5e1; border-radius: 6px; background: #fff; color: var(--text); padding: 5px 8px; font: inherit; }
    button { cursor: pointer; font-weight: 700; background: #111827; color: #fff; }
    .scope-strip { display: flex; flex-wrap: wrap; gap: 8px; margin: -4px 0 12px; }
    .scope-chip { display: inline-flex; align-items: center; min-height: 28px; border: 1px solid #dbe3ee; border-radius: 999px; background: #fff; padding: 4px 11px; color: #334155; font-size: 12px; font-weight: 750; box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04); }
    .kpis { display: grid; grid-template-columns: repeat(6, minmax(142px, 1fr)); gap: 12px; margin-bottom: 12px; }
    .kpi { border-top: 4px solid var(--accent, var(--blue)); }
    .kpi .name { color: var(--muted); font-size: 11px; font-weight: 800; text-transform: uppercase; }
    .kpi .value { margin-top: 7px; font-size: clamp(20px, 2.2vw, 30px); font-weight: 800; white-space: nowrap; }
    .kpi .hint { margin-top: 4px; color: var(--muted); font-size: 11px; line-height: 1.35; }
    .overview-kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 0; align-self: start; }
    .overview-kpis .kpi { min-height: 104px; padding: 12px; }
    .overview-kpis .kpi .value { font-size: clamp(18px, 1.55vw, 24px); line-height: 1.08; white-space: normal; overflow-wrap: anywhere; }
    .overview-kpis .kpi .hint { min-height: 28px; }
    .command-grid { display: grid; grid-template-columns: minmax(330px, 0.86fr) minmax(440px, 1.24fr) minmax(420px, 1fr); grid-template-areas: "insights drill actions"; gap: 12px; margin-bottom: 12px; align-items: stretch; }
    .insights-panel { grid-area: insights; }
    .drill-panel { grid-area: drill; }
    .action-panel { grid-area: actions; }
    .insights ol { margin: 10px 0 0; padding-left: 20px; }
    .insights li { margin-bottom: 8px; color: #1f2937; line-height: 1.45; font-size: 13px; }
    .map-wrap { display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 12px; align-items: stretch; }
    svg { max-width: 100%; display: block; }
    .map-city rect { fill: #e0f2fe; stroke: #2563eb; stroke-width: 2; rx: 10; cursor: pointer; }
    .map-city text { pointer-events: none; font-weight: 800; fill: #0f172a; font-size: 14px; }
    .map-city.active rect { fill: #fef3c7; stroke: #b45309; }
    .mini-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-top: 10px; }
    .mini { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 6px; padding: 9px; }
    .mini span { display: block; color: var(--muted); font-size: 11px; }
    .mini strong { display: block; margin-top: 4px; font-size: 16px; }
    .table-wrap { overflow: auto; max-height: 390px; margin-top: 10px; border: 1px solid #e5e7eb; border-radius: 6px; }
    table { width: 100%; border-collapse: collapse; min-width: 860px; font-size: 12px; }
    th, td { padding: 8px 9px; border-bottom: 1px solid #e5e7eb; text-align: left; white-space: nowrap; }
    th { background: #f8fafc; color: #334155; font-size: 11px; text-transform: uppercase; position: sticky; top: 0; z-index: 1; }
    .pill { display: inline-flex; min-height: 22px; align-items: center; border-radius: 999px; padding: 2px 8px; font-weight: 800; font-size: 11px; background: #f1f5f9; }
    .pill.red { color: #991b1b; background: #fee2e2; }
    .pill.orange { color: #9a3412; background: #ffedd5; }
    .pill.green { color: #166534; background: #dcfce7; }
    .pill.blue { color: #1d4ed8; background: #dbeafe; }
    .analysis-mosaic { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); grid-auto-flow: dense; gap: 12px; margin-bottom: 12px; }
    .base-card { min-height: 210px; }
    .base-card .table-wrap { max-height: 252px; }
    .tile-product, .tile-city, .tile-sku { grid-column: span 4; }
    .tile-inventory, .tile-quality, .tile-segment, .tile-exception { grid-column: span 3; }
    .tile-transport, .tile-route { grid-column: span 3; }
    .tile-supplier { grid-column: span 6; grid-row: span 2; }
    .stack-bar { display: flex; height: 30px; border-radius: 5px; overflow: hidden; background: #eef2f7; margin-top: 14px; }
    .stack-piece { height: 100%; min-width: 2px; }
    .legend { display: flex; flex-wrap: wrap; gap: 8px 12px; margin-top: 10px; color: var(--muted); font-size: 12px; }
    .legend span { display: inline-flex; align-items: center; gap: 5px; }
    .legend i { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
    .diagnostic-grid { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 12px; }
    .chart { grid-column: span 4; min-height: 330px; }
    .chart.wide { grid-column: span 6; }
    .chart.full { grid-column: span 12; }
    .bar-row { display: grid; grid-template-columns: 96px 1fr 72px; gap: 9px; align-items: center; margin: 10px 0; }
    .bar-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; font-weight: 700; }
    .bar-track { height: 18px; background: #eef2f7; border-radius: 4px; overflow: hidden; }
    .bar-fill { height: 100%; border-radius: 4px; }
    .bar-value { text-align: right; font-size: 12px; color: var(--muted); }
    .scatter-svg text { font-size: 10px; fill: #475569; }
    .heatmap { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin-top: 12px; }
    .heat-cell { min-height: 70px; border-radius: 6px; padding: 8px; color: #111827; border: 1px solid rgba(15, 23, 42, 0.12); }
    .heat-cell b { display: block; font-size: 12px; }
    .heat-cell span { display: block; font-size: 11px; margin-top: 4px; }
    .mode-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-top: 10px; }
    .mode-card { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 6px; padding: 10px; }
    .mode-card b { display: block; }
    .mode-card span { color: var(--muted); font-size: 11px; display: block; margin-top: 3px; }
    .scorecard { min-width: 0; }
    .scorecard th, .scorecard td { white-space: nowrap; }
    details { margin-top: 12px; }
    summary { cursor: pointer; font-weight: 800; }
    .notes { display: grid; grid-template-columns: repeat(2, minmax(280px, 1fr)); gap: 12px; margin-top: 12px; }
    .notes p { font-size: 13px; }
    @media (max-width: 1100px) {
      .filters, .kpis, .notes { grid-template-columns: 1fr 1fr; }
      .overview-grid { grid-template-columns: 1fr; grid-template-areas: "summary" "kpis" "actions" "mix" "visuals"; }
      .overview-visuals { grid-template-columns: 1fr 1fr; }
      .overview-kpis { grid-template-columns: 1fr 1fr; }
      .focus-grid { grid-template-columns: 1fr; }
      .command-grid { grid-template-columns: 1fr 1fr; grid-template-areas: "insights actions" "drill drill"; }
      .analysis-mosaic, .diagnostic-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .tile-product, .tile-city, .tile-sku, .tile-inventory, .tile-quality, .tile-segment, .tile-exception, .tile-transport, .tile-route, .tile-supplier, .chart, .chart.wide, .chart.full { grid-column: span 1; }
      .map-wrap { grid-template-columns: 1fr; }
    }
    @media (max-width: 720px) {
      .filters, .kpis, .notes, .command-grid, .analysis-mosaic, .diagnostic-grid, .overview-visuals, .risk-cards, .focus-grid { grid-template-columns: 1fr; }
      .command-grid { grid-template-areas: "insights" "drill" "actions"; }
      .overview-kpis { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <header class="appbar">
    <h1 id="dashboardTitle">__DASHBOARD_TITLE__</h1>
  </header>

  <main class="page">
    <nav class="tabs" aria-label="看板页面">
      <button class="tab-button active" data-page="overviewPage">总览主页</button>
      <button class="tab-button" data-page="analysisPage">专项分析</button>
    </nav>

    <section id="overviewPage" class="page-view active">
      <section class="overview-grid">
        <article class="panel overview-summary">
          <h2>全局经营判断</h2>
          <p>从收入暴露、库存压力、质量闭环、供应商风险和运输成本中提炼当前最重要的经营动作。</p>
          <ol class="summary-list" id="overviewInsightList"></ol>
        </article>

        <section class="kpis overview-kpis" id="overviewKpiGrid"></section>

        <article class="panel overview-actions">
          <h2>优先行动清单</h2>
          <p>仅保留全局最需要立即处理的记录，避免主页变成明细堆叠。</p>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>SKU</th><th>城市</th><th>供应商</th><th>收入</th><th>库存</th><th>质检</th><th>风险</th><th>建议动作</th></tr>
              </thead>
              <tbody id="overviewPriorityTable"></tbody>
            </table>
          </div>
        </article>

        <article class="panel overview-mix">
          <h2>风险组成</h2>
          <p>把库存、质量、供应商和异常复核压缩成可读的经营状态。</p>
          <div class="risk-cards" id="overviewRiskCards"></div>
        </article>

        <section class="overview-visuals">
          <article class="panel base-card"><h2>产品收入结构</h2><p>确认收入集中在哪些品类。</p><div id="overviewProductRevenue"></div></article>
          <article class="panel base-card"><h2>库存健康</h2><p>查看当前库存压力的结构。</p><div id="overviewInventoryHealth"></div></article>
          <article class="panel base-card"><h2>供应商风险排行</h2><p>按平均风险识别复盘对象。</p><div id="overviewSupplierRisk"></div></article>
          <article class="panel base-card"><h2>运输成本结构</h2><p>识别运输方式成本集中点。</p><div id="overviewTransportCost"></div></article>
        </section>
      </section>
    </section>

    <section id="analysisPage" class="page-view">
      <section class="panel filters" aria-label="专项筛选器">
        <label>产品<select id="productFilter"></select></label>
        <label>城市<select id="cityFilter"></select></label>
        <label>供应商<select id="supplierFilter"></select></label>
        <label>运输方式<select id="modeFilter"></select></label>
        <label>承运商<select id="carrierFilter"></select></label>
        <label>质检状态<select id="inspectionFilter"></select></label>
        <label>库存健康<select id="inventoryFilter"></select></label>
        <label>风险分层<select id="riskFilter"></select></label>
        <button id="resetButton">重置</button>
      </section>

      <section class="scope-strip" id="scopeMeta" aria-label="数据范围"></section>

      <section class="focus-grid">
        <article class="panel">
          <h2>专项对象画像</h2>
          <p>根据当前选择的产品、城市、供应商、运输方式或状态自动汇总。</p>
          <div class="risk-cards" id="focusProfile"></div>
        </article>
        <article class="panel">
          <h2>与全网均值对比</h2>
          <p>判断当前选择是否显著高于整体库存、质量、成本或风险压力。</p>
          <div class="risk-cards" id="focusComparison"></div>
        </article>
      </section>

      <section class="kpis" id="kpiGrid"></section>

      <section class="command-grid">
        <article class="panel insights insights-panel">
          <h2>专项洞察摘要</h2>
          <p>由当前筛选范围自动汇总，聚焦收入暴露和下一步动作。</p>
          <ol id="insightList"></ol>
        </article>

        <article class="panel drill-panel">
          <h2>区域运营钻取图</h2>
          <p>点击城市查看该区域收入、库存、质量、供应商和风险画像。</p>
          <div class="map-wrap">
            <svg id="cityMap" viewBox="0 0 620 360" role="img" aria-label="城市运营钻取图"></svg>
            <div>
              <h3 id="cityTitle">全部城市</h3>
              <div class="mini-grid" id="cityDiagnosis"></div>
            </div>
          </div>
        </article>

        <article class="panel action-panel">
          <h2>专项行动优先级</h2>
          <p>按库存、质量、供应商、成本和区域收入暴露排序。</p>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>SKU</th><th>城市</th><th>供应商</th><th>收入</th><th>库存</th><th>质检</th><th>风险</th><th>建议动作</th></tr>
              </thead>
              <tbody id="priorityTable"></tbody>
            </table>
          </div>
        </article>
      </section>

      <section class="analysis-mosaic">
        <article class="panel base-card tile-product"><h2>产品收入结构</h2><p>先确认价值集中在哪些品类，再判断库存、质量和运输风险的业务影响。</p><div id="baseProductRevenue"></div></article>
        <article class="panel base-card tile-city"><h2>城市收入结构</h2><p>识别区域收入集中度，为区域保护和服务复盘提供入口。</p><div id="baseCityRevenue"></div></article>
        <article class="panel base-card tile-sku"><h2>SKU 收入 Top</h2><p>定位当前范围内最需要保护的高价值 SKU。</p><div id="baseSkuRevenue"></div></article>
        <article class="panel base-card tile-inventory"><h2>库存健康</h2><p>把低库存、危急库存和过库存放在同一状态视图中。</p><div id="baseInventoryHealth"></div></article>
        <article class="panel base-card tile-quality"><h2>质量结果</h2><p>Pass、Fail、Pending 分开展示，Pending 视为待闭环风险。</p><div id="baseQualityStatus"></div></article>
        <article class="panel base-card tile-segment"><h2>运营分群</h2><p>展示用于复盘的经营画像，而不是把异常直接当作删除依据。</p><div id="baseSegmentStatus"></div></article>
        <article class="panel base-card tile-transport"><h2>运输方式成本</h2><p>比较运输方式成本，为后续谈判、换线或承运商复盘打底。</p><div id="baseTransportCost"></div></article>
        <article class="panel base-card tile-route"><h2>路线成本</h2><p>识别成本压力更集中的路线组合。</p><div id="baseRouteCost"></div></article>
        <article class="panel base-card tile-exception"><h2>异常复核队列</h2><p>区分正常记录与需复核记录，避免自动删除业务异常。</p><div id="baseAnomalyStatus"></div></article>
        <article class="panel base-card tile-supplier"><h2>供应商经营评分卡</h2><p>按收入、风险、交期和失败率比较供应商，直接服务采购与质量复盘。</p><div class="table-wrap"><table class="scorecard"><thead><tr><th>供应商</th><th>收入</th><th>风险</th><th>交期</th><th>Fail</th></tr></thead><tbody id="supplierScorecard"></tbody></table></div></article>
      </section>

      <section class="diagnostic-grid">
        <article class="panel chart">
          <h2>产品类型收入分布</h2>
          <p>比较不同品类对总收入的贡献。</p>
          <div id="productRevenue"></div>
        </article>
        <article class="panel chart">
          <h2>SKU 库存压力散点</h2>
          <p>识别高收入低库存、低需求过库存和健康库存。</p>
          <svg id="inventoryScatter" class="scatter-svg" viewBox="0 0 420 250"></svg>
        </article>
        <article class="panel chart">
          <h2>供应商整改矩阵</h2>
          <p>收入体量、风险分、失败率与交期联合判断。</p>
          <svg id="supplierMatrix" class="scatter-svg" viewBox="0 0 420 250"></svg>
        </article>
        <article class="panel chart wide">
          <h2>地区质检闭环</h2>
          <p>Pass、Fail、Pending 作为质量工作流状态。</p>
          <div id="qualityByCity"></div>
        </article>
        <article class="panel chart">
          <h2>运输方式成本与利润率</h2>
          <p>结合成本收入比、平均利润率和运费水平。</p>
          <div class="mode-grid" id="transportModes"></div>
        </article>
        <article class="panel chart">
          <h2>路线与承运商热力图</h2>
          <p>定位成本收入比偏高的运输组合。</p>
          <div id="routeCarrierHeatmap" class="heatmap"></div>
        </article>
      </section>
    </section>

    <details class="panel">
      <summary>数据边界与预测适用性</summary>
      <div class="notes">
        <div>
          <h3>当前数据支持</h3>
          <p>数据包含 SKU、品类、收入、库存、供应商、交期、运输、成本、质检和城市字段，适合做当前状态诊断、风险暴露量化、运营分群、异常复核和行动优先级排序。</p>
        </div>
        <div>
          <h3>当前数据不支持</h3>
          <p>未检测到可靠日期、真实交付状态、订单完成状态或未来需求目标，因此不展示时间趋势、真实准时交付率、真实完美订单率或监督式预测结论。</p>
        </div>
      </div>
    </details>
  </main>

  <script>
    const rawRecords = __RECORDS__;
    const qualityReport = __QUALITY__;
    const evidence = __EVIDENCE__;
    let selectedCity = "";

    const fmtMoney = new Intl.NumberFormat("zh-CN", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
    const fmtNum = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 });
    const cityLayout = [
      { city: "Delhi", x: 238, y: 26, w: 146, h: 62 },
      { city: "Mumbai", x: 92, y: 146, w: 150, h: 64 },
      { city: "Kolkata", x: 378, y: 134, w: 154, h: 64 },
      { city: "Bangalore", x: 224, y: 264, w: 166, h: 64 },
      { city: "Chennai", x: 400, y: 260, w: 148, h: 64 },
    ];

    function unique(field) {
      return [...new Set(rawRecords.map(row => row[field]).filter(Boolean))].sort();
    }

    function fillSelect(id, values) {
      const node = document.getElementById(id);
      node.innerHTML = '<option value="">全部</option>' + values.map(value => `<option>${escapeHtml(value)}</option>`).join("");
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
    }

    function filteredRows() {
      const filters = {
        product_type: productFilter.value,
        location: selectedCity || cityFilter.value,
        supplier_name: supplierFilter.value,
        transportation_modes: modeFilter.value,
        shipping_carriers: carrierFilter.value,
        inspection_results: inspectionFilter.value,
        inventory_health: inventoryFilter.value,
        risk_band: riskFilter.value,
      };
      return rawRecords.filter(row => Object.entries(filters).every(([field, value]) => !value || row[field] === value));
    }

    function groupSum(rows, field, valueField) {
      const map = new Map();
      rows.forEach(row => map.set(row[field] || "未指定", (map.get(row[field] || "未指定") || 0) + Number(row[valueField] || 0)));
      return [...map.entries()].map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value);
    }

    function groupCount(rows, field) {
      const map = new Map();
      rows.forEach(row => {
        const key = field === "anomaly_flag" ? (Number(row.anomaly_flag || 0) ? "Exception review" : "Normal") : (row[field] || "Unassigned");
        map.set(key, (map.get(key) || 0) + 1);
      });
      return [...map.entries()].map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value);
    }

    function groupAvg(rows, field, valueField) {
      const map = new Map();
      rows.forEach(row => {
        const key = row[field] || "未指定";
        const current = map.get(key) || { sum: 0, count: 0 };
        current.sum += Number(row[valueField] || 0);
        current.count += 1;
        map.set(key, current);
      });
      return [...map.entries()].map(([name, item]) => ({ name, value: item.sum / item.count, count: item.count })).sort((a, b) => b.value - a.value);
    }

    function shortMoney(value) {
      const amount = Number(value || 0);
      const abs = Math.abs(amount);
      if (abs >= 1000000) return `US$${(amount / 1000000).toFixed(abs >= 10000000 ? 0 : 1)}M`;
      if (abs >= 1000) return `US$${(amount / 1000).toFixed(abs >= 100000 ? 0 : 1)}K`;
      return fmtMoney.format(amount);
    }

    function renderKpis(rows, targetId = "kpiGrid") {
      const totalRevenue = rows.reduce((sum, row) => sum + Number(row.revenue_generated || 0), 0);
      const lowRows = rows.filter(row => Number(row.stock_to_sales_ratio || 0) < 0.12);
      const failRows = rows.filter(row => row.inspection_results === "Fail");
      const pendingRows = rows.filter(row => row.inspection_results === "Pending");
      const highSupplierRows = rows.filter(row => Number(row.supplier_avg_risk || 0) >= 65 || Number(row.supply_risk_score || 0) >= 60);
      const anomalyRows = rows.filter(row => Number(row.anomaly_flag || 0) === 1);
      const cards = [
        ["总收入", shortMoney(totalRevenue), `${rows.length} 条记录`, "--blue"],
        ["低库存收入暴露", shortMoney(sumRevenue(lowRows)), `${lowRows.length} 条低/危急库存`, "--orange"],
        ["质检失败收入暴露", shortMoney(sumRevenue(failRows)), `${failRows.length} 条 Fail`, "--red"],
        ["Pending 待闭环", shortMoney(sumRevenue(pendingRows)), `${pendingRows.length} 条未闭环`, "--purple"],
        ["高风险供应商暴露", shortMoney(sumRevenue(highSupplierRows)), `${highSupplierRows.length} 条关联记录`, "--teal"],
        ["异常复核", anomalyRows.length.toLocaleString("zh-CN"), `${shortMoney(sumRevenue(anomalyRows))} 暴露`, "--red"],
      ];
      document.getElementById(targetId).innerHTML = cards.map(([name, value, hint, accent]) =>
        `<article class="panel kpi" style="--accent:var(${accent})"><div class="name">${name}</div><div class="value">${value}</div><div class="hint">${hint}</div></article>`
      ).join("");
    }

    function sumRevenue(rows) {
      return rows.reduce((sum, row) => sum + Number(row.revenue_generated || 0), 0);
    }

    function hasField(field) {
      return rawRecords.some(row => row[field] !== undefined && row[field] !== null && row[field] !== "");
    }

    function inferDashboardTitle(rows) {
      const hasInventory = hasField("stock_levels") || hasField("inventory_health");
      const hasQuality = hasField("inspection_results") || hasField("defect_rate_pct");
      const hasSupplier = hasField("supplier_name");
      const hasTransport = hasField("transportation_modes") || hasField("shipping_carriers") || hasField("routes");
      const hasRegion = hasField("location");
      const lowExposure = sumRevenue(rows.filter(row => Number(row.stock_to_sales_ratio || 0) < 0.12));
      const qualityExposure = sumRevenue(rows.filter(row => row.inspection_results === "Fail" || row.inspection_results === "Pending"));
      const highRiskSupplierExposure = sumRevenue(rows.filter(row => Number(row.supplier_avg_risk || 0) >= 65 || Number(row.supply_risk_score || 0) >= 60));

      let title = "供应链运营风险与行动优先级看板";
      if (hasTransport && !hasInventory && !hasQuality) title = "供应链运输成本与路线效率看板";
      if (hasRegion && hasInventory && lowExposure >= qualityExposure) title = "区域收入暴露与补货优先级看板";
      if (hasInventory && !hasQuality) title = "SKU 补货压力与库存健康看板";
      if (hasQuality && qualityExposure > lowExposure) title = "质量闭环与供应风险看板";
      if (hasSupplier && highRiskSupplierExposure >= Math.max(lowExposure, qualityExposure)) title = "供应商风险与履约质量分析看板";
      if (hasInventory && hasQuality && hasSupplier && highRiskSupplierExposure < Math.max(lowExposure, qualityExposure) * 1.2) title = "供应链库存、质量与供应商风险分析看板";
      if (hasInventory && hasQuality && hasSupplier && hasTransport) title = "供应链运营风险与成本控制看板";

      const scope = selectedCity || cityFilter.value;
      return scope ? `${scope} ${title}` : title;
    }

    function buildDashboardSubtitle(rows) {
      const product = groupSum(rows, "product_type", "revenue_generated")[0];
      const city = groupSum(rows, "location", "revenue_generated")[0];
      const lowRows = rows.filter(row => Number(row.stock_to_sales_ratio || 0) < 0.12);
      const failPending = rows.filter(row => row.inspection_results === "Fail" || row.inspection_results === "Pending");
      const parts = [];
      if (product) parts.push(`${product.name} 收入最高`);
      if (city) parts.push(`${city.name} 区域集中`);
      if (lowRows.length) parts.push(`${lowRows.length} 条低库存需复盘`);
      if (failPending.length) parts.push(`${failPending.length} 条质量待处置`);
      return parts.length ? parts.join(" / ") : "从收入暴露、库存压力、供应商表现、质量闭环和运输成本中识别优先行动。";
    }

    function renderScope(rows) {
      const chips = [
        `源数据：${qualityReport.source.rows.toLocaleString("zh-CN")} 行 / ${qualityReport.source.columns} 字段`,
        `当前视图：${rows.length.toLocaleString("zh-CN")} 条记录`,
        `质量边界：${qualityReport.source_limitations.length} 项`,
      ];
      scopeMeta.innerHTML = chips.map(text => `<span class="scope-chip">${escapeHtml(text)}</span>`).join("");
    }

    function renderInsights(rows, targetId = "insightList") {
      const product = groupSum(rows, "product_type", "revenue_generated")[0];
      const city = groupSum(rows, "location", "revenue_generated")[0];
      const supplier = groupAvg(rows, "supplier_name", "supply_risk_score")[0];
      const failRows = rows.filter(row => row.inspection_results === "Fail");
      const pendingRows = rows.filter(row => row.inspection_results === "Pending");
      const lowRows = rows.filter(row => Number(row.stock_to_sales_ratio || 0) < 0.12);
      const mode = groupAvg(rows, "transportation_modes", "cost_to_revenue_ratio")[0];
      const items = [];
      if (product) items.push(`${product.name} 是当前筛选范围内收入最高品类，收入 ${fmtMoney.format(product.value)}。`);
      if (lowRows.length) items.push(`低库存收入暴露为 ${fmtMoney.format(sumRevenue(lowRows))}，应优先处理高收入低库存 SKU。`);
      if (failRows.length || pendingRows.length) items.push(`质检 Fail ${failRows.length} 条、Pending ${pendingRows.length} 条；Pending 不能视为通过，应进入闭环清单。`);
      if (supplier) items.push(`${supplier.name} 平均风险分最高，为 ${fmtNum.format(supplier.value)}，建议结合失败率和交期做供应商复盘。`);
      if (city) items.push(`${city.name} 是收入最高城市，收入 ${fmtMoney.format(city.value)}，区域会议应同时看库存、质量和供应商组合。`);
      if (mode) items.push(`${mode.name} 成本收入比最高，平均 ${fmtNum.format(mode.value * 100)}%，适合作为运输谈判或改线候选。`);
      document.getElementById(targetId).innerHTML = items.map(text => `<li>${escapeHtml(text)}</li>`).join("");
    }

    function renderBars(id, rows, color, formatter = value => fmtMoney.format(value), limit = 8) {
      const data = rows.slice(0, limit);
      const max = Math.max(...data.map(item => item.value), 1);
      document.getElementById(id).innerHTML = data.map(item => `
        <div class="bar-row">
          <div class="bar-label" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</div>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, item.value / max * 100)}%; background:${color}"></div></div>
          <div class="bar-value">${formatter(item.value)}</div>
        </div>
      `).join("") || "<p>当前筛选无数据</p>";
    }

    function renderStack(id, rows, palette) {
      const total = rows.reduce((sum, item) => sum + Number(item.value || 0), 0) || 1;
      const pieces = rows.map((item, index) => {
        const color = palette[item.name] || palette[index] || "#64748b";
        return `<span class="stack-piece" title="${escapeHtml(item.name)} ${item.value}" style="width:${Math.max(1, item.value / total * 100)}%;background:${color}"></span>`;
      }).join("");
      const legend = rows.map((item, index) => {
        const color = palette[item.name] || palette[index] || "#64748b";
        return `<span><i style="background:${color}"></i>${escapeHtml(item.name)} ${item.value}</span>`;
      }).join("");
      document.getElementById(id).innerHTML = `<div class="stack-bar">${pieces}</div><div class="legend">${legend}</div>`;
    }

    function renderSupplierScorecard(rows) {
      const suppliers = groupSupplier(rows);
      supplierScorecard.innerHTML = suppliers.map(item => `
        <tr>
          <td>${escapeHtml(item.name)}</td>
          <td>${fmtMoney.format(item.revenue)}</td>
          <td>${fmtNum.format(item.avgRisk)}</td>
          <td>${fmtNum.format(item.avgLead)}</td>
          <td>${fmtNum.format(item.failRate)}%</td>
        </tr>
      `).join("");
    }

    function renderCityMap(rows) {
      cityMap.innerHTML = cityLayout.map(item => {
        const active = item.city === (selectedCity || cityFilter.value) ? " active" : "";
        return `<g class="map-city${active}" data-city="${item.city}" tabindex="0" role="button">
          <rect x="${item.x}" y="${item.y}" width="${item.w}" height="${item.h}"></rect>
          <text x="${item.x + item.w / 2}" y="${item.y + 28}" text-anchor="middle">${item.city}</text>
          <text x="${item.x + item.w / 2}" y="${item.y + 48}" text-anchor="middle">${fmtMoney.format(sumRevenue(rawRecords.filter(row => row.location === item.city)))}</text>
        </g>`;
      }).join("");
      cityMap.querySelectorAll(".map-city").forEach(node => {
        node.addEventListener("click", () => {
          selectedCity = node.dataset.city;
          cityFilter.value = selectedCity;
          renderAll();
        });
        node.addEventListener("keydown", event => {
          if (event.key === "Enter" || event.key === " ") {
            selectedCity = node.dataset.city;
            cityFilter.value = selectedCity;
            renderAll();
          }
        });
      });
    }

    function renderCityDiagnosis(rows) {
      const city = selectedCity || cityFilter.value;
      const source = city ? rawRecords.filter(row => row.location === city) : rows;
      cityTitle.textContent = city ? `${city} 运营画像` : "全部城市运营画像";
      const fail = source.filter(row => row.inspection_results === "Fail").length;
      const pending = source.filter(row => row.inspection_results === "Pending").length;
      const low = source.filter(row => Number(row.stock_to_sales_ratio || 0) < 0.12).length;
      const avgRisk = source.reduce((sum, row) => sum + Number(row.supply_risk_score || 0), 0) / Math.max(source.length, 1);
      const topSupplier = groupSum(source, "supplier_name", "revenue_generated")[0];
      const stats = [
        ["收入", fmtMoney.format(sumRevenue(source))],
        ["低库存", `${low} 条`],
        ["Fail / Pending", `${fail} / ${pending}`],
        ["平均风险", fmtNum.format(avgRisk)],
        ["主要供应商", topSupplier ? topSupplier.name : "无"],
        ["记录数", source.length.toLocaleString("zh-CN")],
      ];
      cityDiagnosis.innerHTML = stats.map(([name, value]) => `<div class="mini"><span>${name}</span><strong>${escapeHtml(value)}</strong></div>`).join("");
    }

    function colorInventory(status) {
      return { Critical: "#dc2626", Low: "#ea580c", Healthy: "#15803d", Overstock: "#2563eb" }[status] || "#64748b";
    }

    function renderInventoryScatter(rows) {
      const w = 420, h = 250, pad = 34;
      const maxX = Math.max(...rows.map(row => Number(row.stock_to_sales_ratio || 0)), 1);
      const maxY = Math.max(...rows.map(row => Number(row.revenue_generated || 0)), 1);
      const points = rows.map(row => {
        const x = pad + Number(row.stock_to_sales_ratio || 0) / maxX * (w - pad * 1.5);
        const y = h - pad - Number(row.revenue_generated || 0) / maxY * (h - pad * 1.5);
        const r = Math.max(3, Math.min(11, Number(row.number_of_products_sold || 0) / 120));
        return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" fill="${colorInventory(row.inventory_health)}" opacity="0.78"><title>${escapeHtml(row.sku)} ${fmtMoney.format(Number(row.revenue_generated || 0))} ${row.inventory_health}</title></circle>`;
      }).join("");
      inventoryScatter.innerHTML = `
        <line x1="${pad}" y1="${h - pad}" x2="${w - 12}" y2="${h - pad}" stroke="#94a3b8"/>
        <line x1="${pad}" y1="${h - pad}" x2="${pad}" y2="12" stroke="#94a3b8"/>
        <text x="${w / 2}" y="${h - 6}" text-anchor="middle">库存/销量比</text>
        <text x="8" y="18">收入</text>
        ${points}
      `;
    }

    function renderSupplierMatrix(rows) {
      const suppliers = groupSupplier(rows);
      const w = 420, h = 250, pad = 36;
      const maxX = Math.max(...suppliers.map(item => item.avgLead), 1);
      const maxY = Math.max(...suppliers.map(item => item.avgRisk), 1);
      const maxRev = Math.max(...suppliers.map(item => item.revenue), 1);
      const bubbles = suppliers.map(item => {
        const x = pad + item.avgLead / maxX * (w - pad * 1.6);
        const y = h - pad - item.avgRisk / maxY * (h - pad * 1.6);
        const r = 8 + item.revenue / maxRev * 16;
        const color = item.failRate >= 45 ? "#dc2626" : item.avgRisk >= 68 ? "#ea580c" : "#2563eb";
        return `<g><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" fill="${color}" opacity="0.72"><title>${escapeHtml(item.name)} 风险 ${fmtNum.format(item.avgRisk)} 失败率 ${fmtNum.format(item.failRate)}%</title></circle><text x="${x.toFixed(1)}" y="${(y - r - 4).toFixed(1)}" text-anchor="middle">${escapeHtml(item.name)}</text></g>`;
      }).join("");
      supplierMatrix.innerHTML = `
        <line x1="${pad}" y1="${h - pad}" x2="${w - 12}" y2="${h - pad}" stroke="#94a3b8"/>
        <line x1="${pad}" y1="${h - pad}" x2="${pad}" y2="12" stroke="#94a3b8"/>
        <text x="${w / 2}" y="${h - 6}" text-anchor="middle">平均交期代理</text>
        <text x="8" y="18">风险分</text>
        ${bubbles}
      `;
    }

    function groupSupplier(rows) {
      const map = new Map();
      rows.forEach(row => {
        const key = row.supplier_name || "未指定";
        const item = map.get(key) || { name: key, revenue: 0, risk: 0, lead: 0, fail: 0, count: 0 };
        item.revenue += Number(row.revenue_generated || 0);
        item.risk += Number(row.supply_risk_score || 0);
        item.lead += Number(row.lead_time_total_proxy_days || 0);
        item.fail += row.inspection_results === "Fail" ? 1 : 0;
        item.count += 1;
        map.set(key, item);
      });
      return [...map.values()].map(item => ({
        name: item.name,
        revenue: item.revenue,
        avgRisk: item.risk / item.count,
        avgLead: item.lead / item.count,
        failRate: item.fail / item.count * 100,
      })).sort((a, b) => b.avgRisk - a.avgRisk);
    }

    function renderQuality(rows) {
      const cities = groupQuality(rows);
      const max = Math.max(...cities.map(item => item.Pass + item.Fail + item.Pending), 1);
      qualityByCity.innerHTML = cities.map(item => {
        const total = item.Pass + item.Fail + item.Pending || 1;
        const width = Math.max(4, total / max * 100);
        return `<div class="bar-row" style="grid-template-columns:96px 1fr 86px">
          <div class="bar-label">${escapeHtml(item.city)}</div>
          <div class="bar-track" style="width:${width}%">
            <div style="display:flex;height:100%">
              <span style="width:${item.Pass / total * 100}%;background:#15803d"></span>
              <span style="width:${item.Fail / total * 100}%;background:#dc2626"></span>
              <span style="width:${item.Pending / total * 100}%;background:#ea580c"></span>
            </div>
          </div>
          <div class="bar-value">P${item.Pass}/F${item.Fail}/待${item.Pending}</div>
        </div>`;
      }).join("");
    }

    function groupQuality(rows) {
      const map = new Map();
      rows.forEach(row => {
        const key = row.location || "未指定";
        const item = map.get(key) || { city: key, Pass: 0, Fail: 0, Pending: 0 };
        if (row.inspection_results in item) item[row.inspection_results] += 1;
        map.set(key, item);
      });
      return [...map.values()].sort((a, b) => (b.Fail + b.Pending) - (a.Fail + a.Pending));
    }

    function renderTransport(rows) {
      const modes = groupTransport(rows);
      transportModes.innerHTML = modes.map(item => `<div class="mode-card">
        <b>${escapeHtml(item.mode)}</b>
        <span>收入 ${fmtMoney.format(item.revenue)}</span>
        <span>成本收入比 ${fmtNum.format(item.costRatio * 100)}%</span>
        <span>平均利润率 ${fmtNum.format(item.margin)}%</span>
        <span>平均运费 ${fmtMoney.format(item.shipping)}</span>
      </div>`).join("");
    }

    function groupTransport(rows) {
      const map = new Map();
      rows.forEach(row => {
        const key = row.transportation_modes || "未指定";
        const item = map.get(key) || { mode: key, revenue: 0, costRatio: 0, margin: 0, shipping: 0, count: 0 };
        item.revenue += Number(row.revenue_generated || 0);
        item.costRatio += Number(row.cost_to_revenue_ratio || 0);
        item.margin += Number(row.estimated_margin_pct || 0);
        item.shipping += Number(row.shipping_costs || 0);
        item.count += 1;
        map.set(key, item);
      });
      return [...map.values()].map(item => ({
        mode: item.mode,
        revenue: item.revenue,
        costRatio: item.costRatio / item.count,
        margin: item.margin / item.count,
        shipping: item.shipping / item.count,
      })).sort((a, b) => b.costRatio - a.costRatio);
    }

    function renderHeatmap(rows) {
      const cells = groupRouteCarrier(rows);
      const max = Math.max(...cells.map(item => item.costRatio), 0.01);
      routeCarrierHeatmap.innerHTML = cells.map(item => {
        const alpha = 0.15 + item.costRatio / max * 0.75;
        return `<div class="heat-cell" style="background:rgba(234,88,12,${alpha.toFixed(2)})">
          <b>${escapeHtml(item.route)} / ${escapeHtml(item.carrier)}</b>
          <span>成本收入比 ${fmtNum.format(item.costRatio * 100)}%</span>
          <span>记录 ${item.count} / 利润率 ${fmtNum.format(item.margin)}%</span>
        </div>`;
      }).join("");
    }

    function groupRouteCarrier(rows) {
      const map = new Map();
      rows.forEach(row => {
        const key = `${row.routes || "未指定"}|${row.shipping_carriers || "未指定"}`;
        const item = map.get(key) || { route: row.routes || "未指定", carrier: row.shipping_carriers || "未指定", costRatio: 0, margin: 0, count: 0 };
        item.costRatio += Number(row.cost_to_revenue_ratio || 0);
        item.margin += Number(row.estimated_margin_pct || 0);
        item.count += 1;
        map.set(key, item);
      });
      return [...map.values()].map(item => ({ ...item, costRatio: item.costRatio / item.count, margin: item.margin / item.count })).sort((a, b) => b.costRatio - a.costRatio).slice(0, 9);
    }

    function renderPriority(rows, targetId = "priorityTable", limit = 14) {
      const sorted = [...rows].sort((a, b) => (Number(b.action_priority_score || 0) - Number(a.action_priority_score || 0)) || (Number(b.revenue_generated || 0) - Number(a.revenue_generated || 0))).slice(0, limit);
      document.getElementById(targetId).innerHTML = sorted.map(row => `
        <tr>
          <td>${escapeHtml(row.sku)}</td>
          <td>${escapeHtml(row.location)}</td>
          <td>${escapeHtml(row.supplier_name)}</td>
          <td>${fmtMoney.format(Number(row.revenue_generated || 0))}</td>
          <td><span class="pill ${row.inventory_health === "Critical" ? "red" : row.inventory_health === "Low" ? "orange" : row.inventory_health === "Healthy" ? "green" : "blue"}">${escapeHtml(row.inventory_health)}</span></td>
          <td><span class="pill ${row.inspection_results === "Fail" ? "red" : row.inspection_results === "Pending" ? "orange" : "green"}">${escapeHtml(row.inspection_results)}</span></td>
          <td>${fmtNum.format(Number(row.supply_risk_score || 0))}</td>
          <td>${escapeHtml(row.recommended_action)}</td>
        </tr>
      `).join("");
    }

    function renderOverviewRiskCards(rows) {
      const total = Math.max(rows.length, 1);
      const lowRows = rows.filter(row => Number(row.stock_to_sales_ratio || 0) < 0.12);
      const failRows = rows.filter(row => row.inspection_results === "Fail");
      const pendingRows = rows.filter(row => row.inspection_results === "Pending");
      const highRiskRows = rows.filter(row => Number(row.supply_risk_score || 0) >= 60);
      const anomalyRows = rows.filter(row => Number(row.anomaly_flag || 0) === 1);
      const cards = [
        ["低库存记录", `${lowRows.length} / ${total}`, shortMoney(sumRevenue(lowRows))],
        ["Fail / Pending", `${failRows.length} / ${pendingRows.length}`, shortMoney(sumRevenue([...failRows, ...pendingRows]))],
        ["高风险记录", `${highRiskRows.length}`, shortMoney(sumRevenue(highRiskRows))],
        ["异常复核", `${anomalyRows.length}`, shortMoney(sumRevenue(anomalyRows))],
      ];
      overviewRiskCards.innerHTML = cards.map(([name, value, hint]) => `
        <div class="risk-card"><span>${name}</span><strong>${value}</strong><span>${hint}</span></div>
      `).join("");
    }

    function average(rows, field) {
      return rows.reduce((sum, row) => sum + Number(row[field] || 0), 0) / Math.max(rows.length, 1);
    }

    function rate(rows, predicate) {
      return rows.filter(predicate).length / Math.max(rows.length, 1);
    }

    function activeFocusLabel() {
      const labels = [
        ["产品", productFilter.value],
        ["城市", cityFilter.value],
        ["供应商", supplierFilter.value],
        ["运输方式", modeFilter.value],
        ["承运商", carrierFilter.value],
        ["质检状态", inspectionFilter.value],
        ["库存健康", inventoryFilter.value],
        ["风险分层", riskFilter.value],
      ].filter(([, value]) => value);
      return labels.length ? labels.map(([name, value]) => `${name}: ${value}`).join(" / ") : "全部记录";
    }

    function renderFocusProfile(rows) {
      const lowRate = rate(rows, row => Number(row.stock_to_sales_ratio || 0) < 0.12);
      const qualityRate = rate(rows, row => row.inspection_results === "Fail" || row.inspection_results === "Pending");
      const anomalyRows = rows.filter(row => Number(row.anomaly_flag || 0) === 1);
      const profile = [
        ["选择对象", activeFocusLabel(), `${rows.length.toLocaleString("zh-CN")} 条记录`],
        ["收入规模", shortMoney(sumRevenue(rows)), "当前选择范围"],
        ["低库存率", `${fmtNum.format(lowRate * 100)}%`, "低/危急库存占比"],
        ["质量待处置率", `${fmtNum.format(qualityRate * 100)}%`, "Fail 与 Pending 占比"],
        ["平均风险", fmtNum.format(average(rows, "supply_risk_score")), "当前状态评分"],
        ["异常复核", anomalyRows.length.toLocaleString("zh-CN"), fmtMoney.format(sumRevenue(anomalyRows))],
      ];
      focusProfile.innerHTML = profile.map(([name, value, hint]) => `<div class="risk-card"><span>${name}</span><strong>${escapeHtml(value)}</strong><span>${escapeHtml(hint)}</span></div>`).join("");

      const all = rawRecords;
      const comparisons = [
        ["低库存率", rate(rows, row => Number(row.stock_to_sales_ratio || 0) < 0.12), rate(all, row => Number(row.stock_to_sales_ratio || 0) < 0.12)],
        ["质量待处置率", rate(rows, row => row.inspection_results === "Fail" || row.inspection_results === "Pending"), rate(all, row => row.inspection_results === "Fail" || row.inspection_results === "Pending")],
        ["平均风险", average(rows, "supply_risk_score") / 100, average(all, "supply_risk_score") / 100],
        ["成本收入比", average(rows, "cost_to_revenue_ratio"), average(all, "cost_to_revenue_ratio")],
      ];
      focusComparison.innerHTML = comparisons.map(([name, current, base]) => {
        const delta = current - base;
        const direction = Math.abs(delta) < 0.005 ? "接近全网" : delta > 0 ? "高于全网" : "低于全网";
        return `<div class="risk-card"><span>${name}</span><strong>${fmtNum.format(current * 100)}%</strong><span>${direction} ${fmtNum.format(Math.abs(delta) * 100)}pct</span></div>`;
      }).join("");
    }

    function renderOverview() {
      const rows = rawRecords;
      renderKpis(rows, "overviewKpiGrid");
      renderInsights(rows, "overviewInsightList");
      renderPriority(rows, "overviewPriorityTable", 8);
      renderOverviewRiskCards(rows);
      renderBars("overviewProductRevenue", groupSum(rows, "product_type", "revenue_generated"), "#2563eb", value => fmtMoney.format(value), 6);
      renderStack("overviewInventoryHealth", groupCount(rows, "inventory_health"), { Critical: "#dc2626", Low: "#ea580c", Healthy: "#15803d", Overstock: "#2563eb" });
      renderBars("overviewSupplierRisk", groupAvg(rows, "supplier_name", "supply_risk_score"), "#0f9f9f", value => fmtNum.format(value), 6);
      renderBars("overviewTransportCost", groupSum(rows, "transportation_modes", "costs"), "#ea580c", value => fmtMoney.format(value), 6);
    }

    function showPage(pageId) {
      document.querySelectorAll(".page-view").forEach(node => node.classList.toggle("active", node.id === pageId));
      document.querySelectorAll(".tab-button").forEach(node => node.classList.toggle("active", node.dataset.page === pageId));
    }

    function renderAll() {
      const rows = filteredRows();
      renderScope(rows);
      renderFocusProfile(rows);
      renderKpis(rows);
      renderInsights(rows);
      renderCityMap(rows);
      renderCityDiagnosis(rows);
      renderPriority(rows);
      renderBars("baseProductRevenue", groupSum(rows, "product_type", "revenue_generated"), "#2563eb");
      renderBars("baseCityRevenue", groupSum(rows, "location", "revenue_generated"), "#0f9f9f");
      renderBars("baseSkuRevenue", groupSum(rows, "sku", "revenue_generated"), "#1e2aa3");
      renderStack("baseInventoryHealth", groupCount(rows, "inventory_health"), { Critical: "#1e2aa3", Low: "#2563eb", Healthy: "#0f9f9f", Overstock: "#ea580c" });
      renderStack("baseQualityStatus", groupCount(rows, "inspection_results"), { Pass: "#1e2aa3", Fail: "#0f9f9f", Pending: "#2563eb" });
      renderStack("baseSegmentStatus", groupCount(rows, "operational_segment"), ["#2563eb", "#0f9f9f", "#1e2aa3", "#ea580c", "#6d5bd0"]);
      renderBars("baseTransportCost", groupSum(rows, "transportation_modes", "costs"), "#ea580c");
      renderBars("baseRouteCost", groupSum(rows, "routes", "costs"), "#6d5bd0");
      renderStack("baseAnomalyStatus", groupCount(rows, "anomaly_flag"), { Normal: "#2563eb", "Exception review": "#0f9f9f" });
      renderSupplierScorecard(rows);
      renderBars("productRevenue", groupSum(rows, "product_type", "revenue_generated"), "#2563eb");
      renderInventoryScatter(rows);
      renderSupplierMatrix(rows);
      renderQuality(rows);
      renderTransport(rows);
      renderHeatmap(rows);
    }

    function initialize() {
      document.querySelectorAll(".tab-button").forEach(node => {
        node.addEventListener("click", () => showPage(node.dataset.page));
      });
      fillSelect("productFilter", unique("product_type"));
      fillSelect("cityFilter", unique("location"));
      fillSelect("supplierFilter", unique("supplier_name"));
      fillSelect("modeFilter", unique("transportation_modes"));
      fillSelect("carrierFilter", unique("shipping_carriers"));
      fillSelect("inspectionFilter", unique("inspection_results"));
      fillSelect("inventoryFilter", unique("inventory_health"));
      fillSelect("riskFilter", unique("risk_band"));
      document.querySelectorAll("select").forEach(node => node.addEventListener("change", () => {
        selectedCity = cityFilter.value;
        renderAll();
      }));
      resetButton.addEventListener("click", () => {
        document.querySelectorAll("select").forEach(node => node.value = "");
        selectedCity = "";
        renderAll();
      });
      renderOverview();
      renderAll();
    }

    initialize();
  </script>
</body>
</html>
"""
    return (
        html.replace("__DASHBOARD_TITLE__", initial_title)
        .replace("__RECORDS__", records_json)
        .replace("__QUALITY__", quality_json)
        .replace("__EVIDENCE__", evidence_json)
    )


def write_guide(path: Path, quality: dict[str, object], evidence: dict[str, object]) -> None:
    exposure = evidence["revenue_exposure"]
    content = f"""# 供应链运营分析看板使用说明

## 交付范围

- 原始数据：{quality['source']['rows']} 行，{quality['source']['columns']} 个字段。
- 清洗增强数据：{quality['cleaned']['rows']} 行，{quality['cleaned']['columns']} 个字段。
- 看板入口：`dashboard/supply_chain_dashboard.html`。
- 使用方式：直接在浏览器打开 HTML；所有数据、样式和交互均离线内嵌。
- 报告文件：`reports/supply_chain_data_analysis_report.md` 是独立的数据分析汇报，不是 guide 的附录。

## 页面结构

- 标题栏只保留主标题；数据范围、筛选条件和分析提示均放在页面主体中。
- `总览主页` 用于快速阅读完整经营情况：风险暴露 KPI、全局洞察、优先行动清单、风险组成和少量高价值图表。
- `专项分析` 用于选择具体产品、城市、供应商、运输方式、承运商、质检状态、库存状态或风险层级，并查看对象画像、全网均值对比、专项 KPI、钻取图和明细行动表。
- 当前样例的核心暴露：低库存收入暴露 {money(exposure['low_stock_revenue_exposure'])}，质检失败收入暴露 {money(exposure['inspection_fail_revenue_exposure'])}，Pending 待闭环收入暴露 {money(exposure['pending_quality_revenue_exposure'])}。

## 数据边界

{chr(10).join(f"- {note}" for note in quality['source_limitations'])}

## 使用建议

1. 先在总览主页确认收入暴露规模、主要风险组成和优先行动清单。
2. 切换到专项分析页，选择一个具体对象或一组条件查看对象画像与全网均值对比。
3. 以专项行动优先级表作为复盘清单，逐项分配补货、质量、采购、物流或区域运营责任。
4. 查看独立分析报告，获取模型适用性、泄漏检查、方法边界和数据补充计划。
"""
    path.write_text(content, encoding="utf-8")


def write_analysis_report(path: Path, quality: dict[str, object], evidence: dict[str, object]) -> None:
    descriptive = evidence["descriptive_operations_analytics"]
    exposure = evidence["revenue_exposure"]
    product_revenue = descriptive["revenue_by_product"]
    location_revenue = descriptive["revenue_by_location"]
    supplier_table = evidence["supplier_management"]
    transport_table = evidence["transport_modes"]
    route_table = evidence["route_carrier_heatmap"]
    location_table = evidence["location_profiles"]
    priority = evidence["priority_actions"]

    top_product = product_revenue[0] if product_revenue else {"name": "N/A", "value": 0}
    top_location = location_revenue[0] if location_revenue else {"name": "N/A", "value": 0}
    top_supplier = supplier_table[0] if supplier_table else {"supplier": "N/A", "avg_risk": 0, "fail_rate_pct": 0, "recommended_action": "monitor"}
    top_transport = transport_table[0] if transport_table else {"mode": "N/A", "avg_cost_to_revenue_ratio": 0, "avg_margin_pct": 0}
    top_route = route_table[0] if route_table else {"route": "N/A", "carrier": "N/A", "avg_cost_to_revenue_ratio": 0}

    content = f"""# 供应链运营数据分析报告

## Executive One-Page Brief

| Dimension | Finding |
|---|---|
| Core issue | 当前数据最需要管理的是收入暴露下的库存、质量、供应商和运输组合风险，而不是单纯看销售排名。 |
| Evidence | 低库存记录 {exposure['low_stock_records']} 条，收入暴露 {money(exposure['low_stock_revenue_exposure'])}；Fail 记录 {exposure['inspection_fail_records']} 条，收入暴露 {money(exposure['inspection_fail_revenue_exposure'])}；Pending 记录 {exposure['pending_quality_records']} 条，收入暴露 {money(exposure['pending_quality_revenue_exposure'])}。 |
| Business impact | 高收入 SKU 如果同时处于低库存、质检未闭环或高供应商风险，会同时影响补货、履约、质量拦截和客户服务。 |
| Recommended action | 用行动优先级表分派补货、质量闭环、供应商复盘、运输成本复核和区域保护。 |
| Owner or function | 计划、采购、质量、物流、区域运营共同处理，供应商问题由采购牵头，Pending 质量闭环由质量牵头。 |
| Required data additions | 补充订单日期、发货日期、交付日期、真实准时交付、真实订单完成、未来需求目标和质量闭环日期。 |

## Data Scope And Reliability

- Source rows: {quality['source']['rows']}
- Source columns: {quality['source']['columns']}
- Cleaned rows: {quality['cleaned']['rows']}
- Enriched columns: {quality['cleaned']['columns']}
- Missing values in detected source fields: {quality['cleaned']['missing_values']}
- Duplicate rows: {quality['cleaned']['duplicate_rows']}
- Geography field: `{quality['field_detection']['geography_field']}`
- Date fields: none detected
- Verified supervised target variable: none detected

The source has useful SKU, product, supplier, inventory, transport, cost, quality, and city fields. It does not have reliable dates, true delivery status, true order completion, or future demand outcome fields. Therefore the dashboard presents current-state operating diagnosis rather than time-series forecasting or actual service-level measurement.

## Dashboard Theme And Page Design Rationale

The dashboard title and layout are selected from the data theme: inventory, quality, supplier, transport, city, and revenue fields jointly support an operating-risk dashboard rather than a single-metric sales report. The title bar is kept to one main title so the page opens calmly. The overview page gives leadership a complete operating diagnosis without requiring filters first. The focused analysis page then lets users choose a concrete entity or condition set and compare that scope against the network average before assigning action.

## KPI And Proxy Logic

- `revenue_generated`: preserved as the source revenue field and not recomputed from price multiplied by quantity.
- `estimated_contribution_profit`: revenue minus logistics, manufacturing, and shipping costs.
- `cost_to_revenue_ratio`: total operating cost divided by revenue; useful for route, carrier, and mode cost review.
- `stock_to_sales_ratio`: stock level divided by units sold; used for low-stock and overstock triage.
- `inventory_turnover_proxy`: units sold divided by stock level; useful as velocity signal but not a formal finance turnover ratio.
- `lead_time_total_proxy_days`: source lead time plus shipping time plus manufacturing lead time; used as cycle-pressure proxy.
- `defect_volume_proxy`: units sold multiplied by defect rate; prioritizes quality risk by potential operating volume.
- `supply_risk_score`: transparent current-state triage score, not a trained prediction model.

## Revenue And Demand Signals

Top product/category revenue:

{chr(10).join(f"- {item['name']}: {money(item['value'])}" for item in product_revenue)}

The largest revenue category is **{top_product['name']}** at **{money(top_product['value'])}**. Revenue protection for this category should start with low-stock SKUs, quality Fail/Pending records, and supplier stability.

## Inventory And Replenishment

Inventory health distribution:

{chr(10).join(f"- {name}: {count}" for name, count in descriptive['inventory_health_distribution'].items())}

Low and critical inventory records expose **{money(exposure['low_stock_revenue_exposure'])}** across **{exposure['low_stock_records']}** records. These records should be reviewed with revenue and supplier lead time, not just stock quantity. Overstock records should be checked for demand uncertainty, purchase cadence, and possible stock release.

## Supplier Remediation

Supplier management ranking:

{chr(10).join(f"- {item['supplier']}: revenue {money(item['revenue'])}, avg risk {item['avg_risk']:.1f}, fail rate {item['fail_rate_pct']:.1f}%, avg lead time {item['avg_lead_time']:.1f} days, action {item['recommended_action']}" for item in supplier_table)}

The first remediation candidate is **{top_supplier['supplier']}** with average risk **{top_supplier['avg_risk']:.1f}** and fail rate **{top_supplier['fail_rate_pct']:.1f}%**. Supplier review should combine quality failure, pending closure, lead-time pressure, and revenue exposure.

## Transportation And Route Cost

Transportation mode economics:

{chr(10).join(f"- {item['mode']}: revenue {money(item['revenue'])}, avg cost-to-revenue {item['avg_cost_to_revenue_ratio']:.1%}, avg margin {item['avg_margin_pct']:.1f}%, avg shipping cost {money(item['avg_shipping_cost'])}" for item in transport_table)}

The highest average cost-to-revenue mode is **{top_transport['mode']}** at **{top_transport['avg_cost_to_revenue_ratio']:.1%}**. The highest route-carrier pressure is **{top_route['route']} / {top_route['carrier']}** at **{top_route['avg_cost_to_revenue_ratio']:.1%}**. These combinations should be reviewed before rate negotiation or lane redesign.

## Quality Closure Risk

Inspection distribution:

{chr(10).join(f"- {name}: {count}" for name, count in descriptive['inspection_distribution'].items())}

Quality Fail records expose **{money(exposure['inspection_fail_revenue_exposure'])}**. Pending records expose **{money(exposure['pending_quality_revenue_exposure'])}** and should be treated as unresolved risk rather than a neutral state. Quality closure should prioritize high-revenue records, high defect-volume proxy, and suppliers or regions with concentrated Fail/Pending counts.

## Regional Drill-Down Findings

City profiles:

{chr(10).join(f"- {item['location']}: revenue {money(item['revenue'])}, low-stock {item['low_stock_count']}, Fail {item['fail_count']}, Pending {item['pending_count']}, avg risk {item['avg_risk']:.1f}" for item in location_table)}

The highest-revenue city is **{top_location['name']}** at **{money(top_location['value'])}**. Regional review should not stop at revenue ranking; each city should be checked for inventory pressure, quality closure, supplier concentration, and transport economics.

## Segmentation And Exception Review

Operating profile distribution:

{chr(10).join(f"- {name}: {count}" for name, count in descriptive['operational_segment_distribution'].items())}

The dashboard flags **{exposure['anomaly_records']}** records for exception review, representing **{money(exposure['anomaly_revenue_exposure'])}** of revenue. These records should not be deleted automatically. They are a planner review queue for cost, inventory, lead-time, defect, and quality anomalies.

## Priority Actions

Top priority examples:

{chr(10).join(f"- {item['sku']} / {item['location']} / {item['supplier_name']}: revenue {money(float(item['revenue_generated']))}, inventory {item['inventory_health']}, inspection {item['inspection_results']}, risk {float(item['supply_risk_score']):.1f}, action {item['recommended_action']}" for item in priority[:8])}

The priority list is rule-based and explainable. It combines low stock, high revenue, Fail/Pending quality, high risk score, cost pressure, and high-revenue city exposure.

## Model Applicability, No Free Lunch, And Leakage Check

No Free Lunch reasoning applies: no model family is universally best for every supply chain dataset. The correct method depends on the operating question, target availability, data structure, error cost, validation design, stability, interpretability, and whether the result can be acted on.

This dataset does not contain a verified target variable such as future demand, actual late delivery, true stockout, or true order failure. Therefore supervised regression, classification, tree models, random forest, or boosting models are not forced. Creating a fake target from current results would mislead the business and can introduce leakage.

Leakage review:

- Current scoring uses current operational fields for triage and does not claim future prediction.
- No downstream delivery outcome or settlement outcome is used as a target.
- If future prediction is added, every feature must be confirmed as available at the decision time.
- Features created after inspection, delivery, settlement, or closure must not be used to predict those same outcomes.

## Recommendations And Data Collection Plan

1. Prioritize replenishment for high-revenue SKUs with critical or low inventory.
2. Treat Fail and Pending quality records as closure work queues, especially when revenue exposure is high.
3. Start supplier remediation with suppliers that combine high risk, high fail rate, long lead time, and large revenue exposure.
4. Review route-carrier and transport-mode combinations with high cost-to-revenue ratio before negotiation.
5. Use city drill-down for regional operating meetings; focus on revenue exposure, low stock, quality closure, supplier mix, and transport cost.
6. Collect order date, ship date, delivery date, requested delivery date, actual on-time flag, true order completion, stockout events, future demand target, quality closure date, and supplier corrective-action status.
"""
    path.write_text(content, encoding="utf-8")


def write_readme(path: Path) -> None:
    content = """# Supply Chain Dashboard Example

Open `dashboard/supply_chain_dashboard.html` to use the offline supply chain analytics dashboard with a calm overview homepage and focused analysis page.

## Files

- `data/raw/raw_supply_chain_data.csv`: preserved raw source data.
- `data/processed/cleaned_or_enriched_data.csv`: cleaned and enriched data.
- `data/processed/data_quality_report.json`: data quality, field coverage, and source limitations.
- `data/processed/analytics_evidence.json`: analysis evidence, exposure metrics, priority actions, operating profiles, and model-boundary evidence.
- `dashboard/supply_chain_dashboard.html`: the single dashboard entry file.
- `reports/dashboard_guide.md`: dashboard usage guide and metric notes.
- `reports/supply_chain_data_analysis_report.md`: standalone supply chain data analysis report.
- `scripts/build_supply_chain_dashboard.py`: reproducible build script.

## Rebuild

```powershell
python .\\scripts\\build_supply_chain_dashboard.py
```

Or provide a new CSV:

```powershell
python .\\scripts\\build_supply_chain_dashboard.py D:\\path\\to\\raw_supply_chain_data.csv
```
"""
    path.write_text(content, encoding="utf-8")


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
    if not source.exists():
        raise FileNotFoundError(f"Source CSV not found: {source}")

    raw_dir = PROJECT_DIR / "data" / "raw"
    processed_dir = PROJECT_DIR / "data" / "processed"
    dashboard_dir = PROJECT_DIR / "dashboard"
    reports_dir = PROJECT_DIR / "reports"
    for directory in [raw_dir, processed_dir, dashboard_dir, reports_dir]:
        directory.mkdir(parents=True, exist_ok=True)

    raw_target = raw_dir / source.name
    if source.resolve() != raw_target.resolve():
        shutil.copy2(source, raw_target)

    rows, original_columns, normalized_columns = read_rows(source)
    enriched = enrich_rows(rows)
    quality = build_quality_report(enriched, original_columns, normalized_columns)
    evidence = build_evidence(enriched)

    write_csv(processed_dir / "cleaned_or_enriched_data.csv", enriched)
    (processed_dir / "data_quality_report.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    (processed_dir / "analytics_evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    (dashboard_dir / "supply_chain_dashboard.html").write_text(build_html(enriched, quality, evidence), encoding="utf-8")
    write_guide(reports_dir / "dashboard_guide.md", quality, evidence)
    write_analysis_report(reports_dir / "supply_chain_data_analysis_report.md", quality, evidence)
    write_readme(PROJECT_DIR / "README.md")

    print(json.dumps({
        "project_dir": str(PROJECT_DIR),
        "dashboard": str(dashboard_dir / "supply_chain_dashboard.html"),
        "rows": len(enriched),
        "columns": len(enriched[0]) if enriched else 0,
        "low_stock_revenue_exposure": evidence["revenue_exposure"]["low_stock_revenue_exposure"],
        "inspection_fail_revenue_exposure": evidence["revenue_exposure"]["inspection_fail_revenue_exposure"],
        "anomaly_records": evidence["revenue_exposure"]["anomaly_records"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
