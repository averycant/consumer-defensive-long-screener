import numpy as np
import pandas as pd

FIELDS = """market_cap net_income ebit debt cash preferred minority assets_begin assets_prior_begin
net_income_prior cfo long_debt long_debt_prior assets_end assets_prior_end current_assets
current_liabilities current_assets_prior current_liabilities_prior gross_profit gross_profit_prior
revenue revenue_prior equity_issued""".split()
CHECKS = ['Positive ROA','Positive CFO','Higher ROA','CFO exceeds net income','Lower leverage',
          'Higher current ratio','No equity issued','Higher gross margin','Higher asset turnover']

def score(data, universe):
    if not {'ticker','available_date'}.issubset(data):
        raise ValueError('Snapshots require ticker and available_date.')
    x = data.copy()
    x['ticker'] = x.ticker.astype('string').str.strip().str.upper()
    x['available_date'] = pd.to_datetime(x.available_date,format='%Y-%m-%d',errors='coerce')
    if x.available_date.isna().any() or x.duplicated(['ticker','available_date']).any():
        raise ValueError('Use valid dates and one row per ticker and date.')
    x = x.merge(universe[['ticker','company']],on='ticker')
    x['issuer'] = x.company.str.casefold().str.replace(r'[^\w]','',regex=True)
    for field in FIELDS:
        x[field] = pd.to_numeric(x.get(field,np.nan),errors='coerce')
        x[field] = x[field].replace([np.inf,-np.inf],np.nan)
    def ratio(n,d):
        return n.div(d.where(d.gt(0)))
    x['Earnings yield'] = ratio(x.net_income,x.market_cap)
    x['Enterprise yield'] = ratio(x.ebit,x.market_cap+x.debt+x.preferred+x.minority-x.cash)
    roa = ratio(x.net_income,x.assets_begin)
    cfo = ratio(x.cfo,x.assets_begin)
    rules = [(roa,0,'gt'),(cfo,0,'gt'),(roa,ratio(x.net_income_prior,x.assets_prior_begin),'gt'),
        (cfo,roa,'gt'),(ratio(x.long_debt,x.assets_end),ratio(x.long_debt_prior,x.assets_prior_end),'lt'),
        (ratio(x.current_assets,x.current_liabilities),ratio(x.current_assets_prior,x.current_liabilities_prior),'gt'),
        (x.equity_issued.where(x.equity_issued.isin([0,1])),0,'eq'),
        (ratio(x.gross_profit,x.revenue),ratio(x.gross_profit_prior,x.revenue_prior),'gt'),
        (ratio(x.revenue,x.assets_begin),ratio(x.revenue_prior,x.assets_prior_begin),'gt')]
    for label,(value,reference,operation) in zip(CHECKS,rules):
        x[label] = getattr(value,operation)(reference).astype(float).where(value.notna() & pd.notna(reference))
    x['F-score'] = x[CHECKS].sum(axis=1,min_count=9)
    return x.sort_values(['available_date','ticker'])

def select(x, ey, ev, fs, count):
    return x.loc[x['Earnings yield'].ge(ey) & x['Enterprise yield'].ge(ev) & x['F-score'].ge(fs)].sort_values(
        ['Enterprise yield','F-score','ticker'],ascending=[False,False,True]).drop_duplicates('issuer').head(count)

def backtest(x, prices, benchmark, cadence, count, ey, ev, fs, fee):
    if not {'ticker','date','adjusted_close'}.issubset(prices):
        raise ValueError('Prices require ticker,date,adjusted_close.')
    p = prices.copy()
    p['ticker'] = p.ticker.astype('string').str.strip().str.upper()
    p['date'] = pd.to_datetime(p.date,format='%Y-%m-%d',errors='coerce')
    p['adjusted_close'] = pd.to_numeric(p.adjusted_close,errors='coerce')
    if p.date.isna().any() or p.duplicated(['ticker','date']).any() or not (
        p.adjusted_close.ge(0) & np.isfinite(p.adjusted_close)).all():
        raise ValueError('Provide valid dates, distinct ticker/date pairs, and nonnegative prices.')
    wide = p.pivot(index='date',columns='ticker',values='adjusted_close').sort_index()
    if benchmark not in wide or x.empty:
        raise ValueError('Include benchmark prices and at least one matching snapshot.')
    dates = wide.index[wide[benchmark].gt(0) & (wide.index > x.available_date.min())]
    periods = pd.Series(dates,index=dates).groupby(dates.to_period(cadence)).first()
    dates = sorted(set(periods.tolist()+list(dates[-1:])))
    if len(dates)<2:
        raise ValueError('At least two benchmark dates must follow the first snapshot.')
    values = [{'Date':dates[0],'Strategy':10000.,'Benchmark':10000.}]
    trades = []
    for start,end in zip(dates,dates[1:]):
        known = x[x.available_date.lt(start) & x.available_date.ge(start-pd.Timedelta(days=550))]
        known = known.drop_duplicates('ticker',keep='last')
        picks = select(known[known.ticker.isin(wide.loc[start].loc[lambda p:p.gt(0)].index)],ey,ev,fs,count).ticker.tolist()
        if picks and wide.loc[end,picks].isna().any():
            missing = ', '.join(wide.loc[end,picks].loc[lambda p:p.isna()].index)
            raise ValueError(f'Missing exit price or delisting proceeds for {missing} on {end.date()}.')
        multiplier = (wide.loc[end,picks]/wide.loc[start,picks]).mean()*(1-fee)**2 if picks else 1.
        values.append({'Date':end,'Strategy':values[-1]['Strategy']*multiplier,
                       'Benchmark':values[-1]['Benchmark']*wide.at[end,benchmark]/wide.at[start,benchmark]})
        trades.append({'Entry':start,'Exit':end,'Holdings':', '.join(picks) or 'Cash','Net return':multiplier-1})
    return pd.DataFrame(values).set_index('Date'),pd.DataFrame(trades)
