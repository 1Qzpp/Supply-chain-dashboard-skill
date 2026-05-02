# 供应链运营分析看板使用说明

## 交付范围

- 原始数据：100 行，24 个字段。
- 清洗增强数据：100 行，55 个字段。
- 看板入口：`dashboard/supply_chain_dashboard.html`。
- 使用方式：直接在浏览器打开 HTML；所有数据、样式和交互均离线内嵌。
- 报告文件：`reports/supply_chain_data_analysis_report.md` 是独立的数据分析汇报，不是 guide 的附录。

## 页面结构

- 标题栏只保留主标题；数据范围、筛选条件和分析提示均放在页面主体中。
- `总览主页` 用于快速阅读完整经营情况：风险暴露 KPI、全局洞察、优先行动清单、风险组成和少量高价值图表。
- `专项分析` 用于选择具体产品、城市、供应商、运输方式、承运商、质检状态、库存状态或风险层级，并查看对象画像、全网均值对比、专项 KPI、钻取图和明细行动表。
- 当前样例的核心暴露：低库存收入暴露 $337,804，质检失败收入暴露 $190,566，Pending 待闭环收入暴露 $255,730。

## 数据边界

- No reliable date field exists, so time trend, seasonality, forecasting, and time-based late-rate tracking are not shown.
- No delivery status or order completeness field exists, so actual on-time delivery and actual perfect order rate are not claimed.
- No verified supervised target variable exists; prediction models are documented as unsupported rather than invented.
- The map is a schematic city operations drill-down based on location names, not an exact geographic boundary file.
- Source-provided revenue_generated is used as reported and is not recomputed from price multiplied by quantity.

## 使用建议

1. 先在总览主页确认收入暴露规模、主要风险组成和优先行动清单。
2. 切换到专项分析页，选择一个具体对象或一组条件查看对象画像与全网均值对比。
3. 以专项行动优先级表作为复盘清单，逐项分配补货、质量、采购、物流或区域运营责任。
4. 查看独立分析报告，获取模型适用性、泄漏检查、方法边界和数据补充计划。
