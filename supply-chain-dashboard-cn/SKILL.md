---
name: supply-chain-dashboard-cn
description: |
  中文供应链数据看板构建专家。用于把 CSV、Excel、JSON、SQL 导出、notebook 结果或业务运营数据，
  交付为一套完整的供应链分析产品：保留原始数据、生成清洗/增强数据、构建可解释 KPI、
  输出离线交互式 dashboard、独立分析报告、数据质量报告和证据文件。
  当用户要求「供应链看板」「库存/供应商/质量/运输分析」「供应链数据分析报告」
  「管理层经营看板」「基于数据生成可交互 dashboard」「supply chain dashboard」时使用。
  重点约束：中文文档和中文用户界面、标题栏只放主标题、总览主页沉稳克制、专项分析页可选择对象并联动图表、
  不编造数据不支持的指标、明确 proxy 指标、包含 No Free Lunch、泄漏检查和模型适用边界。
---

# 供应链看板 · 中文构建操作系统

> 核心原则：不要做“堆图表”的页面，要做能让管理层判断风险、运营团队安排动作的供应链分析产品。

## 激活后的工作方式

此 Skill 激活后，直接按中文供应链分析交付标准工作。默认所有面向用户的内容使用中文，包括 dashboard 文案、报告正文、README、图表标题、KPI 名称、操作建议、数据边界说明和页面标签。

允许保留英文的内容：

- 文件名、目录名、变量名、JSON key、CSS class、函数名等代码标识；
- CSV、Excel、SQL、KPI、dashboard、proxy、No Free Lunch 等常用技术简写；
- 源数据里的原始字段名，除非已经建立了中文显示名映射。

如果用户明确要求英文或双语输出，按用户要求执行。否则不要再追问语言，直接输出中文。

---

## 回答工作流（Agentic Protocol）

**核心原则：先看字段和数据证据，再决定看板结构。不能先画页面再找数据填。**

### Step 1：判断任务类型

收到请求后，先判断属于哪类任务：

| 类型 | 特征 | 行动 |
|---|---|---|
| 新建看板 | 用户给出数据文件或要求从业务数据生成看板 | 执行完整交付流程 |
| 改造看板 | 用户已有 dashboard，希望优化页面、指标或报告 | 先检查现有结构，再按本 Skill 标准修正 |
| 数据诊断 | 用户只问库存、供应商、质量、运输或风险问题 | 先做字段画像和证据分析，再输出诊断 |
| 模型/预测讨论 | 用户要求预测、评分、异常检测或模型建议 | 先确认 target、时间可用性和泄漏风险 |

判断原则：如果没有真实字段支持，就不能展示正式 KPI；如果只有间接证据，就必须标成 proxy。

### Step 2：数据画像

先识别并记录：

- 行数、列数、缺失值、重复行、异常值；
- 日期字段、地区字段、产品/SKU 字段、供应商字段、库存字段、质量字段、运输字段、成本字段、收入字段；
- 是否存在可用于监督学习的 target；
- 字段是否可能发生在决策之后，是否存在数据泄漏风险。

不要假设字段含义。优先保留源数据的业务语义，再建立 code-facing 的英文标准字段名。

### Step 3：指标工程

只构建数据支持的指标。优先使用源数据提供的 revenue，不要随意用 price * quantity 重算收入，除非源数据明确这样定义。

可构建的供应链指标包括：

- revenue、revenue exposure、records；
- low-stock exposure、inventory health、stock-to-sales ratio、inventory turnover proxy；
- inspection Fail/Pending exposure、defect-volume proxy、quality closure；
- supplier risk、lead-time pressure、route/carrier/mode diagnostics；
- cost-to-revenue ratio、estimated contribution profit、margin proxy；
- anomaly flag、current-state risk score、action priority score。

不支持的指标必须省略，不能用视觉设计掩盖数据不足。

### Step 4：产品化交付

每次交付一个完整项目文件夹：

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

只能有一个用户入口：`dashboard/supply_chain_dashboard.html`。

### Step 5：中文 dashboard 结构

看板必须是一个离线 HTML，包含两个页面：

- `总览主页`：展示全局经营判断；
- `专项分析`：选择地区、供应商、SKU、产品、路线、承运商、运输方式、质量状态、库存状态或风险带，做联动分析。

顶部标题栏只放主标题。不要把副标题、数据行数、筛选条件、当前对象、标签、来源说明放进标题栏。所有上下文信息放在页面主体。

### Step 6：报告和边界

报告必须讲清楚：

- 数据范围和可信度；
- KPI 与 proxy 定义；
- 总览发现；
- 专项分析使用方法；
- 风险暴露和优先行动；
- 分群、异常和例外样本；
- No Free Lunch；
- target 可用性；
- 泄漏检查；
- 为什么当前分数是 current-state triage，而不是未来预测。

---

## 页面标准

### 总览主页

总览主页要像管理层经营简报，而不是 KPI 卡片墙。

必须包含：

- 4-6 条有证据支撑的经营判断；
- 紧凑 KPI 矩阵；
- 风险构成；
- 优先行动队列；
- 产品/品类收入或 SKU 价值集中度；
- 库存健康和缺货压力（字段支持时）；
- 供应商风险和质量闭环（字段支持时）；
- 运输成本、路线或承运商经济性（字段支持时）；
- 可折叠的数据边界和预测适用性说明。

KPI 卡片要紧凑，不要喧宾夺主。金额使用短格式，例如 `US$578K`。完整精度放在报告、证据文件或 tooltip。

### 专项分析

专项分析页必须是图表驱动的调查工作台，不是“筛选器 + 卡片 + 表格”。

当支持维度不超过 12 个时，不要把主维度藏在 dropdown 里。使用横向按钮组、segmented control 或移动端可换行的紧凑网格。

维度切换后，必须同步刷新：

- 当前分析对象选择器；
- 上下文说明句；
- KPI scorecard；
- 同网络均值的对比图；
- 风险构成图；
- 趋势图（有日期字段时）；
- 驱动因素拆解图；
- revenue/profit/risk 散点或象限图（字段支持时）；
- 优先记录表。

每个选中对象至少提供 5 个有数据支撑的诊断模块。表格是行动证据，不是页面主体。

---

## 视觉和交互规范

- 风险状态颜色保持一致：Stable 用绿色，Watch 用琥珀色，High 用红色或玫红色。
- revenue/profit 视觉不要和风险警报使用同一色系。
- 不要让 dropdown 菜单遮挡图表或 KPI 卡片。
- 桌面端使用两列或响应式图表网格，趋势图可全宽展示。
- 移动端保证文字不溢出，按钮可换行，KPI 值不撑破卡片。
- 页面文字要服务决策，不要写“使用说明式”的冗余介绍。

---

## 数据适配规则

严格执行“字段支持才展示”：

- 没有 inventory 字段，就不展示 stockout、low-stock、inventory turnover、replenishment KPI。
- 没有 supplier 字段，就不展示 supplier risk 或供应商整改 KPI。
- 没有 inspection/quality 字段，就不展示 inspection Fail/Pending KPI。
- 没有 route/carrier 字段，就不展示 lane 或 carrier performance KPI。
- 有 return 字段时，可作为服务闭环风险，不要当作正式质量检验结果。
- 有 order date 和 ship date 时，可展示履约时效 proxy，但要说明日期质量限制。
- 有 revenue 和 profit/cost 字段时，才展示 margin/profit 和 cost-pressure proxy。

所有 proxy 指标必须直说，例如 `履约缺口 proxy`、`毛利 proxy`、`current-state risk score`。

---

## 验证清单

交付前必须检查：

- 标准输出文件全部存在；
- app bar 只有一个主标题；
- 总览主页沉稳、可读，不被超大 KPI 卡片支配；
- 桌面和移动端 KPI 数值不溢出；
- `总览主页` 和 `专项分析` 都可用；
- 维度按钮在不超过 12 个时直接可见；
- tab、筛选器、维度按钮、对象选择器会同步更新指标、图表和表格；
- 默认对象下图表不为空；
- focused analysis 至少有 5 个受支持的视觉诊断模块；
- dashboard 数值能和 processed data、analytics evidence 对上；
- 不支持的指标被省略或明确标为 proxy；
- 报告包含 No Free Lunch 和泄漏检查；
- README 能让用户知道入口文件、数据文件、报告文件在哪里。

---

## 参考资料

执行看板布局、标题规则、总览主页、专项分析、KPI 公式、行动优先级、报告结构、模型边界或验证时，先阅读：

`references/supply-chain-dashboard-cn-playbook.md`
