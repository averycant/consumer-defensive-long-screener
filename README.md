# Consumer Defensive Long Screener

A Python and Streamlit course project based on 400 supplied listings. The BUY rule tests relative valuation, year-over-year operating margin improvement, and positive free cash flow across the last three annual periods. It recalculates with each threshold change. The previous Industrials SELL rule used accrual percentile and Altman Z.

## Populate and run

Use Python 3.11 or 3.12. From the folder containing this README:

```bash
python -m pip install -r requirements.txt
python refresh.py --limit 25
python refresh.py --resume
python -m streamlit run app.py
```

The refresh script writes fundamentals.csv incrementally. The first command with a limit lets you test the data provider before fetching all listings. OTC and ADR listings may lack statement coverage. If Yahoo Finance throttles requests, allow time before resuming. You can also upload a statement CSV using the downloadable template. Include one row per ticker and fiscal year, annual statement amounts in consistent units for that company, and the same trailing P/E, sector, industry, and retrieval timestamp on its rows.

## Deploy

After reviewing coverage, commit the app files, universe.csv, and the populated fundamentals.csv to your GitHub repository. In Streamlit Community Cloud, select that repository and branch and set the main file path to app.py. The deployed app reads the snapshot without fetching 400 listings on each visit. To update it, rerun the refresh script and commit the replacement CSV.

https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/quickstart

The source list may name multiple listings for one issuer. Review unusual issuer names and missing coverage before reporting conclusions. BUY labels indicate matches to a course screening rule.

## Course factors and backtest

Use the in-app templates to supply point-in-time snapshots and historical USD adjusted closes. Each dated snapshot records annual financial statement inputs and valuation inputs known on the availability date. The course-factor screen uses the latest row for each ticker. The backtest uses only rows available before the trade, excludes snapshots older than 550 days, equally weights the highest enterprise-yield candidates that pass all three thresholds, and charges the elected cost on each entry and exit. No picks means cash. Enter exit prices or documented delisting proceeds when a holding disappears. Historical inputs are not bundled. The current source universe introduces potential survivorship bias.
