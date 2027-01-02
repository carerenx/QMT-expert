"""Freeze chosen residual sets in original rank order, before holding evaluation."""
from pathlib import Path
import argparse,json,hashlib
import pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
q=pd.read_csv(o/"signal_audit.csv",dtype={"symbol":str});T=pd.read_csv(o/"resolved_targets.csv");B=pd.read_csv(o/"baseline_targets.csv");assert len(T)==74 and T.date.nunique()==37
for i,e in T.iterrows():
 w=q[(q.date==e.date)&q.symbol.isin(e.picks.split())].sort_values("rank");assert len(w)==5 and w.eligible.all()
 for z in w.itertuples():assert sha(o/"signal_bars"/f"{z.symbol}_{z.date}.npy")==z.sha
 T.loc[i,"picks"]=" ".join(w.symbol)
 if not e.changed:assert T.loc[i,"picks"]==e.baseline
f=o/"actual_targets.csv";assert not f.exists();T.sort_values(["date","arm"]).to_csv(f,index=False)
h=dict(sha=sha(f),signal_sha=sha(o/"signal_audit.csv"),candidate_sha=sha(o/"candidate_prefix.csv"),event_sha=sha(o/"event_freeze.csv"),dates=37,arms=74,blocked=3,original_order_for_execution=True);(o/"target_freeze.json").write_text(json.dumps(h,indent=2));print(h)

