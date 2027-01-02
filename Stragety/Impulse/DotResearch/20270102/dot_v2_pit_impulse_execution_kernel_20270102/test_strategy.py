"""Regression checks for standalone pulse execution kernel (offline)."""
import argparse,importlib.util,json
from pathlib import Path
import numpy as np,pandas as pd
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    path=a.out/"strategy.py";s=importlib.util.spec_from_file_location("execution",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    root=a.root
    T=pd.read_csv(root/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv")
    source=root/"dot_historical_constituent_true_5m_audit_20270102";M=pd.read_csv(source/"matrix_manifest.csv");plans=T.merge(M,on=["date","group"],validate="one_to_one")
    F=pd.read_csv(root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");cal=F[F.excluded_group==-1].date.tolist()
    proof=json.loads((root/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));actions={(x["code"],x["ex"]):x for x in proof}
    tests=0
    for ev in plans[(plans["clean"])&(plans["mode"]=="dip")].head(8).itertuples():
        fixture=m.fixture_from_file(source/"matrices"/ev.file,ev.sha)
        r,o,d,_,_=m.run(fixture,ev,50000,"joint","base",actions,cal)
        days=fixture[0];start=days.index(ev.date)
        changed=list(fixture);changed[5]=changed[5].copy()
        changed[5][start+2,0]*=.5 if r["confirmed"] else 2.
        r2,o2,d2,_,_=m.run(tuple(changed),ev,50000,"joint","base",actions,cal)
        assert r["confirmed"]!=r2["confirmed"]
        earlier=days[start+3]
        assert [x for x in o if x["day"]<earlier]==[x for x in o2 if x["day"]<earlier]
        assert [x for x in d if x["day"]<earlier]==[x for x in d2 if x["day"]<earlier]
        tests+=1
    O=pd.read_csv(a.out/"orders_local.csv",dtype={"code":str})
    assert (O[O.side==1].qty%100==0).all()
    assert (O.cash_after>=-1e-6).all()
    assert (O.qty<=O.cap).all()
    keys=["date","group","capital","scenario","policy","day","code"]
    assert not O.groupby(keys).side.nunique().gt(1).any()
    for _,g in O.groupby(keys[:-2]+["code"]):
        b=g[g.side==1];s=g[g.side==-1]
        if len(s):assert len(b) and s.day.min()>b.day.min()
    print("PASS confirmation future-mutation",tests,"order invariants",len(O))
    (a.out/"tests.json").write_text(json.dumps(dict(confirmation_causality=tests,order_invariants=len(O),passed=True),indent=2))
if __name__=="__main__":main()

