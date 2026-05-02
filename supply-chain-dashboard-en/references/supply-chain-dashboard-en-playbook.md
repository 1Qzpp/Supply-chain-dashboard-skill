# Supply Chain Dashboard EN Playbook

This playbook defines the standard for an English supply chain analytics product: a title-only app bar, a calm overview page, and a focused-analysis page that diagnoses selected entities through linked visuals.

## 1. Delivery Contract

Create one project folder per run:

```text
dashboard/supply_chain_dashboard.html
scripts/build_supply_chain_dashboard.py
data/raw/
data/processed/cleaned_or_enriched_data.csv
data/processed/data_quality_report.json
data/processed/analytics_evidence.json
reports/dashboard_guide.md
reports/supply_chain_data_analysis_report.md
README.md
```

Generate only one user-facing dashboard entrypoint.

## 2. App Bar Rule

The app bar must contain only the dashboard title:

```html
<header class="appbar">
  <h1>Supply Chain Operations Dashboard</h1>
</header>
```

Do not place subtitles, badges, row counts, current filters, data scope, selected entity labels, or source metadata in the app bar. Put those details in the page body, collapsible notes, reports, or tooltips.

## 3. Page Architecture

Build two pages inside one offline HTML dashboard.

### Overview

Purpose: make the whole operating state readable at a glance.

Include:

- operating judgment panel;
- compact KPI matrix, not a long strip of oversized cards;
- risk exposure composition;
- priority action queue;
- product/category revenue or SKU value concentration;
- inventory health and stock pressure when fields exist;
- supplier risk and quality closure when fields exist;
- transport cost, route, carrier, or mode economics when fields exist;
- collapsible data boundaries and prediction applicability.

Design requirements:

- Keep KPI cards compact and visually secondary to the business judgment.
- Use short currency formatting in cards, such as `US$578K`, to prevent overflow.
- Put full precision in reports, evidence files, or tooltips only.
- Choose fewer, stronger modules instead of showing every chart and table at once.

### Focused Analysis

Purpose: let users choose a specific entity or condition set and investigate operational drivers.

Include:

- visible dimension controls when there are 12 or fewer supported dimensions;
- selected-scope scorecard;
- comparison against network average;
- driver breakdowns;
- recommended actions and owner/function;
- related records sorted by action priority.

Supported dimensions:

- city or region;
- supplier;
- SKU;
- product/category;
- route;
- carrier;
- transport mode;
- quality state;
- inventory state;
- risk band.

Only show dimensions supported by the dataset.

## 4. Field Detection

Detect field families:

```python
FIELD_GROUPS = {
    "sku": ["sku", "product_id", "item_id", "product code", "material"],
    "category": ["category", "product_type", "product category", "sub_category"],
    "sales": ["sales", "revenue", "revenue_generated", "amount", "net sales"],
    "quantity": ["quantity", "number_of_products_sold", "units_sold", "order quantity"],
    "inventory": ["stock", "stock_levels", "inventory", "availability"],
    "date": ["order_date", "ship_date", "delivery_date", "date", "period"],
    "region": ["region", "location", "state", "province", "city", "country"],
    "supplier": ["supplier", "supplier_name", "vendor", "manufacturer"],
    "lead_time": ["lead_time", "lead_times", "supplier_lead_time", "cycle time"],
    "quality": ["inspection", "inspection_results", "defect", "defect_rate", "quality"],
    "cost": ["cost", "costs", "shipping_cost", "transport_cost", "manufacturing_cost"],
    "carrier": ["carrier", "shipping_carrier"],
    "route": ["route", "routes", "lane"],
    "transport_mode": ["transportation_modes", "transport_mode", "mode"],
}
```

Also record row count, column count, missing values, duplicate rows, numeric fields, categorical fields, date fields, geography fields, and target availability.

## 5. KPI Engineering

Preserve source revenue when present. Do not recompute revenue unless the source explicitly defines revenue as price multiplied by quantity.

Supported formulas:

```python
estimated_contribution_profit = revenue - costs - manufacturing_costs - shipping_costs
estimated_margin_pct = estimated_contribution_profit / max(revenue, 1) * 100
cost_to_revenue_ratio = total_cost / max(revenue, 1)
stock_to_sales_ratio = stock_levels / max(units_sold, 1)
inventory_turnover_proxy = units_sold / max(stock_levels, 1)
defect_volume_proxy = units_sold * defect_rate_pct / 100
```

Inventory bands:

```text
Critical:  stock_to_sales_ratio < 0.05
Low:       0.05 to < 0.12
Healthy:   0.12 to < 0.30
Overstock: >= 0.30
```

Treat Pending quality records as unresolved risk.

## 6. Risk Exposure And Scoring

Quantify risk in revenue terms:

```python
low_stock_revenue_exposure = revenue where stock_to_sales_ratio < 0.12
inspection_fail_revenue_exposure = revenue where inspection result is Fail
pending_quality_revenue_exposure = revenue where inspection result is Pending
high_risk_supplier_revenue_exposure = revenue where supply risk score >= 60
anomaly_revenue_exposure = revenue where anomaly_flag == 1
```

When prediction is unsupported, use transparent current-state scoring:

```text
low inventory pressure: 35%
lead-time pressure:     20%
defect pressure:        20%
shipping cost pressure: 10%
inspection pressure:    15%
```

Call the score operating priority or current-state triage, not a future forecast.

## 7. Focused Entity Analysis

For a selected entity or condition set, calculate:

- revenue and revenue share;
- record count;
- low-stock count and exposure;
- Fail/Pending count and exposure;
- average risk score;
- anomaly count;
- average cost-to-revenue ratio;
- estimated margin;
- strongest related product, supplier, city, route, carrier, or SKU;
- recommended action.

Compare the selected scope against network averages:

```text
selected low-stock rate vs network low-stock rate
selected Fail/Pending rate vs network quality risk rate
selected average risk vs network average risk
selected cost-to-revenue vs network average cost-to-revenue
```

Sort related records by action priority so the page supports immediate operational follow-up.

## 8. Visual And Interaction Rules

The focused-analysis page must be a chart-led investigation workspace.

- Put dimension buttons above the entity selector.
- Keep the entity selector close to the context sentence.
- Place the KPI scorecard immediately below the selector area.
- Use a responsive diagnostic chart grid on desktop.
- Place trend charts full-width when useful.
- Keep the priority table below the visual diagnosis.
- Avoid dropdown menus that cover charts or KPI cards.
- Avoid turning focused analysis into a wall of KPI cards.

Use consistent risk colors:

- Stable: green;
- Watch: amber;
- High: red or rose.

Use a different color family for revenue/profit visuals than for risk alerts.

## 9. Model Boundaries

Dashboard wording should include:

- `Data Boundaries And Prediction Applicability`
- `Scores are current-state triage, not future forecasts`
- `Prediction requires a verified target and leakage review`

The report must include:

- No Free Lunch reasoning;
- target availability check;
- baseline and validation requirement for supervised models;
- leakage checklist;
- distinction between descriptive diagnosis, segmentation, anomaly review, and prediction.

Leakage checklist:

1. Is every feature known at decision time?
2. Does any feature directly encode the outcome?
3. Was the feature created after delivery, inspection, settlement, or closure?
4. Would an operator realistically have the feature before acting?
5. Does a model rely on a post-outcome field?

## 10. Validation Checklist

Before delivery, verify:

- the app bar contains only the main title;
- the overview page gives a complete business-wide diagnosis;
- KPI cards are compact and do not overflow;
- focused analysis supports selection and updates all panels;
- data scope appears only in the body or reports, not the app bar;
- chart and KPI values reconcile to processed data;
- action priorities are explainable;
- unsupported metrics are omitted or labeled as proxies;
- the report includes No Free Lunch and leakage checks;
- raw data, processed data, evidence files, dashboard, reports, and build script are present.
