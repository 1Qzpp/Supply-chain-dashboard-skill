from __future__ import annotations

import csv
import json
import math
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, date
from pathlib import Path

from openpyxl import load_workbook


PROJECT_DIR = Path(__file__).resolve().parents[1]
WORKSPACE_DIR = PROJECT_DIR.parents[1]
DEFAULT_SOURCE = WORKSPACE_DIR / "archive" / "Retail-Supply-Chain-Sales-Dataset.xlsx"


def snake(value):
    text = "" if value is None else str(value).strip()
    text = re.sub(r"[^0-9A-Za-z]+", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_").lower()


def to_float(value):
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return 0.0
        return float(value)
    text = str(value).strip().replace(",", "").replace("$", "")
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def safe_div(numerator, denominator):
    return numerator / denominator if denominator else 0.0


def percentile(values, pct):
    clean = sorted(v for v in values if v is not None)
    if not clean:
        return 0.0
    position = (len(clean) - 1) * pct
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return clean[lower]
    return clean[lower] + (clean[upper] - clean[lower]) * (position - lower)


def normalize_date(value):
    if value is None or value == "":
        return "", None
    if isinstance(value, datetime):
        return value.date().isoformat(), value.date()
    if isinstance(value, date):
        return value.isoformat(), value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            parsed = datetime.strptime(text, fmt).date()
            return parsed.isoformat(), parsed
        except ValueError:
            pass
    return text, None


def month_key(iso_date):
    return iso_date[:7] if iso_date and len(iso_date) >= 7 else "Unknown"


def is_returned(value):
    text = str(value or "").strip().lower()
    return text in {"yes", "y", "true", "1", "returned"}


def short_money(value):
    value = float(value or 0)
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= 1000000000:
        return "%sUS$%.1fB" % (sign, value / 1000000000)
    if value >= 1000000:
        return "%sUS$%.1fM" % (sign, value / 1000000)
    if value >= 1000:
        return "%sUS$%.1fK" % (sign, value / 1000)
    return "%sUS$%.0f" % (sign, value)


def pct(value):
    return "%.1f%%" % (float(value or 0) * 100)


def read_xlsx(source):
    workbook = load_workbook(source, read_only=True, data_only=True)
    sheet = workbook["Retails Order Full Dataset"] if "Retails Order Full Dataset" in workbook.sheetnames else workbook[workbook.sheetnames[0]]
    rows = sheet.iter_rows(values_only=True)
    original_headers = list(next(rows))
    headers = [snake(h) for h in original_headers]
    records = []
    for values in rows:
        if not any(value is not None and str(value).strip() for value in values):
            continue
        record = {}
        for key, value in zip(headers, values):
            if isinstance(value, datetime):
                record[key] = value
            elif isinstance(value, date):
                record[key] = value
            else:
                record[key] = value
        records.append(record)
    return records, original_headers, headers, workbook.sheetnames


def enrich_records(records):
    base = []
    lead_values = []
    discount_values = []
    sales_values = []

    for row in records:
        order_iso, order_dt = normalize_date(row.get("order_date"))
        ship_iso, ship_dt = normalize_date(row.get("ship_date"))
        lead_days = (ship_dt - order_dt).days if order_dt and ship_dt else None
        if lead_days is not None and lead_days >= 0:
            lead_values.append(float(lead_days))
        discount_values.append(to_float(row.get("discount")))
        sales_values.append(to_float(row.get("sales")))
        item = dict(row)
        item["order_date"] = order_iso
        item["ship_date"] = ship_iso
        item["_order_dt"] = order_dt
        item["_ship_dt"] = ship_dt
        item["_lead_days"] = lead_days
        base.append(item)

    p50_lead = percentile(lead_values, 0.50)
    p75_lead = percentile(lead_values, 0.75)
    p95_lead = percentile(lead_values, 0.95)
    p75_discount = percentile(discount_values, 0.75)
    p90_sales = percentile(sales_values, 0.90)

    enriched = []
    for row in base:
        sales = to_float(row.get("sales"))
        profit = to_float(row.get("profit"))
        quantity = to_float(row.get("quantity"))
        discount = to_float(row.get("discount"))
        lead_days = row.pop("_lead_days")
        row.pop("_order_dt", None)
        row.pop("_ship_dt", None)
        returned_flag = 1 if is_returned(row.get("returned")) else 0
        margin_pct = safe_div(profit, sales)
        cost_proxy = sales - profit
        cost_to_revenue = safe_div(cost_proxy, sales)

        lead_state = "Unsupported"
        lead_pressure = 0.0
        if lead_days is not None and lead_days >= 0:
            if lead_days > p75_lead:
                lead_state = "Extended"
                lead_pressure = 1.0 if lead_days >= p95_lead else 0.75
            elif lead_days > p50_lead:
                lead_state = "Watch"
                lead_pressure = 0.35
            else:
                lead_state = "Standard"

        margin_pressure = 1.0 if profit < 0 else (0.65 if margin_pct < 0.05 else 0.0)
        discount_pressure = 1.0 if discount >= max(0.25, p75_discount) else (0.4 if discount >= p75_discount and discount > 0 else 0.0)
        revenue_pressure = 1.0 if sales >= p90_sales and (returned_flag or margin_pressure or lead_pressure or discount_pressure) else 0.0

        risk_score = (
            returned_flag * 30
            + margin_pressure * 25
            + lead_pressure * 20
            + discount_pressure * 15
            + revenue_pressure * 10
        )
        risk_score = round(min(100.0, risk_score), 2)
        if risk_score >= 60:
            risk_band = "High"
        elif risk_score >= 35:
            risk_band = "Watch"
        else:
            risk_band = "Stable"

        anomaly_reasons = []
        if returned_flag:
            anomaly_reasons.append("returned_order")
        if profit < 0:
            anomaly_reasons.append("negative_profit")
        if discount_pressure >= 1.0:
            anomaly_reasons.append("high_discount")
        if lead_days is not None and lead_days >= p95_lead and p95_lead > 0:
            anomaly_reasons.append("extended_fulfillment_time")
        if revenue_pressure:
            anomaly_reasons.append("high_revenue_at_risk")

        priority_score = round(min(100.0, risk_score * 0.65 + min(30.0, safe_div(sales, p90_sales) * 20.0) + (5 if profit < 0 else 0) + (5 if returned_flag else 0)), 2)
        if returned_flag:
            action_owner = "Customer service / returns"
            recommendation = "Close return root-cause review and protect replacement or recovery revenue."
        elif profit < 0:
            action_owner = "Finance and sales operations"
            recommendation = "Review discount, price floor, and product/customer profitability before the next order."
        elif lead_state == "Extended":
            action_owner = "Logistics operations"
            recommendation = "Check ship-mode promise, fulfillment queue, and route handoff timing."
        elif discount_pressure:
            action_owner = "Sales operations"
            recommendation = "Validate discount authorization and compare against margin guardrail."
        else:
            action_owner = "Regional operating team"
            recommendation = "Monitor in weekly operating review; no immediate exception trigger from current data."

        route_proxy = "%s -> %s" % (row.get("region") or "Unknown", row.get("state") or row.get("city") or "Unknown")
        row.update({
            "sales": round(sales, 4),
            "profit": round(profit, 4),
            "quantity": round(quantity, 4),
            "discount": round(discount, 4),
            "order_month": month_key(row.get("order_date")),
            "fulfillment_time_days": lead_days if lead_days is not None else "",
            "fulfillment_time_state": lead_state,
            "returned_flag": returned_flag,
            "return_service_state": "Returned" if returned_flag else "Not returned",
            "estimated_cost_proxy": round(cost_proxy, 4),
            "estimated_margin_pct": round(margin_pct, 6),
            "cost_to_revenue_proxy": round(cost_to_revenue, 6),
            "margin_pressure_flag": 1 if margin_pressure else 0,
            "discount_pressure_flag": 1 if discount_pressure else 0,
            "route_proxy": route_proxy,
            "current_state_risk_score": risk_score,
            "risk_band": risk_band,
            "anomaly_flag": 1 if anomaly_reasons else 0,
            "anomaly_reason": ";".join(anomaly_reasons) if anomaly_reasons else "",
            "action_priority_score": priority_score,
            "recommended_owner": action_owner,
            "recommended_action": recommendation,
        })
        enriched.append(row)

    return enriched, {
        "lead_time_p50_days": p50_lead,
        "lead_time_p75_days": p75_lead,
        "lead_time_p95_days": p95_lead,
        "discount_p75": p75_discount,
        "sales_p90": p90_sales,
    }


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def group_summary(rows, field, top=10):
    groups = defaultdict(list)
    for row in rows:
        key = str(row.get(field) or "Unknown")
        groups[key].append(row)
    out = []
    for key, items in groups.items():
        sales = sum(to_float(r.get("sales")) for r in items)
        profit = sum(to_float(r.get("profit")) for r in items)
        returned = sum(int(r.get("returned_flag") or 0) for r in items)
        high = sum(1 for r in items if r.get("risk_band") == "High")
        anomaly = sum(int(r.get("anomaly_flag") or 0) for r in items)
        avg_risk = safe_div(sum(to_float(r.get("current_state_risk_score")) for r in items), len(items))
        avg_lead = safe_div(sum(to_float(r.get("fulfillment_time_days")) for r in items if r.get("fulfillment_time_days") != ""), sum(1 for r in items if r.get("fulfillment_time_days") != ""))
        out.append({
            "name": key,
            "records": len(items),
            "sales": round(sales, 4),
            "profit": round(profit, 4),
            "margin_pct": round(safe_div(profit, sales), 6),
            "return_rate": round(safe_div(returned, len(items)), 6),
            "high_risk_count": high,
            "anomaly_count": anomaly,
            "avg_risk_score": round(avg_risk, 4),
            "avg_fulfillment_days": round(avg_lead, 4),
        })
    out.sort(key=lambda item: (item["sales"], item["avg_risk_score"]), reverse=True)
    return out[:top]


def build_quality_report(rows, original_headers, normalized_headers, sheet_names):
    missing = {}
    for key in normalized_headers:
        missing[key] = sum(1 for row in rows if row.get(key) in (None, ""))
    order_ids = [str(row.get("order_id") or "") for row in rows]
    duplicate_order_lines = len(rows) - len(set((row.get("row_id"), row.get("order_id"), row.get("product_id")) for row in rows))
    negative_leads = sum(1 for row in rows if row.get("fulfillment_time_days") != "" and to_float(row.get("fulfillment_time_days")) < 0)
    return {
        "source": {
            "workbook_sheets": sheet_names,
            "active_sheet": "Retails Order Full Dataset",
            "rows": len(rows),
            "columns": len(original_headers),
            "original_columns": [str(h) for h in original_headers],
            "normalized_columns": normalized_headers,
        },
        "field_coverage": {
            "revenue_sales": True,
            "profit_margin": True,
            "quantity": True,
            "discount": True,
            "order_and_ship_dates": True,
            "geography": True,
            "product_sku_category": True,
            "transport_mode": True,
            "sales_owner": True,
            "return_state": True,
            "inventory": False,
            "supplier": False,
            "formal_quality_inspection": False,
            "carrier": False,
        },
        "missing_values": missing,
        "duplicate_order_line_keys": duplicate_order_lines,
        "distinct_orders": len(set(order_ids)),
        "negative_fulfillment_time_rows": negative_leads,
        "source_limitations": [
            "No inventory-on-hand, stockout, or reorder fields are present; inventory KPIs are not shown.",
            "No supplier/vendor fields are present; supplier risk and remediation KPIs are unsupported.",
            "No formal inspection result or defect fields are present; returned orders are treated only as a service/return risk proxy, not as quality inspection failure.",
            "Ship Mode is used as a transport-mode proxy; carrier-level performance is unsupported.",
            "Order Date and Ship Date support fulfillment-time diagnostics, but the dashboard treats them as descriptive timing proxies rather than guaranteed SLA measurements.",
            "No verified future target is present, so scores are current-state triage, not forecasts.",
        ],
    }


def build_evidence(rows, thresholds):
    total_sales = sum(to_float(r.get("sales")) for r in rows)
    total_profit = sum(to_float(r.get("profit")) for r in rows)
    returned_rows = [r for r in rows if int(r.get("returned_flag") or 0)]
    negative_profit_rows = [r for r in rows if to_float(r.get("profit")) < 0]
    high_discount_rows = [r for r in rows if int(r.get("discount_pressure_flag") or 0)]
    extended_rows = [r for r in rows if r.get("fulfillment_time_state") == "Extended"]
    high_risk_rows = [r for r in rows if r.get("risk_band") == "High"]
    anomaly_rows = [r for r in rows if int(r.get("anomaly_flag") or 0)]

    def exposure(items):
        return round(sum(to_float(r.get("sales")) for r in items), 4)

    risk_counts = Counter(r.get("risk_band") for r in rows)
    return_state_counts = Counter(r.get("return_service_state") for r in rows)
    monthly = group_summary(rows, "order_month", top=200)
    monthly.sort(key=lambda item: item["name"])
    priority_records = sorted(rows, key=lambda r: (to_float(r.get("action_priority_score")), to_float(r.get("sales"))), reverse=True)[:30]
    priority_table = [{
        "order_id": r.get("order_id"),
        "order_date": r.get("order_date"),
        "region": r.get("region"),
        "state": r.get("state"),
        "city": r.get("city"),
        "category": r.get("category"),
        "sub_category": r.get("sub_category"),
        "product_id": r.get("product_id"),
        "product_name": r.get("product_name"),
        "ship_mode": r.get("ship_mode"),
        "sales_owner": r.get("retail_sales_people"),
        "sales": r.get("sales"),
        "profit": r.get("profit"),
        "margin_pct": r.get("estimated_margin_pct"),
        "risk_band": r.get("risk_band"),
        "risk_score": r.get("current_state_risk_score"),
        "priority_score": r.get("action_priority_score"),
        "owner": r.get("recommended_owner"),
        "action": r.get("recommended_action"),
    } for r in priority_records]

    top_region = group_summary(rows, "region", 1)[0]
    top_category = group_summary(rows, "category", 1)[0]
    top_ship_risk = sorted(group_summary(rows, "ship_mode", 20), key=lambda x: x["avg_risk_score"], reverse=True)[0]
    top_state_risk = sorted(group_summary(rows, "state", 20), key=lambda x: x["avg_risk_score"], reverse=True)[0]

    findings = [
        "Total sales are %s with %s profit and an estimated margin of %s." % (short_money(total_sales), short_money(total_profit), pct(safe_div(total_profit, total_sales))),
        "Returned-order service exposure is %s across %s records; this is a return-risk proxy, not a formal quality failure metric." % (short_money(exposure(returned_rows)), len(returned_rows)),
        "Negative-profit exposure is %s across %s records, making pricing and discount governance the clearest financial pressure point." % (short_money(exposure(negative_profit_rows)), len(negative_profit_rows)),
        "The highest-revenue region is %s (%s), while %s has the highest average current-state risk among major state groups." % (top_region["name"], short_money(top_region["sales"]), top_state_risk["name"]),
        "%s has the highest transport-mode risk signal among ship modes; fulfillment timing is descriptive and should be checked against true SLA fields before prediction." % top_ship_risk["name"],
        "Inventory, supplier, carrier, and formal inspection KPIs are intentionally omitted because the source fields are absent.",
    ]

    return {
        "overall": {
            "records": len(rows),
            "total_sales": round(total_sales, 4),
            "total_profit": round(total_profit, 4),
            "estimated_margin_pct": round(safe_div(total_profit, total_sales), 6),
            "estimated_cost_proxy": round(total_sales - total_profit, 4),
            "cost_to_revenue_proxy": round(safe_div(total_sales - total_profit, total_sales), 6),
            "return_rate": round(safe_div(len(returned_rows), len(rows)), 6),
            "avg_fulfillment_days": round(safe_div(sum(to_float(r.get("fulfillment_time_days")) for r in rows if r.get("fulfillment_time_days") != ""), sum(1 for r in rows if r.get("fulfillment_time_days") != "")), 4),
            "avg_risk_score": round(safe_div(sum(to_float(r.get("current_state_risk_score")) for r in rows), len(rows)), 4),
        },
        "thresholds": thresholds,
        "revenue_exposure": {
            "return_service_revenue_exposure": exposure(returned_rows),
            "negative_profit_revenue_exposure": exposure(negative_profit_rows),
            "high_discount_revenue_exposure": exposure(high_discount_rows),
            "extended_fulfillment_revenue_exposure": exposure(extended_rows),
            "high_risk_revenue_exposure": exposure(high_risk_rows),
            "anomaly_revenue_exposure": exposure(anomaly_rows),
            "anomaly_records": len(anomaly_rows),
            "unsupported_inventory_exposure": None,
            "unsupported_supplier_exposure": None,
            "unsupported_quality_inspection_exposure": None,
        },
        "risk_composition": {
            "risk_band_counts": dict(risk_counts),
            "return_state_counts": dict(return_state_counts),
            "driver_counts": {
                "Returned order": len(returned_rows),
                "Negative profit": len(negative_profit_rows),
                "High discount": len(high_discount_rows),
                "Extended fulfillment": len(extended_rows),
                "High risk band": len(high_risk_rows),
            },
        },
        "executive_findings": findings,
        "groupings": {
            "region": group_summary(rows, "region", 20),
            "state": group_summary(rows, "state", 25),
            "city": group_summary(rows, "city", 25),
            "category": group_summary(rows, "category", 20),
            "sub_category": group_summary(rows, "sub_category", 25),
            "product_id": group_summary(rows, "product_id", 25),
            "product_name": group_summary(rows, "product_name", 25),
            "ship_mode": group_summary(rows, "ship_mode", 20),
            "retail_sales_people": group_summary(rows, "retail_sales_people", 25),
            "return_service_state": group_summary(rows, "return_service_state", 10),
            "risk_band": group_summary(rows, "risk_band", 10),
            "segment": group_summary(rows, "segment", 10),
            "order_month": monthly,
        },
        "priority_records": priority_table,
        "model_boundaries": {
            "score_type": "Current-state operating triage score, not a future forecast.",
            "target_available": False,
            "no_free_lunch": "No single predictive method is reliable without a verified target, decision-time features, leakage review, and baseline validation. The current product uses transparent descriptive scoring because this dataset has no future outcome target.",
            "leakage_checks": [
                "Features are computed from order, ship, return, discount, sales, and profit fields visible in the source extract.",
                "Returned and profit fields may be post-outcome fields for some decisions, so they must not be used for pre-fulfillment prediction without decision-time confirmation.",
                "Ship Date creates a fulfillment-time proxy only after shipment; it is descriptive for review and not valid for pre-shipment forecasting unless replaced by planned promise fields.",
            ],
        },
    }


def build_html(rows, quality, evidence):
    payload = json.dumps({"rows": rows, "quality": quality, "evidence": evidence}, ensure_ascii=False)
    template = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>零售供应链经营风险专家看板</title>
  <style>
    :root {
      --ink:#17202a; --muted:#687382; --line:#dde3ea; --panel:#ffffff; --bg:#f4f7fa;
      --blue:#2563eb; --cyan:#0891b2; --green:#15803d; --amber:#b45309; --red:#be123c;
      --soft-blue:#eaf1ff; --soft-green:#e8f6ee; --soft-amber:#fff4db; --soft-red:#ffe8ee;
    }
    * { box-sizing:border-box; }
    body { margin:0; font-family:"Segoe UI", Arial, "Microsoft YaHei", sans-serif; color:var(--ink); background:var(--bg); }
    .appbar { height:64px; display:flex; align-items:center; padding:0 28px; background:#0f172a; color:white; box-shadow:0 2px 16px rgba(15,23,42,.16); }
    .appbar h1 { margin:0; font-size:20px; letter-spacing:0; font-weight:700; }
    main { max-width:1440px; margin:0 auto; padding:22px; }
    .tabs { display:flex; gap:8px; margin:4px 0 18px; flex-wrap:wrap; }
    button { font:inherit; }
    .tab, .dim-btn { border:1px solid var(--line); background:white; color:#273244; padding:9px 14px; border-radius:8px; cursor:pointer; }
    .tab.active, .dim-btn.active { background:#17202a; color:white; border-color:#17202a; }
    .page { display:none; }
    .page.active { display:block; }
    .grid { display:grid; gap:16px; }
    .overview-grid { grid-template-columns:1.35fr .95fr; align-items:start; }
    .panel { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:16px; box-shadow:0 8px 24px rgba(15,23,42,.05); }
    .panel h2, .panel h3 { margin:0 0 12px; font-size:16px; letter-spacing:0; }
    .context { color:var(--muted); font-size:13px; line-height:1.55; margin:0 0 14px; }
    .judgment { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
    .finding { border-left:4px solid var(--blue); background:#f8fbff; padding:10px 11px; border-radius:6px; font-size:13px; line-height:1.45; min-height:64px; }
    .kpi-matrix { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; }
    .kpi { background:#f8fafc; border:1px solid #e6edf3; border-radius:8px; padding:10px; min-width:0; }
    .kpi .label { color:var(--muted); font-size:12px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    .kpi .value { font-size:20px; font-weight:750; margin-top:4px; overflow-wrap:anywhere; }
    .kpi .note { color:var(--muted); font-size:11px; margin-top:4px; line-height:1.35; }
    .two-col { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }
    .three-col { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; }
    .chart { min-height:260px; }
    svg { width:100%; height:100%; display:block; }
    .bar-row { display:grid; grid-template-columns:minmax(86px,1.2fr) minmax(130px,2fr) 72px; gap:10px; align-items:center; font-size:12px; margin:8px 0; }
    .bar-track { height:10px; background:#edf2f7; border-radius:999px; overflow:hidden; }
    .bar-fill { height:100%; background:linear-gradient(90deg,var(--cyan),var(--blue)); border-radius:999px; }
    .queue { display:grid; gap:9px; }
    .queue-item { display:grid; grid-template-columns:72px 1fr auto; gap:12px; align-items:center; border:1px solid #e6edf3; background:#fbfdff; border-radius:8px; padding:10px; }
    .badge { display:inline-flex; align-items:center; justify-content:center; min-width:58px; padding:5px 8px; border-radius:999px; font-size:12px; font-weight:700; }
    .stable { background:var(--soft-green); color:var(--green); }
    .watch { background:var(--soft-amber); color:var(--amber); }
    .high { background:var(--soft-red); color:var(--red); }
    .selector-panel { display:grid; gap:12px; }
    .dim-grid { display:flex; gap:8px; flex-wrap:wrap; }
    select { border:1px solid var(--line); border-radius:8px; padding:10px 12px; min-width:280px; background:white; color:var(--ink); }
    .focus-layout { grid-template-columns:1fr 1fr; }
    .wide { grid-column:1 / -1; }
    table { width:100%; border-collapse:collapse; font-size:12px; }
    th, td { text-align:left; border-bottom:1px solid #e8edf3; padding:8px 7px; vertical-align:top; }
    th { color:#425066; background:#f8fafc; font-weight:700; position:sticky; top:0; }
    .table-wrap { max-height:360px; overflow:auto; border:1px solid #e8edf3; border-radius:8px; }
    details { background:white; border:1px solid var(--line); border-radius:8px; padding:12px 14px; }
    summary { cursor:pointer; font-weight:700; }
    .boundary-list { color:var(--muted); line-height:1.55; }
    .small { font-size:12px; color:var(--muted); }
    @media (max-width: 980px) {
      main { padding:14px; }
      .overview-grid, .two-col, .three-col, .focus-layout { grid-template-columns:1fr; }
      .judgment, .kpi-matrix { grid-template-columns:repeat(2,minmax(0,1fr)); }
      .queue-item { grid-template-columns:1fr; }
      select { width:100%; min-width:0; }
    }
    @media (max-width: 560px) {
      .appbar { padding:0 16px; }
      .appbar h1 { font-size:17px; }
      .judgment, .kpi-matrix { grid-template-columns:1fr; }
      .bar-row { grid-template-columns:1fr; gap:4px; }
    }
  </style>
</head>
<body>
  <header class="appbar"><h1>零售供应链经营风险专家看板</h1></header>
  <main>
    <nav class="tabs" aria-label="dashboard pages">
      <button class="tab active" data-page="overview">总览主页</button>
      <button class="tab" data-page="focus">专项分析</button>
    </nav>

    <section id="overview" class="page active">
      <div class="grid overview-grid">
        <section class="panel">
          <h2>经营判断</h2>
          <p class="context" id="overviewContext"></p>
          <div class="judgment" id="findings"></div>
        </section>
        <section class="panel">
          <h2>紧凑 KPI 矩阵</h2>
          <div class="kpi-matrix" id="kpiMatrix"></div>
        </section>
      </div>
      <div class="grid two-col" style="margin-top:16px;">
        <section class="panel">
          <h2>行动优先队列</h2>
          <div class="queue" id="priorityQueue"></div>
        </section>
        <section class="panel">
          <h2>风险构成</h2>
          <div class="chart" id="riskComposition"></div>
        </section>
      </div>
      <div class="grid two-col" style="margin-top:16px;">
        <section class="panel"><h2>品类收入与利润</h2><div id="categoryBars"></div></section>
        <section class="panel"><h2>地区风险暴露</h2><div id="regionBars"></div></section>
        <section class="panel"><h2>发货方式经济性</h2><div id="shipModeBars"></div></section>
        <section class="panel"><h2>月度销售、利润与风险</h2><div class="chart" id="monthlyTrend"></div></section>
      </div>
      <div style="margin-top:16px;">
        <details>
          <summary>Data Boundaries And Prediction Applicability</summary>
          <ul class="boundary-list" id="boundaries"></ul>
        </details>
      </div>
    </section>

    <section id="focus" class="page">
      <section class="panel selector-panel">
        <div class="dim-grid" id="dimensionButtons"></div>
        <div>
          <select id="entitySelect" aria-label="选择分析对象"></select>
        </div>
        <p class="context" id="focusContext"></p>
      </section>
      <section class="panel" style="margin-top:16px;">
        <h2>选定范围记分卡</h2>
        <div class="kpi-matrix" id="focusKpis"></div>
      </section>
      <div class="grid focus-layout" style="margin-top:16px;">
        <section class="panel"><h2>对比网络平均</h2><div class="chart" id="peerComparison"></div></section>
        <section class="panel"><h2>风险驱动构成</h2><div class="chart" id="focusRiskComposition"></div></section>
        <section class="panel wide"><h2>时间趋势</h2><div class="chart" id="focusTrend"></div></section>
        <section class="panel"><h2>收入、利润率与风险象限</h2><div class="chart" id="focusScatter"></div></section>
        <section class="panel"><h2>驱动拆解</h2><div id="focusDrivers"></div></section>
        <section class="panel wide">
          <h2>相关优先记录</h2>
          <div class="table-wrap"><table id="focusTable"></table></div>
        </section>
      </div>
    </section>
  </main>

  <script>
    const DATA = __DATA_JSON__;
    const rows = DATA.rows;
    const quality = DATA.quality;
    const evidence = DATA.evidence;
    const dims = [
      ["region", "Region"],
      ["state", "State"],
      ["city", "City"],
      ["category", "Category"],
      ["sub_category", "Sub-category"],
      ["product_id", "SKU"],
      ["product_name", "Product"],
      ["ship_mode", "Transport mode"],
      ["retail_sales_people", "Sales owner"],
      ["return_service_state", "Return state"],
      ["risk_band", "Risk band"],
      ["segment", "Segment"]
    ];
    let activeDim = "region";

    const fmtMoney = new Intl.NumberFormat("en-US", {style:"currency", currency:"USD", notation:"compact", maximumFractionDigits:1});
    const fmtNum = new Intl.NumberFormat("en-US", {maximumFractionDigits:1});
    const esc = v => String(v ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));
    const sum = (items, field) => items.reduce((s, r) => s + Number(r[field] || 0), 0);
    const avg = (items, field) => items.length ? sum(items, field) / items.length : 0;
    const pctText = v => `${(Number(v || 0) * 100).toFixed(1)}%`;
    const bandClass = band => band === "High" ? "high" : (band === "Watch" ? "watch" : "stable");

    function group(items, field) {
      const map = new Map();
      items.forEach(row => {
        const key = row[field] || "Unknown";
        if (!map.has(key)) map.set(key, []);
        map.get(key).push(row);
      });
      return Array.from(map, ([name, vals]) => {
        const sales = sum(vals, "sales"), profit = sum(vals, "profit");
        return {
          name, records: vals.length, sales, profit,
          margin: sales ? profit / sales : 0,
          returnRate: vals.filter(r => Number(r.returned_flag || 0)).length / Math.max(vals.length, 1),
          avgRisk: avg(vals, "current_state_risk_score"),
          anomaly: vals.filter(r => Number(r.anomaly_flag || 0)).length,
          high: vals.filter(r => r.risk_band === "High").length,
          avgLead: vals.filter(r => r.fulfillment_time_days !== "").reduce((s, r) => s + Number(r.fulfillment_time_days || 0), 0) / Math.max(vals.filter(r => r.fulfillment_time_days !== "").length, 1)
        };
      }).sort((a, b) => b.sales - a.sales);
    }

    function kpi(label, value, note) {
      return `<div class="kpi"><div class="label" title="${esc(label)}">${esc(label)}</div><div class="value">${esc(value)}</div><div class="note">${esc(note || "")}</div></div>`;
    }

    function bars(el, data, metric, color) {
      const max = Math.max(...data.map(d => Math.abs(d[metric] || 0)), 1);
      el.innerHTML = data.map(d => `
        <div class="bar-row">
          <div title="${esc(d.name)}">${esc(String(d.name).slice(0, 24))}</div>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, Math.abs(d[metric] || 0) / max * 100)}%; background:${color || "linear-gradient(90deg,var(--cyan),var(--blue))"}"></div></div>
          <div>${metric === "sales" || metric === "profit" ? fmtMoney.format(d[metric] || 0) : fmtNum.format(d[metric] || 0)}</div>
        </div>`).join("");
    }

    function stackedBar(el, parts) {
      const total = parts.reduce((s, p) => s + p.value, 0) || 1;
      const colors = {Stable:"var(--green)", Watch:"var(--amber)", High:"var(--red)", Return:"#7c3aed", Margin:"#be123c", Discount:"#b45309", Fulfillment:"#0891b2"};
      const segments = parts.map(p => `<div title="${esc(p.label)} ${p.value}" style="height:22px;width:${p.value / total * 100}%;background:${colors[p.key] || "var(--blue)"}"></div>`).join("");
      const legend = parts.map(p => `<span class="badge ${p.key === "High" ? "high" : p.key === "Watch" ? "watch" : p.key === "Stable" ? "stable" : ""}" style="margin:4px 6px 0 0;">${esc(p.label)} ${p.value}</span>`).join("");
      el.innerHTML = `<div style="display:flex;overflow:hidden;border-radius:999px;border:1px solid #e5eaf1;">${segments}</div><div style="margin-top:12px;">${legend}</div>`;
    }

    function lineChart(el, data) {
      const w = 760, h = 250, p = 34;
      if (!data.length) { el.innerHTML = "<p class='small'>No date data available.</p>"; return; }
      const maxSales = Math.max(...data.map(d => d.sales), 1);
      const minProfit = Math.min(...data.map(d => d.profit), 0);
      const maxProfit = Math.max(...data.map(d => d.profit), 1);
      const x = i => p + i * (w - p * 2) / Math.max(data.length - 1, 1);
      const ySales = v => h - p - v / maxSales * (h - p * 2);
      const yProfit = v => h - p - (v - minProfit) / Math.max(maxProfit - minProfit, 1) * (h - p * 2);
      const salesPath = data.map((d, i) => `${i ? "L" : "M"}${x(i)},${ySales(d.sales)}`).join(" ");
      const profitPath = data.map((d, i) => `${i ? "L" : "M"}${x(i)},${yProfit(d.profit)}`).join(" ");
      el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" role="img">
        <line x1="${p}" y1="${h-p}" x2="${w-p}" y2="${h-p}" stroke="#d9e1ea"/>
        <path d="${salesPath}" fill="none" stroke="var(--blue)" stroke-width="3"/>
        <path d="${profitPath}" fill="none" stroke="var(--green)" stroke-width="3"/>
        ${data.map((d,i)=>`<circle cx="${x(i)}" cy="${ySales(d.sales)}" r="3" fill="var(--blue)"><title>${esc(d.name)} sales ${fmtMoney.format(d.sales)}</title></circle>`).join("")}
        ${data.filter((_,i)=>i%Math.ceil(data.length/8)===0).map((d,i)=>`<text x="${x(i*Math.ceil(data.length/8))}" y="${h-8}" font-size="11" fill="#687382">${esc(d.name)}</text>`).join("")}
        <text x="${p}" y="18" font-size="12" fill="var(--blue)">Sales</text><text x="${p+56}" y="18" font-size="12" fill="var(--green)">Profit</text>
      </svg>`;
    }

    function peerChart(el, selected) {
      const network = rows;
      const metrics = [
        ["Return rate", selected.filter(r => Number(r.returned_flag || 0)).length / Math.max(selected.length, 1), network.filter(r => Number(r.returned_flag || 0)).length / network.length, true],
        ["High risk rate", selected.filter(r => r.risk_band === "High").length / Math.max(selected.length, 1), network.filter(r => r.risk_band === "High").length / network.length, true],
        ["Avg risk", avg(selected, "current_state_risk_score"), avg(network, "current_state_risk_score"), false],
        ["Cost/revenue proxy", avg(selected, "cost_to_revenue_proxy"), avg(network, "cost_to_revenue_proxy"), true],
        ["Margin", sum(selected, "profit") / Math.max(sum(selected, "sales"), 1), sum(network, "profit") / Math.max(sum(network, "sales"), 1), true]
      ];
      const max = Math.max(...metrics.flatMap(m => [Math.abs(m[1]), Math.abs(m[2])]), 1);
      el.innerHTML = metrics.map(m => `
        <div style="margin:11px 0;">
          <div class="small">${esc(m[0])}: selected ${m[3] ? pctText(m[1]) : fmtNum.format(m[1])} / network ${m[3] ? pctText(m[2]) : fmtNum.format(m[2])}</div>
          <div class="bar-track" style="margin-top:5px;"><div class="bar-fill" style="width:${Math.max(2, Math.abs(m[1]) / max * 100)}%;background:var(--blue)"></div></div>
          <div class="bar-track" style="margin-top:4px;"><div class="bar-fill" style="width:${Math.max(2, Math.abs(m[2]) / max * 100)}%;background:#9aa8b6"></div></div>
        </div>`).join("");
    }

    function scatter(el, items) {
      const data = items.slice().sort((a,b)=>Number(b.sales||0)-Number(a.sales||0)).slice(0, 180);
      const w = 760, h = 280, p = 36;
      const maxSales = Math.max(...data.map(d => Number(d.sales || 0)), 1);
      const margins = data.map(d => Number(d.estimated_margin_pct || 0));
      const minM = Math.min(...margins, -0.2), maxM = Math.max(...margins, 0.4);
      const x = v => p + Number(v || 0) / maxSales * (w - p * 2);
      const y = v => h - p - (Number(v || 0) - minM) / Math.max(maxM - minM, .01) * (h - p * 2);
      el.innerHTML = `<svg viewBox="0 0 ${w} ${h}">
        <line x1="${p}" y1="${h-p}" x2="${w-p}" y2="${h-p}" stroke="#d9e1ea"/>
        <line x1="${p}" y1="${p}" x2="${p}" y2="${h-p}" stroke="#d9e1ea"/>
        <line x1="${p}" y1="${y(0)}" x2="${w-p}" y2="${y(0)}" stroke="#f0b6c2" stroke-dasharray="4 4"/>
        ${data.map(d => `<circle cx="${x(d.sales)}" cy="${y(d.estimated_margin_pct)}" r="${3 + Math.min(8, Number(d.current_state_risk_score||0)/14)}" fill="${d.risk_band==="High" ? "var(--red)" : d.risk_band==="Watch" ? "var(--amber)" : "var(--green)"}" opacity=".72"><title>${esc(d.order_id)} | ${fmtMoney.format(d.sales)} | margin ${pctText(d.estimated_margin_pct)} | risk ${d.current_state_risk_score}</title></circle>`).join("")}
        <text x="${p}" y="18" font-size="12" fill="#687382">Sales vs margin proxy; point size follows risk</text>
      </svg>`;
    }

    function renderOverview() {
      const overall = evidence.overall;
      document.getElementById("overviewContext").textContent = `Scope: ${overall.records.toLocaleString("zh-CN")} retail order lines. Supported diagnostics include revenue, profit, discount, return/service risk, fulfillment-time proxy, geography, product/SKU, transport mode, and sales owner.`;
      document.getElementById("findings").innerHTML = evidence.executive_findings.map(f => `<div class="finding">${esc(f)}</div>`).join("");
      document.getElementById("kpiMatrix").innerHTML = [
        kpi("Total revenue", fmtMoney.format(overall.total_sales), "source Sales field"),
        kpi("Profit", fmtMoney.format(overall.total_profit), `margin ${pctText(overall.estimated_margin_pct)}`),
        kpi("Return/service exposure", fmtMoney.format(evidence.revenue_exposure.return_service_revenue_exposure), "proxy, not inspection failure"),
        kpi("Negative-profit exposure", fmtMoney.format(evidence.revenue_exposure.negative_profit_revenue_exposure), "pricing / discount pressure"),
        kpi("High-risk exposure", fmtMoney.format(evidence.revenue_exposure.high_risk_revenue_exposure), "current-state triage"),
        kpi("Anomaly review count", evidence.revenue_exposure.anomaly_records.toLocaleString("zh-CN"), "return, margin, discount, timing"),
        kpi("Avg fulfillment proxy", `${fmtNum.format(overall.avg_fulfillment_days)} days`, "Order Date to Ship Date"),
        kpi("Cost/revenue proxy", pctText(overall.cost_to_revenue_proxy), "Sales minus Profit over Sales")
      ].join("");
      const queue = evidence.priority_records.slice(0, 6);
      document.getElementById("priorityQueue").innerHTML = queue.map(r => `
        <div class="queue-item">
          <span class="badge ${bandClass(r.risk_band)}">${esc(r.risk_band)}</span>
          <div><b>${esc(r.order_id)}</b> · ${esc(r.region)} / ${esc(r.category)} · ${fmtMoney.format(r.sales || 0)}<div class="small">${esc(r.action)}</div></div>
          <div class="small">${esc(r.owner)}<br>priority ${fmtNum.format(r.priority_score)}</div>
        </div>`).join("");
      stackedBar(document.getElementById("riskComposition"), [
        {key:"Stable", label:"Stable", value:evidence.risk_composition.risk_band_counts.Stable || 0},
        {key:"Watch", label:"Watch", value:evidence.risk_composition.risk_band_counts.Watch || 0},
        {key:"High", label:"High", value:evidence.risk_composition.risk_band_counts.High || 0}
      ]);
      bars(document.getElementById("categoryBars"), group(rows, "category").slice(0, 8), "sales");
      bars(document.getElementById("regionBars"), group(rows, "region").slice(0, 8), "avgRisk", "linear-gradient(90deg,var(--amber),var(--red))");
      bars(document.getElementById("shipModeBars"), group(rows, "ship_mode").slice(0, 8), "sales");
      lineChart(document.getElementById("monthlyTrend"), group(rows.filter(r => r.order_month !== "Unknown"), "order_month").sort((a,b)=>String(a.name).localeCompare(String(b.name))));
      document.getElementById("boundaries").innerHTML = quality.source_limitations.map(x => `<li>${esc(x)}</li>`).join("") + `<li>${esc(evidence.model_boundaries.no_free_lunch)}</li>`;
    }

    function renderDimButtons() {
      const box = document.getElementById("dimensionButtons");
      box.innerHTML = dims.map(([key, label]) => `<button class="dim-btn ${key===activeDim ? "active" : ""}" data-dim="${key}">${esc(label)}</button>`).join("");
      box.querySelectorAll("button").forEach(btn => btn.addEventListener("click", () => {
        activeDim = btn.dataset.dim;
        renderDimButtons();
        fillEntities();
      }));
    }

    function fillEntities() {
      const select = document.getElementById("entitySelect");
      const options = group(rows, activeDim).slice(0, 250);
      select.innerHTML = options.map(x => `<option value="${esc(x.name)}">${esc(x.name)} · ${fmtMoney.format(x.sales)}</option>`).join("");
      renderFocus();
    }

    function renderFocus() {
      const label = dims.find(d => d[0] === activeDim)[1];
      const selectedValue = document.getElementById("entitySelect").value;
      const selected = rows.filter(r => String(r[activeDim] || "Unknown") === selectedValue);
      const sales = sum(selected, "sales"), profit = sum(selected, "profit");
      const low = selected.filter(r => r.risk_band === "High").length;
      const returned = selected.filter(r => Number(r.returned_flag || 0)).length;
      const anomaly = selected.filter(r => Number(r.anomaly_flag || 0)).length;
      document.getElementById("focusContext").textContent = `${label}: ${selectedValue}. This scope covers ${selected.length.toLocaleString("zh-CN")} records and ${fmtMoney.format(sales)} sales; all charts below refresh from the selected scope and use the network as benchmark where labeled.`;
      document.getElementById("focusKpis").innerHTML = [
        kpi("Revenue", fmtMoney.format(sales), `${pctText(sales / Math.max(evidence.overall.total_sales, 1))} of network`),
        kpi("Records", selected.length.toLocaleString("zh-CN"), "selected order lines"),
        kpi("Return count", returned.toLocaleString("zh-CN"), `rate ${pctText(returned / Math.max(selected.length, 1))}`),
        kpi("High-risk count", low.toLocaleString("zh-CN"), "current-state risk band"),
        kpi("Avg risk score", fmtNum.format(avg(selected, "current_state_risk_score")), "0-100 triage"),
        kpi("Anomaly count", anomaly.toLocaleString("zh-CN"), "records requiring review"),
        kpi("Cost/revenue proxy", pctText(avg(selected, "cost_to_revenue_proxy")), "average line proxy"),
        kpi("Margin proxy", pctText(profit / Math.max(sales, 1)), `${fmtMoney.format(profit)} profit`)
      ].join("");
      peerChart(document.getElementById("peerComparison"), selected);
      stackedBar(document.getElementById("focusRiskComposition"), [
        {key:"Stable", label:"Stable", value:selected.filter(r=>r.risk_band==="Stable").length},
        {key:"Watch", label:"Watch", value:selected.filter(r=>r.risk_band==="Watch").length},
        {key:"High", label:"High", value:selected.filter(r=>r.risk_band==="High").length}
      ]);
      lineChart(document.getElementById("focusTrend"), group(selected.filter(r => r.order_month !== "Unknown"), "order_month").sort((a,b)=>String(a.name).localeCompare(String(b.name))));
      scatter(document.getElementById("focusScatter"), selected);
      const driverField = activeDim === "category" ? "sub_category" : activeDim === "region" ? "state" : activeDim === "ship_mode" ? "category" : "category";
      bars(document.getElementById("focusDrivers"), group(selected, driverField).slice(0, 10), "sales");
      const priority = selected.slice().sort((a,b)=>(Number(b.action_priority_score||0)-Number(a.action_priority_score||0))).slice(0, 25);
      document.getElementById("focusTable").innerHTML = `<thead><tr><th>Order</th><th>Where / Product</th><th>Sales</th><th>Profit</th><th>Risk</th><th>Owner action</th></tr></thead><tbody>` +
        priority.map(r => `<tr><td>${esc(r.order_id)}<br><span class="small">${esc(r.order_date)}</span></td><td>${esc(r.region)} / ${esc(r.state)}<br>${esc(r.category)} · ${esc(r.product_name)}</td><td>${fmtMoney.format(r.sales || 0)}</td><td>${fmtMoney.format(r.profit || 0)}<br><span class="small">${pctText(r.estimated_margin_pct)}</span></td><td><span class="badge ${bandClass(r.risk_band)}">${esc(r.risk_band)}</span><br><span class="small">${fmtNum.format(r.current_state_risk_score)}</span></td><td>${esc(r.recommended_owner)}<br><span class="small">${esc(r.recommended_action)}</span></td></tr>`).join("") + `</tbody>`;
    }

    document.querySelectorAll(".tab").forEach(tab => tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
      document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(tab.dataset.page).classList.add("active");
      if (tab.dataset.page === "focus") renderFocus();
    }));
    document.getElementById("entitySelect").addEventListener("change", renderFocus);
    renderOverview();
    renderDimButtons();
    fillEntities();
  </script>
</body>
</html>"""
    return template.replace("__DATA_JSON__", payload)


def write_guide(path, quality, evidence):
    content = """# Dashboard Guide

## 使用方式

打开 `dashboard/supply_chain_dashboard.html`。该文件为单一离线入口，不依赖外部网络资源。

## 页面结构

- `总览主页`：用于领导层快速查看整体销售、利润、退货服务风险、履约时长、折扣/利润异常和行动优先级。
- `专项分析`：先选择分析维度，再选择具体对象；记分卡、网络平均对比、风险构成、时间趋势、散点象限、驱动拆解和相关优先记录会同步刷新。

## 指标边界

- `Sales` 保留为源数据收入字段，不用单价乘数量重算。
- `Profit` 为源数据利润字段。
- `estimated_margin_pct` = Profit / Sales。
- `cost_to_revenue_proxy` = (Sales - Profit) / Sales，是成本压力代理，不是真实履约成本。
- `fulfillment_time_days` = Ship Date - Order Date，是履约时长代理。
- `return_service_state` 来自 Returned 字段，仅代表退货/服务闭环风险，不代表正式质量检验失败。
- `current_state_risk_score` 是透明的当前状态优先级分数，不是预测模型。

## 不支持的供应链指标

库存、供应商、承运商和正式质检字段缺失，因此看板不会展示库存周转、缺货、供应商风险、承运商绩效或质检 Fail/Pending KPI。
"""
    path.write_text(content, encoding="utf-8")


def write_report(path, quality, evidence):
    overall = evidence["overall"]
    exposure = evidence["revenue_exposure"]
    findings = "\n".join("- " + item for item in evidence["executive_findings"])
    limitations = "\n".join("- " + item for item in quality["source_limitations"])
    leakage = "\n".join("- " + item for item in evidence["model_boundaries"]["leakage_checks"])
    content = f"""# Supply Chain Data Analysis Report

## 1. Executive One-Page Brief

This retail supply chain dashboard analyzes {overall['records']:,} order lines from the workbook. Total sales are {short_money(overall['total_sales'])}, profit is {short_money(overall['total_profit'])}, and the estimated margin is {pct(overall['estimated_margin_pct'])}. The strongest actionable signals are returned-order service exposure, negative-profit exposure, discount pressure, and fulfillment-time variation.

{findings}

## 2. Data Scope And Reliability

Source workbook: `Retail-Supply-Chain-Sales-Dataset.xlsx`.

Active sheet: `Retails Order Full Dataset`.

Rows: {quality['source']['rows']:,}. Columns: {quality['source']['columns']}.

Supported field families: revenue/sales, profit, quantity, discount, order and ship dates, geography, product/SKU/category, transport mode proxy, sales owner, and return state.

Reliability boundaries:

{limitations}

## 3. Dashboard Theme And Page Design Rationale

The dashboard uses a title-only header, a calm executive overview, and a focused investigation page. The overview avoids a wall of KPI cards by combining evidence-backed judgment, compact KPIs, priority action queue, risk composition, and a small number of high-signal visuals. The focused page is chart-led: entity selection refreshes scorecard, peer comparison, risk composition, time trend, scatter/quadrant, driver breakdown, and the action table.

## 4. KPI And Proxy Definitions

- `Sales`: source-provided revenue field; preserved as authoritative.
- `Profit`: source-provided profit field.
- `estimated_margin_pct`: Profit / Sales.
- `estimated_cost_proxy`: Sales - Profit.
- `cost_to_revenue_proxy`: (Sales - Profit) / Sales.
- `fulfillment_time_days`: Ship Date minus Order Date; descriptive timing proxy.
- `return_service_revenue_exposure`: Sales for rows marked Returned.
- `negative_profit_revenue_exposure`: Sales for rows with Profit below zero.
- `high_discount_revenue_exposure`: Sales for rows above the discount pressure rule.
- `current_state_risk_score`: transparent triage score combining return, margin, fulfillment, discount, and revenue-at-risk signals.

## 5. Overview Findings

Revenue concentration is strongest in the leading regions and categories shown in the overview. Profit pressure is materially different from sales scale: high-sales records can still require action when discounts, returns, or negative profit are present.

Inventory and supplier views are not shown because the source lacks inventory and supplier fields. Formal quality inspection is also absent; Returned is treated as a service/return risk proxy only. Transport economics are shown by Ship Mode, not carrier.

## 6. Focused-Analysis Use Cases

Operators can review Region, State, City, Category, Sub-category, SKU, Product, Transport mode, Sales owner, Return state, Risk band, and Segment. Recommended process:

1. Start with Region or Category to locate major exposure.
2. Switch to Risk band or Return state to isolate exception pools.
3. Use SKU/Product and Sales owner to assign actions.
4. Review the priority table sorted by action priority score.

## 7. Risk Exposure And Action Priority

- Return/service revenue exposure: {short_money(exposure['return_service_revenue_exposure'])}.
- Negative-profit revenue exposure: {short_money(exposure['negative_profit_revenue_exposure'])}.
- High-discount revenue exposure: {short_money(exposure['high_discount_revenue_exposure'])}.
- Extended-fulfillment revenue exposure: {short_money(exposure['extended_fulfillment_revenue_exposure'])}.
- High-risk current-state exposure: {short_money(exposure['high_risk_revenue_exposure'])}.
- Anomaly review records: {exposure['anomaly_records']:,}.

The action-priority score is designed for operating triage. It should help route work to customer service, logistics operations, sales operations, finance, or regional operating teams.

## 8. Segmentation And Exception Review

The strongest segmentation lenses are geography, product/category, ship mode, sales owner, return state, and risk band. Exceptions should be reviewed in the focused page rather than from a static table because peer comparison and driver charts reveal whether an entity is materially different from the network.

## 9. Model Applicability, No Free Lunch Reasoning, And Leakage Checks

Scores are current-state triage, not future forecasts. No verified future target is present in the workbook. A predictive model would require a clearly defined outcome, a time-based validation design, decision-time feature confirmation, and baseline comparison.

No Free Lunch reasoning: {evidence['model_boundaries']['no_free_lunch']}

Leakage checks:

{leakage}

## 10. Recommendations And Data Collection Plan

1. Add inventory fields: on-hand, committed stock, reorder point, stockout events, and replenishment date.
2. Add supplier/vendor and carrier fields for supplier and transport accountability.
3. Add promised date, delivery date, on-time flag, and service-level target for true SLA analysis.
4. Add return reason, quality inspection result, closure date, and corrective action owner.
5. Add decision-time snapshots if the organization wants predictive prioritization rather than descriptive triage.
"""
    path.write_text(content, encoding="utf-8")


def write_readme(path):
    content = """# Retail Supply Chain Sales Expert Dashboard

This folder contains a complete offline supply chain analytics package generated from `archive/Retail-Supply-Chain-Sales-Dataset.xlsx`.

## Entry Point

Open `dashboard/supply_chain_dashboard.html`.

## Contents

- `data/raw/Retail-Supply-Chain-Sales-Dataset.xlsx`: preserved source workbook copy.
- `data/raw/raw_source_extract.csv`: raw extract from the active Excel sheet.
- `data/processed/cleaned_or_enriched_data.csv`: normalized and enriched records.
- `data/processed/data_quality_report.json`: schema, field coverage, quality checks, and unsupported KPI boundaries.
- `data/processed/analytics_evidence.json`: reconciled KPIs, exposures, groupings, findings, priority records, and model boundaries.
- `dashboard/supply_chain_dashboard.html`: the single user-facing dashboard entrypoint.
- `reports/dashboard_guide.md`: dashboard usage guide.
- `reports/supply_chain_data_analysis_report.md`: standalone expert report.
- `scripts/build_supply_chain_dashboard.py`: reproducible build script.

## Rebuild

```powershell
python .\\scripts\\build_supply_chain_dashboard.py
```

Or provide another workbook:

```powershell
python .\\scripts\\build_supply_chain_dashboard.py D:\\path\\to\\Retail-Supply-Chain-Sales-Dataset.xlsx
```
"""
    path.write_text(content, encoding="utf-8")


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
    if not source.exists():
        raise FileNotFoundError("Source workbook not found: %s" % source)

    raw_dir = PROJECT_DIR / "data" / "raw"
    processed_dir = PROJECT_DIR / "data" / "processed"
    dashboard_dir = PROJECT_DIR / "dashboard"
    reports_dir = PROJECT_DIR / "reports"
    for directory in (raw_dir, processed_dir, dashboard_dir, reports_dir, PROJECT_DIR / "scripts"):
        directory.mkdir(parents=True, exist_ok=True)

    raw_target = raw_dir / source.name
    if source.resolve() != raw_target.resolve():
        shutil.copy2(str(source), str(raw_target))

    records, original_headers, normalized_headers, sheet_names = read_xlsx(source)
    raw_csv_rows = []
    for row in records:
        out = {}
        for key, value in row.items():
            if isinstance(value, (datetime, date)):
                out[key] = value.isoformat()
            else:
                out[key] = value
        raw_csv_rows.append(out)
    write_csv(raw_dir / "raw_source_extract.csv", raw_csv_rows)

    enriched, thresholds = enrich_records(records)
    quality = build_quality_report(enriched, original_headers, normalized_headers, sheet_names)
    evidence = build_evidence(enriched, thresholds)

    write_csv(processed_dir / "cleaned_or_enriched_data.csv", enriched)
    (processed_dir / "data_quality_report.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    (processed_dir / "analytics_evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    (dashboard_dir / "supply_chain_dashboard.html").write_text(build_html(enriched, quality, evidence), encoding="utf-8")
    write_guide(reports_dir / "dashboard_guide.md", quality, evidence)
    write_report(reports_dir / "supply_chain_data_analysis_report.md", quality, evidence)
    write_readme(PROJECT_DIR / "README.md")

    print(json.dumps({
        "project_dir": str(PROJECT_DIR),
        "dashboard": str(dashboard_dir / "supply_chain_dashboard.html"),
        "rows": len(enriched),
        "total_sales": evidence["overall"]["total_sales"],
        "total_profit": evidence["overall"]["total_profit"],
        "anomaly_records": evidence["revenue_exposure"]["anomaly_records"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
