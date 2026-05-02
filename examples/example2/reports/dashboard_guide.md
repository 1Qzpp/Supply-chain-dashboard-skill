# 看板使用指南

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
