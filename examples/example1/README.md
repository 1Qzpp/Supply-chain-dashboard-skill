# Supply Chain Dashboard Example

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
python .\scripts\build_supply_chain_dashboard.py
```

Or provide a new CSV:

```powershell
python .\scripts\build_supply_chain_dashboard.py D:\path\to\raw_supply_chain_data.csv
```
