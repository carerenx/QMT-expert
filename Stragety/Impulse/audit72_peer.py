# 离线迁移审计：python Stragety/Impulse/audit72_peer.py fetch 准备免费源，省略fetch运行。无实盘入口。见 V72_audit.md。
# V72固定参数，主板20日广度55/35%，强时10点涨3%且动量>1.1，弱时3/10日跌3/5%后反弹8日。
from concurrent.futures import ThreadPoolExecutor
import sys
import numpy as np
from types import SimpleNamespace
import pandas as pd
import main_data as data
import main_core as core

PEERS = """
000596 000799 002304 600779 603369 600702 600132 002568 603027 600298 002507 002557
600015 600919 601009 600926 002142 601328 601939 601988 601336 601628 601211 600999
600535 600332 600867 600566 600763 000623 002252 002603 002773 002262 000999 002294
000100 000050 000066 002185 002273 002384 002600 002938 603160 603005 603678 600460
600219 600497 600549 600259 600338 600516 600595 000060 000831 002155 002237 002340
600089 600875 600884 600885 601615 601877 002202 002407 002531 002850 002389 002056
600741 600166 600066 601238 601689 000338 000800 000951 002085 002602 002013 600893
600011 600027 600886 600795 601225 601898 600188 600346 000703 002493 000876 002311
600728 600845 600718 600100 600498 600271 600198 600850 000988 002410 002439 002465
""".split()
DEST = data.ROOT/"audit72"/"peer"


def run():
    assert not set(PEERS).intersection(data.STOCKS)
    assert len(set(PEERS))==len(PEERS)==108 and all(map(data.primary,PEERS))
    # Only in this dedicated process. Do not overwrite the original universe or snapshot.
    original = core.Market()
    data.STOCKS = PEERS
    core.STOCKS = PEERS
    data.DATA = DEST/"data"
    core.DATA = data.DATA
    data.RAW = DEST/"raw"
    if "fetch" in sys.argv:
        data.RAW.mkdir(parents=True,exist_ok=True)
        with ThreadPoolExecutor(5) as pool:
            for i,code in enumerate(pool.map(data.download,PEERS)):
                if i%10==0:
                    print(i,code,flush=True)
        data.prepare()
    m = core.Market()
    plan = core.fixed(m)
    rows = []
    for year in (2021,2024):
        for stress in ("normal","double","adverse"):
            rows.append(core.execute(m,plan,DEST,40,.05,year,stress))
    df = pd.DataFrame(rows)
    df.to_csv(DEST/"summary.csv",index=False)
    print(len(m.codes)-1,df[["year","scenario","cagr","drawdown"]],flush=True)
    crosscheck(original,m)



def join(a,b):
    assert a.days.equals(b.days)
    np.testing.assert_array_equal(a.bars[:,:,0],b.bars[:,:,0])
    union = SimpleNamespace(days=a.days,codes=a.codes+b.codes[1:])
    for name in ["bars","levies","reference","div","split","pay","close","adjusted","amount"]:
        left = np.asarray(getattr(a,name))
        right = np.asarray(getattr(b,name))
        axis = 2 if name in ("bars","levies") else 1
        values = np.concatenate([left,np.take(right,range(1,len(b.codes)),axis=axis)],axis=axis)
        setattr(union,name,pd.DataFrame(values) if name in ("adjusted","amount") else values)
    return union


def crosscheck(a,b):
    results = []
    sets = {"orig":a,"peer":b}
    for pool,market in sets.items():
        for source,context in sets.items():
            outside = core.Release(context)
            outside.initialize()
            model = core.Release(market)
            model.gates["wide20"] = outside.gates["wide20"]
            model.initialize()
            model.trigger = outside.trigger
            plan = model.release(model.selections(.97,1.5),8,0)
            if pool==source:
                np.testing.assert_array_equal(plan,core.fixed(market))
            folder = DEST/(pool+"_"+source)
            row = core.execute(market,plan,folder,40,.05)
            results.append({"pool":pool,"gate":source,**row})
    table = pd.DataFrame(results)
    table.to_csv(DEST/"cross.csv",index=False)
    print(table[["pool","gate","cagr","drawdown"]],flush=True)
    history = pd.read_csv(data.ROOT/"v71"/"grid.csv",index_col="key")
    values = {key:core.replay(b,plan,2021,100000,12,"normal",execution="directional")
              for key,plan in core.Release(b).scenarios()}
    assert set(values)==set(history.index)
    comparison = pd.DataFrame({"original":history.cagr,"alternate":pd.Series(values)})
    comparison.to_csv(DEST/"transfer.csv")
    print(comparison.rank().corr(),comparison.median(),flush=True)
    combined = join(a,b)
    seed = np.random.default_rng(7201)
    rows = []
    for i in range(50):
        omitted = seed.choice(combined.codes[1:],size=len(combined.codes)-106,replace=False)
        plan = core.fixed(combined,omitted)
        assert not np.isin(plan[:,:-1],[combined.codes.index(x) for x in omitted]).any()
        nav = core.replay(combined,plan,2021,100000,40,"normal",execution="directional",return_curve=True)
        years = (nav.index[-1]-a.days[a.days.searchsorted("2021")-1]).days/365.25
        levels = np.r_[100000,nav]
        rows.append(dict(omitted=" ".join(omitted),cagr=(levels[-1]/100000)**(1/years)-1,
                         drawdown=(levels/np.maximum.accumulate(levels)-1).min()))
    mixed = pd.DataFrame(rows)
    mixed.to_csv(DEST/"mixed.csv",index=False)
    print(mixed.cagr.describe())


if __name__=="__main__":
    run()
