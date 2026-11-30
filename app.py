from pathlib import Path
import altair as alt
import pandas as pd
import streamlit as st
from screen import FIELDS, classify, prepare

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title='Consumer Defensive Long Screener', layout='wide')
st.title('Consumer Defensive Long Screener')
st.caption('Peer valuation · Operating margin improvement · Consistent free cash flow')

@st.cache_data
def load_file(path, modified):
    return pd.read_csv(path)

universe_path = ROOT / 'universe.csv'
universe = load_file(universe_path, universe_path.stat().st_mtime)
fundamentals = ROOT / 'fundamentals.csv'
with st.sidebar:
    st.header('BUY criteria')
    pe_limit = st.slider('Maximum P/E as % of peer median', 25, 175, 85, 5) / 100
    margin_limit = st.slider('Minimum margin improvement (percentage points)', -15.0, 15.0, 0.5, 0.5)
    cash_limit = st.slider('Minimum positive FCF years out of 3', 1, 3, 3)
    min_peers = st.slider('Minimum companies in valuation peer group', 2, 15, 4)
    uploaded = st.file_uploader('Upload financial statement snapshot', type=['csv'])

try:
    if uploaded:
        statements = pd.read_csv(uploaded)
    elif fundamentals.exists():
        statements = load_file(fundamentals, fundamentals.stat().st_mtime)
    else:
        statements = pd.DataFrame(columns=sorted(FIELDS))
    companies, listings, annual = prepare(universe, statements, min_peers)
except (ValueError, pd.errors.ParserError) as error:
    st.error(str(error))
    st.stop()

screen = classify(companies, pe_limit, margin_limit, cash_limit)
with st.sidebar:
    st.header('Display filters')
    industries = sorted(screen.industry.dropna().unique())
    industry_filter = st.multiselect('Industries', industries)
    query = st.text_input('Search ticker or company').strip()
    signals = st.multiselect('Classification', screen.Signal.unique())
view = screen
if industry_filter:
    view = view[view.industry.isin(industry_filter)]
if query:
    matching = listings.company.str.contains(query, case=False, regex=False) | listings.ticker.str.contains(query, case=False, regex=False)
    view = view[view.issuer_key.isin(listings.loc[matching,'issuer_key'])]
if signals:
    view = view[view.Signal.isin(signals)]

cols = st.columns(4)
cols[0].metric('Source listings', len(listings))
cols[1].metric('Issuer groups', len(companies))
cols[2].metric('Eligible companies in view', view.Signal.isin(['Potential BUY','Does not qualify']).sum())
cols[3].metric('Potential BUYs in view', view.Signal.eq('Potential BUY').sum())
if statements.empty:
    st.info('The universe is loaded. Add a fundamentals.csv snapshot to populate the financial analysis.')

rankings, visuals, detail, comparison, coverage, method = st.tabs(
    ['Rankings','Visuals','Company details','Compare','Coverage','Methodology'])
metrics = ['ticker','company','industry','pe','peer_median_pe','peer_count','pe_ratio',
           'margin_change','positive_fcf_years','Signal']
rules = ['Valuation','Margin improvement','Cash flow consistency']
config = {
    'pe': st.column_config.NumberColumn('Trailing P/E',format='%.2fx'),
    'peer_median_pe': st.column_config.NumberColumn('Peer median P/E',format='%.2fx'),
    'pe_ratio': st.column_config.NumberColumn('P/E ÷ peer median',format='percent'),
    'margin_change': st.column_config.NumberColumn('Margin change (pp)',format='%.2f'),
    'positive_fcf_years': st.column_config.NumberColumn('Positive FCF years',format='%d'),
}

with rankings:
    st.dataframe(view[metrics+rules], hide_index=True, column_config=config)
    st.download_button('Download filtered results', view[metrics+rules].to_csv(index=False), 'long_screen_results.csv')

with visuals:
    plotted = view.dropna(subset=['pe_ratio','margin_change'])
    if plotted.empty:
        st.info('Valuation and margin data are needed for the charts.')
    else:
        scatter = alt.Chart(plotted).mark_circle(size=75, opacity=.78).encode(
            x=alt.X('pe_ratio:Q', title='P/E as % of industry median', axis=alt.Axis(format='%')),
            y=alt.Y('margin_change:Q', title='Operating margin change (pp)'),
            color='Signal:N', tooltip=['ticker','company','Signal','pe','peer_count','margin_change'])
        val_line = alt.Chart(pd.DataFrame({'cutoff':[pe_limit]})).mark_rule(strokeDash=[4,4]).encode(x='cutoff:Q')
        margin_line = alt.Chart(pd.DataFrame({'cutoff':[margin_limit]})).mark_rule(strokeDash=[4,4]).encode(y='cutoff:Q')
        st.altair_chart((scatter+val_line+margin_line).interactive(), use_container_width=True)
        heat = view.dropna(subset=['industry']).melt(id_vars='industry',value_vars=rules,
            var_name='Criterion',value_name='Result').query("Result != 'Missing'")
        if not heat.empty:
            heat = heat.assign(Pass=heat.Result.eq('Pass')).groupby(['industry','Criterion'],as_index=False).Pass.mean()
            st.subheader('Industry pass-rate heatmap')
            st.altair_chart(alt.Chart(heat).mark_rect().encode(
                x='Criterion:N', y=alt.Y('industry:N',title='Industry'),
                color=alt.Color('Pass:Q',scale=alt.Scale(domain=[0,1],scheme='greens'),
                                legend=alt.Legend(format='%')),
                tooltip=['industry','Criterion',alt.Tooltip('Pass:Q',format='.0%')]),use_container_width=True)
        st.subheader('Valuation cutoff sensitivity')
        st.caption('Applies the current industry and search filters. Holds margin and cash flow thresholds fixed.')
        sensitivity_base = screen[screen.ticker.isin(view.ticker)] if not signals else screen
        if signals:
            if industry_filter:
                sensitivity_base = sensitivity_base[sensitivity_base.industry.isin(industry_filter)]
            if query:
                sensitivity_base = sensitivity_base[sensitivity_base.issuer_key.isin(listings.loc[matching,'issuer_key'])]
        sensitivity = pd.DataFrame([
            {'Max P/E (% of peer median)':threshold,
             'Potential BUYs':classify(sensitivity_base,threshold/100,margin_limit,cash_limit).Signal.eq('Potential BUY').sum()}
            for threshold in range(25,176,5)])
        st.line_chart(sensitivity,x='Max P/E (% of peer median)',y='Potential BUYs')

with detail:
    ticker = st.selectbox('Company ticker',view.ticker, index=None)
    if ticker:
        row = view.loc[view.ticker.eq(ticker)].iloc[0]
        st.subheader(row.company)
        st.write(row.Signal)
        for label in rules:
            st.write(f'**{label}** · {row[label]}')
        aliases = listings.loc[listings.issuer_key.eq(row.issuer_key),'ticker']
        st.caption('Source listings · '+', '.join(aliases))
        history = annual.loc[annual.ticker.eq(ticker)].dropna(subset=['fiscal_end']).sort_values('fiscal_end')
        if not history.empty:
            st.line_chart(history,x='fiscal_end',y='margin',y_label='Operating margin (%)')
            st.dataframe(history[['fiscal_end','revenue','operating_income','margin','operating_cash_flow','capital_expenditure','fcf']],hide_index=True)
        if pd.notna(row.retrieved_at):
            st.caption('Data retrieved '+str(row.retrieved_at))

with comparison:
    shortlist=st.multiselect('Shortlist up to five companies',screen.ticker,max_selections=5)
    if shortlist:
        st.dataframe(screen.loc[screen.ticker.isin(shortlist),metrics+rules].set_index('ticker').T.astype(str))
    else:
        st.caption('Select companies to compare their factors and BUY criteria.')

with coverage:
    st.dataframe(listings[['source_rank','ticker','company','sector','industry','dated_periods','retrieved_at','status']],hide_index=True)
    st.download_button('Download source universe', universe.to_csv(index=False), 'universe.csv')
    st.download_button('Download financial statement template', pd.DataFrame(columns=sorted(FIELDS)).to_csv(index=False), 'fundamentals_template.csv')

with method:
    st.markdown("""
- **Valuation** divides the provider’s positive trailing P/E by the median positive P/E of covered Consumer Defensive issuers in the same industry. The peer group includes the company being evaluated and stays fixed when you search or filter the table.
- **Operating margin improvement** subtracts prior-year operating margin from the latest annual operating margin. Each margin is operating income divided by revenue.
- **Cash flow consistency** counts the last three consecutive fiscal years with positive operating cash flow after capital expenditures. It requires all three years. Charts and results reflect the chosen thresholds.
- **Coverage** groups listings by company name after normalizing punctuation and capitalization, then keeps the listing with the most dated periods and the best field coverage. Issuer name variations can require manual reconciliation. Companies with incomplete factor coverage receive an insufficient-data label.
- **Data** comes from the supplied universe and annual Yahoo Finance financial statements, or the uploaded financial snapshot. The source screener’s pasted P/E values are preserved in the universe export for reference. The BUY screen uses the P/E from the fundamentals snapshot.
- **Interpretation** A low P/E can reflect expected earnings declines. Check one-time earnings items, recent cash-flow drivers, and the size of the peer group before drawing an investment conclusion.
""")

from classroom import FIELDS as COURSE_FIELDS, CHECKS, score, select, backtest

st.divider()
st.header('Course factors and historical backtest')
st.download_button('Download financial snapshot template',','.join(['ticker','available_date',*COURSE_FIELDS])+'\n','course_factors.csv')
st.download_button('Download historical price template','ticker,date,adjusted_close\n','prices.csv')
factor_file = st.file_uploader('Upload dated course factor snapshots',type='csv')
with st.expander('Equations and data inputs'):
    st.markdown("""
- **Earnings yield** = annual net income ÷ market capitalization.
- **Enterprise yield** = EBIT ÷ (market capitalization + debt + preferred equity + minority interest − cash).
- **F-score** sums nine pass/fail checks for profitability, cash conversion, leverage, liquidity, issuance, margin and asset turnover. ROA, CFO and asset turnover use beginning assets. Leverage uses long-term debt over year-end assets. Enter 1 for equity issued or 0 for none. Missing components leave the total unavailable.
- Enter annual statement amounts in consistent currency and units within each issuer. Use the actual date the complete snapshot was available and values known by that date. Enter a zero only when supported by the statements.
""")
if factor_file is not None:
    try:
        scored = score(pd.read_csv(factor_file),universe)
        a,b,c = st.columns(3)
        ey = a.number_input('Minimum earnings yield (%)',value=0.)/100
        ev = b.number_input('Minimum enterprise yield (%)',value=0.)/100
        fs = c.slider('Minimum F-score',0,9,7)
        latest = scored.drop_duplicates('ticker',keep='last')
        candidates = select(latest,ey,ev,fs,len(latest))
        st.metric('Companies passing course factor screen',len(candidates))
        st.dataframe(candidates[['ticker','company','available_date','Earnings yield','Enterprise yield','F-score']],
                     hide_index=True,column_config={name:st.column_config.NumberColumn(format='percent')
                     for name in ['Earnings yield','Enterprise yield']})
        symbol = st.selectbox('View nine F-score checks',latest.ticker,index=None)
        if symbol:
            st.table(latest.loc[latest.ticker.eq(symbol),CHECKS].iloc[0].map({1.:'Pass',0.:'Fail'}).fillna('Missing'))
        st.subheader('Historical performance')
        st.caption('Uses snapshots available before each rebalance, with a 550-day freshness limit. Use USD adjusted closes. The supplied universe can introduce survivorship bias.')
        price_file = st.file_uploader('Upload historical prices including benchmark',type='csv')
        a,b,c,d = st.columns(4)
        benchmark = a.text_input('Benchmark ticker','SPY').strip().upper()
        cadence = b.selectbox('Rebalance',['Monthly','Quarterly'])
        count = c.number_input('Maximum holdings',1,50,10)
        cost = d.number_input('Trading cost per side (bps)',0,1000,10)
        if price_file is not None:
            values,trades = backtest(scored,pd.read_csv(price_file),benchmark,{'Monthly':'M','Quarterly':'Q'}[cadence],
                                     count,ey,ev,fs,cost/10000)
            st.line_chart(values,y_label='Value of $10,000')
            st.table(pd.DataFrame({'Total return':(values.iloc[-1]/values.iloc[0]-1).map('{:.2%}'.format),
                'Max drawdown at sampled dates':(values/values.cummax()-1).min().map('{:.2%}'.format)}))
            st.dataframe(trades,hide_index=True)
            st.download_button('Download rebalance history',trades.to_csv(index=False),'backtest_trades.csv')
    except (ValueError,pd.errors.ParserError) as error:
        st.error(str(error))
