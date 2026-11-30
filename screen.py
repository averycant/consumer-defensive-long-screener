"""Calculate factor inputs and apply the adjustable BUY rule."""
import numpy as np
import pandas as pd

FACTORS = ['pe_ratio', 'margin_change', 'positive_fcf_years']
NUMBERS = ['revenue','operating_income','operating_cash_flow','capital_expenditure','pe']
FIELDS = {'ticker','industry','sector','fiscal_end','retrieved_at','status',*NUMBERS}

def prepare(universe, statements, min_peers):
    missing = FIELDS.difference(statements)
    if missing:
        raise ValueError('Missing statement columns: '+', '.join(sorted(missing)))
    annual = statements.copy()
    annual['ticker'] = annual['ticker'].astype(str).str.strip().str.upper()
    annual['fiscal_end'] = pd.to_datetime(annual['fiscal_end'],errors='coerce')
    for name in NUMBERS:
        annual[name] = pd.to_numeric(annual[name],errors='coerce').replace([np.inf,-np.inf],np.nan)
    annual['margin'] = 100*annual['operating_income'].div(annual['revenue'].where(annual['revenue']>0))
    annual['fcf'] = annual['operating_cash_flow'] - annual['capital_expenditure'].abs()
    grouped = dict(tuple(annual.groupby('ticker')))
    records = []
    for listing in universe.itertuples(index=False):
        table = grouped.get(listing.ticker, annual.iloc[:0])
        metadata = table.iloc[0] if len(table) else {}
        recent = table.dropna(subset=['fiscal_end']).sort_values('fiscal_end',ascending=False).drop_duplicates('fiscal_end').head(3)
        spans = -recent['fiscal_end'].diff().dropna().dt.days
        consecutive = spans.between(330,400)
        margins = recent['margin']
        cash = recent['fcf']
        records.append(dict(ticker=listing.ticker, company=listing.company,
            source_rank=listing.source_rank, industry=metadata.get('industry'),
            sector=metadata.get('sector'), pe=metadata.get('pe',np.nan),
            margin_change=margins.iloc[0]-margins.iloc[1] if len(margins)>=2 and consecutive.iloc[0] else np.nan,
            positive_fcf_years=(cash>0).sum() if len(cash)==3 and cash.notna().all() and consecutive.all() else np.nan,
            dated_periods=len(recent), retrieved_at=metadata.get('retrieved_at'),
            status=metadata.get('status','Coverage not loaded')))
    listings = pd.DataFrame(records)
    listings['issuer_key'] = listings.company.str.casefold().str.replace(r'[^\w]','',regex=True)
    listings['coverage'] = listings[['industry','pe','margin_change','positive_fcf_years']].notna().sum(axis=1)
    companies = listings.sort_values(['dated_periods','coverage','source_rank'],ascending=[False,False,True]).drop_duplicates('issuer_key').copy()
    valid = companies.pe.gt(0) & companies.industry.notna() & companies.sector.eq('Consumer Defensive')
    peers = companies.loc[valid].groupby('industry').pe.agg(['median','size'])
    companies['peer_median_pe'] = companies.industry.map(peers['median'])
    companies['peer_count'] = companies.industry.map(peers['size'])
    companies['pe_ratio'] = companies.pe.div(companies.peer_median_pe).where(valid & companies.peer_count.ge(min_peers))
    return companies, listings, annual

def classify(companies, max_pe, min_margin, min_fcf):
    result = companies.copy()
    checks = [
        ('Valuation','pe_ratio',result.pe_ratio.le(max_pe)),
        ('Margin improvement','margin_change',result.margin_change.ge(min_margin)),
        ('Cash flow consistency','positive_fcf_years',result.positive_fcf_years.ge(min_fcf)),
    ]
    for label, factor, passes in checks:
        result[label] = np.select([result[factor].isna(), passes],['Missing','Pass'],default='Fail')
    result['Signal'] = np.select([
        result.sector.notna() & result.sector.ne('Consumer Defensive'),
        result[FACTORS].isna().any(axis=1),
        result[[label for label,_,_ in checks]].eq('Pass').all(axis=1),
    ],['Outside sector','Insufficient data','Potential BUY'],default='Does not qualify')
    return result.sort_values(['pe_ratio','margin_change'],ascending=[True,False])
