# 供应链运营数据分析报告

## Executive One-Page Brief

| Dimension | Finding |
|---|---|
| Core issue | 当前数据最需要管理的是收入暴露下的库存、质量、供应商和运输组合风险，而不是单纯看销售排名。 |
| Evidence | 低库存记录 54 条，收入暴露 $337,804；Fail 记录 36 条，收入暴露 $190,566；Pending 记录 41 条，收入暴露 $255,730。 |
| Business impact | 高收入 SKU 如果同时处于低库存、质检未闭环或高供应商风险，会同时影响补货、履约、质量拦截和客户服务。 |
| Recommended action | 用行动优先级表分派补货、质量闭环、供应商复盘、运输成本复核和区域保护。 |
| Owner or function | 计划、采购、质量、物流、区域运营共同处理，供应商问题由采购牵头，Pending 质量闭环由质量牵头。 |
| Required data additions | 补充订单日期、发货日期、交付日期、真实准时交付、真实订单完成、未来需求目标和质量闭环日期。 |

## Data Scope And Reliability

- Source rows: 100
- Source columns: 24
- Cleaned rows: 100
- Enriched columns: 55
- Missing values in detected source fields: 0
- Duplicate rows: 0
- Geography field: `location`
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

- Skincare: $241,628
- Haircare: $174,455
- Cosmetics: $161,521

The largest revenue category is **Skincare** at **$241,628**. Revenue protection for this category should start with low-stock SKUs, quality Fail/Pending records, and supplier stability.

## Inventory And Replenishment

Inventory health distribution:

- Low: 28
- Healthy: 28
- Critical: 26
- Overstock: 18

Low and critical inventory records expose **$337,804** across **54** records. These records should be reviewed with revenue and supplier lead time, not just stock quantity. Overstock records should be checked for demand uncertainty, purchase cadence, and possible stock release.

## Supplier Remediation

Supplier management ranking:

- Supplier 4: revenue $86,469, avg risk 70.4, fail rate 66.7%, avg lead time 37.9 days, action supplier remediation
- Supplier 5: revenue $110,343, avg risk 68.4, fail rate 38.9%, avg lead time 37.3 days, action supplier remediation
- Supplier 2: revenue $125,467, avg risk 65.5, fail rate 36.4%, avg lead time 37.3 days, action quality closure
- Supplier 3: revenue $97,796, avg risk 65.3, fail rate 20.0%, avg lead time 34.5 days, action quality closure
- Supplier 1: revenue $157,529, avg risk 60.7, fail rate 22.2%, avg lead time 35.4 days, action replenishment cadence review

The first remediation candidate is **Supplier 4** with average risk **70.4** and fail rate **66.7%**. Supplier review should combine quality failure, pending closure, lead-time pressure, and revenue exposure.

## Transportation And Route Cost

Transportation mode economics:

- Road: revenue $159,315, avg cost-to-revenue 15.4%, avg margin 84.6%, avg shipping cost $6
- Air: revenue $155,735, avg cost-to-revenue 14.8%, avg margin 85.2%, avg shipping cost $6
- Rail: revenue $164,990, avg cost-to-revenue 13.5%, avg margin 86.5%, avg shipping cost $5
- Sea: revenue $97,564, avg cost-to-revenue 10.7%, avg margin 89.3%, avg shipping cost $5

The highest average cost-to-revenue mode is **Road** at **15.4%**. The highest route-carrier pressure is **Route B / Carrier C** at **18.6%**. These combinations should be reviewed before rate negotiation or lane redesign.

## Quality Closure Risk

Inspection distribution:

- Pending: 41
- Fail: 36
- Pass: 23

Quality Fail records expose **$190,566**. Pending records expose **$255,730** and should be treated as unresolved risk rather than a neutral state. Quality closure should prioritize high-revenue records, high defect-volume proxy, and suppliers or regions with concentrated Fail/Pending counts.

## Regional Drill-Down Findings

City profiles:

- Mumbai: revenue $137,755, low-stock 11, Fail 5, Pending 12, avg risk 66.2
- Kolkata: revenue $137,078, low-stock 11, Fail 8, Pending 12, avg risk 66.2
- Chennai: revenue $119,143, low-stock 14, Fail 10, Pending 5, avg risk 65.7
- Bangalore: revenue $102,602, low-stock 7, Fail 5, Pending 8, avg risk 62.7
- Delhi: revenue $81,028, low-stock 11, Fail 8, Pending 4, avg risk 67.0

The highest-revenue city is **Mumbai** at **$137,755**. Regional review should not stop at revenue ranking; each city should be checked for inventory pressure, quality closure, supplier concentration, and transport economics.

## Segmentation And Exception Review

Operating profile distribution:

- Replenishment Focus: 35
- Priority Recovery: 32
- Stable Flow: 21
- Cost Control: 8
- Quality Watch: 4

The dashboard flags **34** records for exception review, representing **$178,116** of revenue. These records should not be deleted automatically. They are a planner review queue for cost, inventory, lead-time, defect, and quality anomalies.

## Priority Actions

Top priority examples:

- SKU60 / Mumbai / Supplier 4: revenue $8,864, inventory Low, inspection Fail, risk 82.8, action replenish, quality review, supplier review, regional protection
- SKU66 / Kolkata / Supplier 5: revenue $8,368, inventory Critical, inspection Fail, risk 81.3, action replenish, quality review, supplier review, regional protection
- SKU78 / Mumbai / Supplier 5: revenue $1,292, inventory Critical, inspection Pending, risk 74.7, action replenish, quality closure, supplier review, transport cost review, regional protection
- SKU52 / Mumbai / Supplier 1: revenue $9,436, inventory Low, inspection Pending, risk 69.7, action replenish, quality closure, supplier review, regional protection
- SKU18 / Kolkata / Supplier 2: revenue $9,365, inventory Critical, inspection Pending, risk 64.3, action replenish, quality closure, supplier review, regional protection
- SKU8 / Mumbai / Supplier 4: revenue $7,517, inventory Critical, inspection Pending, risk 61.2, action replenish, quality closure, supplier review, regional protection
- SKU1 / Mumbai / Supplier 3: revenue $7,461, inventory Low, inspection Pending, risk 90.9, action replenish, quality closure, supplier review, regional protection
- SKU95 / Mumbai / Supplier 4: revenue $7,386, inventory Critical, inspection Pending, risk 70.3, action replenish, quality closure, supplier review, regional protection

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
