"""Study365: observed price-path attribution, not a new strategy or fill model."""
from pathlib import Path
import argparse,importlib.util
import numpy as np,pandas as pd
def mod(p,n):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 a.out.mkdir(exist_ok=True,parents=True);parent=a.out.parent
 m=mod(parent/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","base")
 cl,adj,mat,ac,quality,audit=m.load(a.root)
 D=cl.index.tolist();idx={x:i for i,x in enumerate(D)}
 x=adj.to_numpy();codes=list(adj.columns)
 events=pd.read_csv(parent/"dot_v2_market_breadth_thrust_strategy_20270102"/"events.csv");events=events[(events.scope=="all")&(events.code==510300)].drop_duplicates("date")
 sh=pd.read_csv(parent/"dot_v2_standardized_shock_repair_20270102"/"events.csv");sh=sh[(sh.scope=="all")&(sh.policy=="repair300")].drop_duplicates("date").fillna("")
 R=[]
 for fam,ev in [("breadth",events),("shock_repair",sh)]:
  for v in ev.itertuples():
   d=v.date if fam=="breadth" else v.entry_signal
   if not d or d not in idx:continue
   j=idx[d];start=j+1;end=start+5
   if end>=len(D):continue
   for c in ("510300","510500"):
    o=adj[c].to_numpy()*mat[c][:,0,0]/cl[c].to_numpy()
    l=adj[c].to_numpy()
    # Adj open and close ratios carry confirmed cash/split adjustments.
    # Quarantine all six required sessions on exact source guard.
    if not quality[c][start:end+1].all():continue
    gap=np.log(o[start]/l[j])
    intra=sum(np.log(l[k]/o[k]) for k in range(start,end))
    overnight=sum(np.log(o[k+1]/l[k]) for k in range(start,end))
    total=np.log(o[end]/o[start]);assert abs(intra+overnight-total)<1e-10
    tick=adj[c].iloc[start]*mat[c][start,1,3]/cl[c].iloc[start]
    exec_delay=np.log(tick/o[start])
    signal_day=np.log(l[j]/l[j-1])
    R.append(dict(family=fam,state=v.state if fam=="breadth" else v.trend,shock_date=v.date,signal_date=d,entry_date=D[start],exit_date=D[end],code=c,observed_signal_day=signal_day,first_overnight=gap,first_0940_delay=exec_delay,hold_intraday=intra,hold_overnight=overnight,hold_total=total))
 W=pd.DataFrame(R);W.to_csv(a.out/"event_components.csv",index=False);groups=[]
 for k,g in W.groupby(["family","state","code"]):
    for pe,v in [("all",g),("2024+",g[g.signal_date>="2024-01-01"]),("late2026",g[g.signal_date>="2026-08-07"])]:
      if not len(v):continue
      r=dict(family=k[0],state=k[1],code=k[2],period=pe,n=len(v))
      for col in ("observed_signal_day","first_overnight","first_0940_delay","hold_intraday","hold_overnight","hold_total"):
         r[col]=v[col].mean()
      groups.append(r)
 S=pd.DataFrame(groups);S.to_csv(a.out/"summary.csv",index=False);print(S[S.period=="all"].round(5).to_string(index=False));print("rows",len(W))
if __name__=="__main__":main()

