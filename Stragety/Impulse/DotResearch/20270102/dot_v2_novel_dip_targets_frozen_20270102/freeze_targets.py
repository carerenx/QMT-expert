from pathlib import Path
import argparse,json,hashlib
import pandas as pd
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out
t=pd.read_csv(o/"resolved_targets_partial.csv").sort_values(["date","arm"]);q=pd.read_csv(o/"quote_audit.csv",dtype={"symbol":str});events=pd.read_csv(o/"event_freeze.csv")
assert len(t)==19 and t.date.nunique()==19 and set(t.date)==set(events.date)
v=pd.read_csv(o/"initial_local_targets.csv");x=t.merge(v,on=["date","group","capital","mode","arm"],suffixes=("_new","_old"),validate="one_to_one");assert len(x)==len(v)==3 and x.picks_new.eq(x.picks_old).all()
for e in t.itertuples():
 z=q[(q.date==e.date)&(q.group==e.group)&q.eligible];assert z.symbol.tolist()==e.picks.split()
 for w in z.itertuples():
  f=o/"signal_bars"/f"{w.symbol}_{w.date}.npy";assert sha(f)==w.bar_sha
 assert len(z)==5
f=o/"actual_targets.csv";h=o/"target_freeze.json";assert not f.exists() and not h.exists()
t.to_csv(f,index=False);z=dict(sha=sha(f),rank_sha=sha(o/"rank_freeze.csv"),quote_sha=sha(o/"quote_audit.csv"),blocked_sha=sha(o/"blocked_groups.csv"),pairs=t.date.nunique(),arms=len(t),initial_exact=3,all_19=True);h.write_text(json.dumps(z,indent=2));print(z)

