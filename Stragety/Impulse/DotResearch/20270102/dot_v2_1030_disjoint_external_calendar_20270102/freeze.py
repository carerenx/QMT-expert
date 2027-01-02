"""Freeze alternative 10:30 historical event calendar disjoint from studied holding episodes."""
from pathlib import Path
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","load");cl,adj,bars,act,q,audit=L.load(r);D=cl.index.tolist();di={d:i for i,d in enumerate(D)}
 source=r/"dot_v2_isolated_index_pulse_state_20270102";old=pd.read_csv(source/"frozen_events.csv");old=old[old.hold>0];orig=pd.read_csv(r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv")[["date","hold"]].drop_duplicates();orig["j"]=orig.date.map(di)
 studied=pd.concat([old[["date","j","hold"]],orig],ignore_index=True).drop_duplicates();blocked=np.zeros(len(D),bool)
 for e in studied.itertuples():blocked[e.j:min(len(D),e.j+e.hold+6)]=True
 M=mod(o/"clock_freeze.py","clock");E,raw=M.freeze(cl,adj,bars,act,q);fresh=pd.read_csv(r/"dot_actual_constituent_freshness_gate_20270102"/"freshness_daily.csv");fresh=fresh[fresh.lag==1].set_index("date");E=E[E.hold>0].copy();E["overlap_studied"]= [bool(blocked[e.j:e.j+e.hold+6].any()) for e in E.itertuples()];E["fresh"]=E.date.map(fresh.fresh_stock_pools);N=E[~E.overlap_studied&E.fresh].copy();N["group"]=N.trigger.map({"510300":"hs300","510500":"zz500"});assert all(not blocked[e.j:e.j+e.hold+6].any() for e in N.itertuples())
 for n,v in [("all_1030_events",E),("disjoint_fresh_events",N),("raw_states",raw),("studied_intervals",studied)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(total_1030=len(E),no_overlap=int((~E.overlap_studied).sum()),disjoint_fresh=len(N),disjoint_modes=N["mode"].value_counts().to_dict(),studied_days=int(blocked.sum()),sha=hashlib.sha256((o/"disjoint_fresh_events.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(N.to_string(index=False))
if __name__=="__main__":main()

