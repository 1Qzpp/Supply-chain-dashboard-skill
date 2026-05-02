---
name: supply-chain-dashboard-en
description: |
  Build English-language executive supply chain analytics dashboard products from CSV, Excel, JSON, SQL exports, notebooks, or operational datasets.
  Use when Codex must turn supply chain operating data into a complete analysis package with preserved raw data, cleaned/enriched data,
  explainable KPI engineering, one offline interactive dashboard, a standalone report, data quality evidence, and reproducible build scripts.
  Trigger for requests such as "supply chain dashboard", "inventory and supplier dashboard", "quality and transport diagnostics",
  "executive operations dashboard", "build an interactive dashboard from supply chain data", or "supply chain data analysis report".
  Core constraints: English documentation and English dashboard UI, title-only app bar, calm overview page, linked focused-analysis page,
  no unsupported metrics, explicit proxy labels, revenue-risk exposure, action-priority logic, No Free Lunch reasoning, leakage checks,
  and clear model applicability boundaries.
---

# Supply Chain Dashboard - English Build System

> Build a decision product, not a chart dump. The dashboard should help executives understand exposure and help operators decide what to do next.

## Activation Behavior

After this skill activates, produce English-language deliverables by default. Write all user-facing dashboard copy, report text, README text, chart labels, KPI names, recommendations, and data-boundary notes in English.

Keep code-facing identifiers in English as well: file names, directory names, variable names, JSON keys, CSS classes, and function names. Preserve original source field names when they are needed for traceability.

If the user explicitly asks for another output language or bilingual output, follow the user request. Otherwise, do not ask for language confirmation; proceed in English.

---

## Agentic Protocol

**Core principle: inspect the data evidence first, then design the dashboard. Do not design a page and invent metrics to fill it.**

### Step 1: Classify The Request

Classify the task before acting:

| Type | Signal | Action |
|---|---|---|
| New dashboard | User provides data or asks for a dashboard from operational records | Run the full delivery workflow |
| Dashboard improvement | User has an existing dashboard and asks for better pages, metrics, or report | Inspect the current structure, then revise to this standard |
| Data diagnosis | User asks about inventory, suppliers, quality, transport, cost, or risk | Profile fields and evidence before answering |
| Modeling or prediction | User asks for prediction, scoring, anomaly detection, or model advice | Check target availability, time validity, and leakage risk first |

Decision rule: if a metric is not supported by real fields, do not show it as a formal KPI. If only indirect evidence exists, label the metric as a proxy.

### Step 2: Profile The Data

Identify and record:

- row count, column count, missing values, duplicate rows, and obvious outliers;
- date fields, region fields, product/SKU fields, supplier fields, inventory fields, quality fields, transport fields, cost fields, and revenue fields;
- whether a supervised-learning target exists;
- whether any field is known only after the decision point and may create leakage.

Do not assume field meaning from names alone. Preserve source business meaning, then create normalized code-facing names.

### Step 3: Engineer Supported Metrics

Use only metrics supported by the dataset. Preserve source-provided revenue unless the source explicitly defines revenue as price multiplied by quantity.

Supported supply chain metrics may include:

- revenue, revenue exposure, records;
- low-stock exposure, inventory health, stock-to-sales ratio, inventory turnover proxy;
- inspection Fail/Pending exposure, defect-volume proxy, quality closure;
- supplier risk, lead-time pressure, route/carrier/mode diagnostics;
- cost-to-revenue ratio, estimated contribution profit, margin proxy;
- anomaly flag, current-state risk score, action priority score.

Omit unsupported metrics. Never let a polished visual imply a metric is stronger than the evidence behind it.

### Step 4: Package The Product

Create one complete project folder per run:

```text
project/
  data/
    raw/
      raw_source_file.csv
    processed/
      cleaned_or_enriched_data.csv
      data_quality_report.json
      analytics_evidence.json
  dashboard/
    supply_chain_dashboard.html
  reports/
    dashboard_guide.md
    supply_chain_data_analysis_report.md
  scripts/
    build_supply_chain_dashboard.py
  README.md
```

Generate exactly one user-facing dashboard entrypoint: `dashboard/supply_chain_dashboard.html`.

### Step 5: Build The Dashboard Experience

Build one offline HTML dashboard with two pages:

- `Overview`: the whole operating picture.
- `Focused Analysis`: linked investigation for selected regions, suppliers, SKUs, products, routes, carriers, transport modes, quality states, inventory states, or risk bands.

The top app bar must contain only the main dashboard title. Do not put subtitles, row counts, filter values, selected entities, badges, source metadata, or scope notes in the app bar. Put context and boundaries inside the dashboard body.

### Step 6: Write The Report And Boundaries

The standalone report must explain:

- data scope and reliability;
- KPI and proxy definitions;
- overview findings;
- focused-analysis usage;
- risk exposure and priority actions;
- segmentation, anomalies, and exception review;
- No Free Lunch reasoning;
- target availability;
- leakage checks;
- why current scores are current-state triage, not future forecasts.

---

## Page Standards

### Overview

The overview page should feel like an executive operating brief, not a wall of KPI cards.

Include:

- 4-6 evidence-backed operating judgments;
- compact KPI matrix;
- risk exposure composition;
- priority action queue;
- product/category revenue or SKU value concentration;
- inventory health and stock pressure when inventory fields exist;
- supplier risk and quality closure when supplier and quality fields exist;
- transport cost, route, carrier, or mode economics when those fields exist;
- collapsible data boundaries and prediction applicability notes.

Keep KPI cards compact and secondary to the judgment. Use short currency formats such as `US$578K`. Put full precision in reports, evidence files, or tooltips.

### Focused Analysis

The focused-analysis page must be a chart-led investigation workspace, not a filter form followed by cards and a table.

When 12 or fewer focus dimensions are supported, do not hide the primary dimension control inside a dropdown. Use a visible horizontal button group, segmented control, or compact responsive grid.

Changing the selected dimension must refresh:

- entity selector;
- context sentence;
- KPI scorecard;
- peer comparison visual;
- risk composition visual;
- trend visual when date fields exist;
- driver breakdown visual;
- revenue/profit/risk scatter or quadrant visual when fields support it;
- priority records table.

For each selected entity or condition set, include at least five supported diagnostic modules. Tables provide action evidence; they should not be the main analysis experience.

---

## Visual And Interaction Rules

- Use consistent risk colors: Stable = green, Watch = amber, High = red or rose.
- Use a different color family for revenue/profit visuals than for risk alerts.
- Do not let dropdown menus cover charts or KPI cards.
- Use a responsive two-column diagnostic chart grid on desktop.
- Place trend charts full-width when useful.
- Keep the priority table below the visual diagnosis.
- Ensure mobile text, buttons, and KPI values do not overflow.
- Write concise decision-oriented copy; avoid in-app instructional filler.

---

## Data Adaptation Rules

Apply field support rules strictly:

- If inventory fields are absent, omit stockout, low-stock, inventory turnover, and replenishment KPIs.
- If supplier fields are absent, omit supplier risk and supplier remediation KPIs.
- If inspection or quality fields are absent, omit inspection Fail/Pending KPIs.
- If route or carrier fields are absent, omit lane and carrier performance KPIs.
- If return fields exist, use them as service-closure risk only, not formal quality inspection results.
- If order and ship dates exist, show fulfillment timing as a proxy and document date-quality caveats.
- If revenue and profit/cost fields exist, show margin/profit and cost-pressure proxy diagnostics.

Label proxy metrics plainly, such as `fulfillment gap proxy`, `margin proxy`, or `current-state risk score`.

---

## Validation Checklist

Before delivery, verify:

- canonical output files exist;
- the app bar contains only one main title;
- the overview page is calm, readable, and not dominated by oversized KPI cards;
- KPI values do not overflow on desktop or mobile;
- `Overview` and `Focused Analysis` are both usable;
- dimension buttons are directly visible when there are 12 or fewer supported dimensions;
- tabs, filters, dimension buttons, and entity selectors update metrics, charts, and tables together;
- default focused-analysis charts are nonblank;
- focused analysis includes at least five supported diagnostic modules;
- dashboard values reconcile with processed data and analytics evidence;
- unsupported metrics are omitted or explicitly labeled as proxies;
- the report includes No Free Lunch reasoning and leakage checks;
- the README points users to the dashboard entrypoint, data files, evidence files, and reports.

---

## Reference

Read `references/supply-chain-dashboard-en-playbook.md` before implementing layout, title behavior, overview page, focused analysis, KPI formulas, action-priority logic, report structure, model boundaries, or validation.
