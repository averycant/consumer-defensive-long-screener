"""Refresh the cached financial statements independently of Streamlit reruns."""
import argparse
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent
FIELDS = ['ticker','industry','sector','fiscal_end','revenue','operating_income',
          'operating_cash_flow','capital_expenditure','pe','retrieved_at','status']

def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None

def read_line(table, label, date):
    if label not in table.index or date not in table.columns:
        return None
    return number(table.loc[label, date])

def collect(symbol):
    fund = yf.Ticker(symbol)
    info = fund.get_info()
    income, cash = fund.income_stmt, fund.cashflow
    base = dict(ticker=symbol, industry=info.get('industry'), sector=info.get('sector'),
                pe=number(info.get('trailingPE')), retrieved_at=datetime.now(timezone.utc).isoformat())
    rows = []
    for date in sorted(income.columns, reverse=True)[:3]:
        if pd.isna(date):
            continue
        capex = read_line(cash, 'Capital Expenditure', date)
        rows.append(dict(base, fiscal_end=date.date().isoformat(), status='Retrieved',
                         revenue=read_line(income,'Total Revenue',date),
                         operating_income=read_line(income,'Operating Income',date),
                         operating_cash_flow=read_line(cash,'Operating Cash Flow',date),
                         capital_expenditure=abs(capex) if capex is not None else None))
    return rows or [dict(base, status='Annual income statement unavailable')]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, help='Number of listings to attempt this run')
    parser.add_argument('--resume', action='store_true', help='Skip previously retrieved statements')
    args = parser.parse_args()
    path = ROOT / 'fundamentals.csv'
    previous = pd.read_csv(path).to_dict('records') if path.exists() else []
    done = {row['ticker'] for row in previous if row['status']=='Retrieved'}
    listings = pd.read_csv(ROOT / 'universe.csv')['ticker']
    targets = [symbol for symbol in listings if not args.resume or symbol not in done]
    for symbol in targets[:args.limit]:
        try:
            rows = collect(symbol)
        except yf.exceptions.YFRateLimitError:
            print('Provider rate limit reached. Resume later with --resume.', flush=True)
            break
        except Exception as exc:
            rows = [dict(ticker=symbol, status=f'Provider error ({type(exc).__name__})')]
        had_data = symbol in done
        if not had_data or rows[0]['status']=='Retrieved':
            previous = [row for row in previous if row['ticker']!=symbol] + rows
        temporary = path.with_suffix('.tmp')
        pd.DataFrame(previous,columns=FIELDS).to_csv(temporary,index=False)
        temporary.replace(path)
        print(symbol, rows[0]['status'], flush=True)
        time.sleep(.5)

if __name__ == '__main__':
    main()
