"""Offline replay. See DayT_v0659_CostGate.md."""
import sys
import pandas as pd

from backtest import fiber_history as history
from backtest import fiber_regime as recent
from backtest.fiber_cycle import ROOT, KEYS, strategy, run, load

OUT = ROOT/'cost'
PARAMS = pd.DataFrame([strategy.PARAMETERS],columns=KEYS)


def old_samples():
    audit = pd.read_csv(history.OUT/'audit.csv')
    for code in audit[audit.status=='valid'].code:
        yield code, pd.read_pickle(history.OUT/(code+'.pkl'))


def audit_orders():
    from Stragety.MiniQMT_Stragety.DayT.DayT_v0658_Intraday import session
    failures = []
    def check(b,i,cash,slip,settled):
        orders = session(b,i,cash,slip)
        if len(orders)!=1:
            return orders
        first,qty,price,fee = orders[0]
        remaining = cash-qty*price-fee
        reasons = set()
        for j in range(max(first,229),235):
            opening = b['open'][i,j+1]
            quote = b['mark'][i,j]
            volume = b['volume'][i]
            if min(volume[j],volume[j+1])<100:
                reasons.add('volume')
            elif abs(opening/b['previous'][i]-1)>=.095:
                reasons.add('limit')
            elif (opening-round(quote*(1-.003*qty/100),2))*qty<0:
                reasons.add('quote')
            else:
                assert qty<0 and remaining < opening*100+max(5.,opening*.025)+opening*.001
                reasons.add('cash')
        failures.append([code,b['days'][i],qty,'+'.join(sorted(reasons))])
        return orders
    baseline = pd.read_csv(history.OUT/'results.csv').query("rule=='dayt'").set_index('code')
    for code,bars in old_samples():
        result = run(bars,PARAMS,trace=True,strict_volume=True,intraday=check)[0]
        assert abs(result.net.iat[0]-baseline.at[code,'net'])<1e-9
    frame = pd.DataFrame(failures,columns=['code','day','qty','reason'])
    frame.to_csv(OUT/'failures.csv',index=False)
    print(frame.reason.value_counts())


def new_samples():
    for folder in recent.OLD+[recent.OUT]:
        dates = pd.Index(pd.read_csv(folder/'dates.csv',header=None,dtype=str)[0])
        file = 'results.csv' if folder==recent.source.OUT else 'validate.csv'
        codes = pd.read_csv(folder/file).code.unique()
        cut = recent.source.CUT if folder==recent.source.OUT else recent.staged.CUT
        for code in codes:
            name,raw,factors,minute = pd.read_pickle(folder/(code+'.pkl'))
            yield code,recent.source.prepare(code,raw,factors,minute,dates,cut)[0]


def study(dev, out=OUT, model=None, high=None, locked=False, prepare=None):
    if model is None:
        from Stragety.MiniQMT_Stragety.DayT import DayT_v0659_CostGate as model
    mode = 'develop' if dev else 'validate'
    selected = out/'selected.txt'
    samples = old_samples() if dev else new_samples()
    if high is not None:
        samples = high
        mode = "high"
    rules = ['cycle'] + (list(model.RULES) if dev and not locked else [selected.read_text().strip()])
    rows = []
    legs = []

    def evaluate(code,b):
        if prepare:
            prepare(b)
        for slip in ([0] if dev else [0,1]):
            for rule in rules:
                def overlay(b,i,cash,slip,settled):
                    orders = model.session(b,i,cash,slip,settled,*model.RULES[rule])
                    for minute,qty,price,cost in orders:
                        legs.append([code,rule,slip,b['days'][i],history.TIMES[minute],qty,price,cost,
                                     len(orders),qty*(b['mark'][i,-1]-price)-cost])
                    return orders
                result,trades,curve = run(b,PARAMS,slip=slip,strict_volume=True,trace=True,
                                          intraday=None if rule=='cycle' else overlay)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(result.end.iat[0]-curve[-1])<1e-6
                rows.append(dict(code=code,rule=rule,slip=slip,initial=curve[0],**result.iloc[0].to_dict()))

    for code,b in samples:
        evaluate(code,b)
    data = pd.DataFrame(rows)
    if high is None:
        assert data.code.nunique()==(54 if dev else 222)
    summary = data.groupby(['slip','rule'])[['net','dd','fills','fees']].mean()
    print(summary.round(5))
    if dev and not locked:
        selected.write_text(summary.loc[0].drop('cycle').net.idxmax())
    elif not dev and high is None:
        evaluate('601869.SH',load(add_new=True))
        print(pd.DataFrame(rows[-4:])[['rule','slip','net','dd','shares']])
    pd.DataFrame(rows).to_csv(out/(mode+'.csv'),index=False)
    pd.DataFrame(legs,columns=['code','rule','slip','day','time','qty','price','fee','legs','mark_pnl']).to_csv(
        out/(mode+'_orders.csv'),index=False)


def fiber_check(out=OUT, model=None, prepare=None):
    if model is None:
        from Stragety.MiniQMT_Stragety.DayT import DayT_v0659_CostGate as model
    b = load(add_new=True)
    if prepare:
        prepare(b)
    choice = (out/'selected.txt').read_text().strip()
    rows = []
    for year in range(2020,2027):
        start = int((b['days'] < str(year)+'0101').sum())
        for offset in [4,7]:
            for rule in ['cycle',choice]:
                legs = []
                def overlay(b,i,cash,slip,settled):
                    orders = model.session(b,i,cash,slip,settled,*model.RULES[choice])
                    for minute,qty,price,cost in orders:
                        legs.append(qty*(b['mark'][i,-1]-price)-cost)
                    return orders
                result = run(b,PARAMS,start=start,offset=offset,trace=True,strict_volume=True,
                             intraday=None if rule=='cycle' else overlay)[0]
                rows.append(dict(start=b['days'][start],offset=offset,rule=rule,pnl=sum(legs),
                                 **result.iloc[0].to_dict()))
    f = pd.DataFrame(rows)
    f.to_csv(out/'fiber_check.csv',index=False)
    print(f.pivot(index=['start','offset'],columns='rule',values=['net','dd','pnl']).round(3))


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1]=='audit':
        audit_orders()
    elif sys.argv[1]=='fiber':
        fiber_check()
    elif sys.argv[1] in ('develop','validate'):
        study(sys.argv[1]=='develop')
