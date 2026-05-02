# 零售供应链销售专家看板

本文件夹包含基于 `archive/Retail-Supply-Chain-Sales-Dataset.xlsx` 生成的完整离线供应链分析包。

## 入口文件

打开 `dashboard/supply_chain_dashboard.html`。

## 文件内容

- `data/raw/Retail-Supply-Chain-Sales-Dataset.xlsx`：保留的源工作簿副本。
- `data/raw/raw_source_extract.csv`：活动 Excel 工作表的原始抽取数据。
- `data/processed/cleaned_or_enriched_data.csv`：标准化并增强后的记录。
- `data/processed/data_quality_report.json`：字段结构、字段覆盖、质量检查与不支持 KPI 的边界说明。
- `data/processed/analytics_evidence.json`：已核对的 KPI、风险暴露、分组、发现、优先记录与模型边界。
- `dashboard/supply_chain_dashboard.html`：唯一面向用户的看板入口。
- `reports/dashboard_guide.md`：看板使用指南。
- `reports/supply_chain_data_analysis_report.md`：独立专家分析报告。
- `scripts/build_supply_chain_dashboard.py`：可复现构建脚本。

## 重新构建

```powershell
python .\scripts\build_supply_chain_dashboard.py
```

也可以指定另一个工作簿：

```powershell
python .\scripts\build_supply_chain_dashboard.py D:\path\to\Retail-Supply-Chain-Sales-Dataset.xlsx
```
