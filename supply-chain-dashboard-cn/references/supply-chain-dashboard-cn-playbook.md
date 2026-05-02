# 中文供应链看板 Playbook

本 playbook 定义中文供应链分析产品的构建标准：标题栏只放主标题，总览主页沉稳克制，专项分析页能围绕选中对象做联动诊断。

## 1. 交付契约

每次运行创建一个项目文件夹：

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

只生成一个用户可打开的 dashboard 入口。

## 2. 标题栏规则

标题栏只能包含 dashboard 主标题：

```html
<header class="appbar">
  <h1>供应链运营分析看板</h1>
</header>
```

不要在标题栏放副标题、标签、行数、当前筛选、数据范围、当前分析对象或来源说明。这些信息应该放在页面主体、折叠说明、报告或 tooltip 中。

## 3. 页面架构

在一个离线 HTML 中构建两个页面。

### 总览主页

目标：让管理层一眼看懂供应链当前经营状态。

包括：

- 经营判断面板；
- 紧凑 KPI 矩阵，而不是一长排巨大卡片；
- 风险暴露构成；
- 优先行动队列；
- 产品/品类收入或 SKU 价值集中度；
- 库存健康和缺货压力（字段支持时）；
- 供应商风险和质量闭环（字段支持时）；
- 运输成本、路线、承运商或运输方式经济性（字段支持时）；
- 可折叠的数据边界和预测适用性。

设计要求：

- KPI 卡片服务于判断，不要支配页面。
- 金额使用短格式，例如 `US$578K`，避免溢出。
- 完整精度只放在报告、证据文件或 tooltip。
- 不要一次展示所有表格和图表，选择少量高价值模块。

### 专项分析

目标：让用户选择一个实体或条件集，调查它为什么风险高、贡献大或表现异常。

包括：

- 维度控制；
- 选中范围 scorecard；
- 与网络均值对比；
- 驱动因素拆解；
- 建议动作和责任职能；
- 按行动优先级排序的相关记录。

支持的分析维度：

- 城市或区域；
- 供应商；
- SKU；
- 产品或品类；
- 路线；
- 承运商；
- 运输方式；
- 质量状态；
- 库存状态；
- 风险带。

只展示数据支持的维度。

## 4. 字段识别

识别字段家族：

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

同时记录行数、列数、缺失值、重复行、数值字段、类别字段、日期字段、地理字段和 target 可用性。

## 5. KPI 工程

如果源数据已经提供 revenue，优先保留源 revenue。除非源数据明确规定收入等于 price * quantity，否则不要重算收入。

可用公式：

```python
estimated_contribution_profit = revenue - costs - manufacturing_costs - shipping_costs
estimated_margin_pct = estimated_contribution_profit / max(revenue, 1) * 100
cost_to_revenue_ratio = total_cost / max(revenue, 1)
stock_to_sales_ratio = stock_levels / max(units_sold, 1)
inventory_turnover_proxy = units_sold / max(stock_levels, 1)
defect_volume_proxy = units_sold * defect_rate_pct / 100
```

库存分层：

```text
Critical:  stock_to_sales_ratio < 0.05
Low:       0.05 to < 0.12
Healthy:   0.12 to < 0.30
Overstock: >= 0.30
```

Pending 质量记录视为未解决风险。

## 6. 风险暴露和评分

用 revenue 口径量化风险：

```python
low_stock_revenue_exposure = revenue where stock_to_sales_ratio < 0.12
inspection_fail_revenue_exposure = revenue where inspection result is Fail
pending_quality_revenue_exposure = revenue where inspection result is Pending
high_risk_supplier_revenue_exposure = revenue where supply risk score >= 60
anomaly_revenue_exposure = revenue where anomaly_flag == 1
```

不具备预测条件时，使用透明的 current-state scoring：

```text
low inventory pressure: 35%
lead-time pressure:     20%
defect pressure:        20%
shipping cost pressure: 10%
inspection pressure:    15%
```

把分数称为运营优先级或 current-state triage，不要称为未来预测。

## 7. 专项对象分析

对选中对象或条件集计算：

- revenue 和 revenue share；
- record count；
- low-stock count 和 exposure；
- Fail/Pending count 和 exposure；
- average risk score；
- anomaly count；
- average cost-to-revenue ratio；
- estimated margin；
- 关联最高的产品、供应商、城市、路线、承运商或 SKU；
- recommended action。

与全网均值对比：

```text
selected low-stock rate vs network low-stock rate
selected Fail/Pending rate vs network quality risk rate
selected average risk vs network average risk
selected cost-to-revenue vs network average cost-to-revenue
```

相关记录按 action priority 排序，让用户能从页面直接安排下一步动作。

## 8. 视觉和交互规则

专项分析页必须是图表驱动的调查工作台。

- 维度按钮放在实体选择器上方。
- 实体选择器靠近上下文说明句。
- KPI scorecard 放在选择区下方。
- 桌面端使用响应式诊断图表网格。
- 有时间趋势时，趋势图可全宽展示。
- 优先记录表放在视觉诊断之后。
- 不要让 dropdown 菜单遮挡图表或 KPI 卡片。
- 不要把专项分析页做成 KPI 卡片墙。

风险状态颜色保持一致：

- Stable：绿色；
- Watch：琥珀色；
- High：红色或玫红色。

revenue/profit 视觉使用不同于风险警报的色系。

## 9. 模型边界

dashboard 中必须有业务可读的边界说明：

- `数据边界与预测适用性`
- `当前分数是现状分诊，不是未来预测`
- `预测需要已验证 target 和泄漏检查`

报告必须包括：

- No Free Lunch 说明；
- target 可用性检查；
- 监督学习需要 baseline 和验证集；
- 泄漏检查清单；
- 描述性诊断、分群、异常复核和预测之间的区别。

泄漏检查清单：

1. 每个特征是否在决策时已经可知？
2. 是否有特征直接编码了结果？
3. 特征是否发生在交付、检查、结算或关闭之后？
4. 运营人员在行动前是否真的能看到这个字段？
5. 模型是否依赖 post-outcome 字段？

## 10. 验证清单

交付前验证：

- 标题栏只包含主标题；
- 总览主页给出完整的全局经营诊断；
- KPI 卡片紧凑且不溢出；
- 专项分析页支持选择并更新所有面板；
- 数据范围只出现在页面主体或报告中，不出现在标题栏；
- 图表和 KPI 数值能对上 processed data；
- action priority 可解释；
- 不支持的指标被省略或标为 proxy；
- 报告包含 No Free Lunch 和泄漏检查；
- raw data、processed data、evidence files、dashboard、reports 和 build script 都存在。
