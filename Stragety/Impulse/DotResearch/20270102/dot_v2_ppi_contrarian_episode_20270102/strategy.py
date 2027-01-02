"""Study473: contiguous published PPI contraction episode attribution (no new return search)."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;src=r/"dot_v2_ppi_contrarian_independent_20270102"
 d=pd.read_csv(src/"daily.csv",dtype={"code":str});E=pd.read_csv(src/"decisions.csv")
 d=d[d.source.isin(["old_proxy","recent_actual"]) & d.policy.isin(["contrarian","passive","lagged","reserve30"]) & (d.capital==50000) & (d.slip==.0015)]
 T=[];P=[];A=[];N=[]
 for (source,off,code),g in d.groupby(["source","offset","code"]):
  e=E[(E.source==source)&(E.offset==off)].copy().sort_values("signal_date");e["run"]=e.condition.ne(e.condition.shift()).cumsum()
  z=g.pivot(index="date",columns="policy",values="ret").sort_index();assert z.notna().all().all()
  j=np.searchsorted(e.signal_date.to_numpy(),z.index.to_numpy(),side="left")-1;assert (j>=0).all()
  run=e.run.to_numpy()[j];active=e.condition.to_numpy()[j];log=np.log1p(z)
  actual=g[g.policy=="contrarian"].set_index("date").loc[z.index];assert len(actual)==len(z)
  for k in sorted(set(run)):
   mask=run==k;dates=z.index[mask];is_active=bool(active[mask][0]);a0=log.loc[mask,"contrarian"];rec=dict(source=source,offset=off,code=code,episode=int(k),active=is_active,start=dates[0],end=dates[-1],days=len(dates),actual_held_days=int((actual.loc[mask,"qty"]>0).sum()),strategy_log=float(a0.sum()),fees=float(actual.loc[mask,"fees"].sum()/50000))
   for ctrl in ["passive","lagged","reserve30"]:
    rec[ctrl+"_log"]=float(log.loc[mask,ctrl].sum());rec["alpha_"+ctrl]=float((a0-log.loc[mask,ctrl]).sum())
   T.append(rec)
  g0=pd.DataFrame([x for x in T if x["source"]==source and x["offset"]==off and x["code"]==code]);assert abs(g0.strategy_log.sum()-log.contrarian.sum())<1e-10
  q=g0[g0.active];n=len(q);assert n>=1;sorted_ret=np.sort(q.strategy_log.to_numpy())
  # active episode bootstrap, assuming independent episodes as diagnostic only, not statistical proof.
  rng=np.random.default_rng(20270102);idx=rng.integers(0,n,(4000,n));dist=q.strategy_log.to_numpy()[idx].sum(1)
  A.append(dict(source=source,offset=off,code=code,active_episodes=n,total_log=log.contrarian.sum(),active_log=q.strategy_log.sum(),inactive_log=g0[~g0.active].strategy_log.sum(),positive_episodes=int((q.strategy_log>0).sum()),best_episode_log=sorted_ret[-1],worst_episode_log=sorted_ret[0],leave_best_active=float(log.contrarian.sum()-sorted_ret[-1]),leave_best_two=float(log.contrarian.sum()-sorted_ret[-min(2,n):].sum()),episode_boot_lo=np.quantile(dist,.025),episode_boot_hi=np.quantile(dist,.975)))
  for ctrl in ["passive","lagged","reserve30"]:
   col="alpha_"+ctrl;total=g0[col].sum();assert abs(total-(log.contrarian-log[ctrl]).sum())<1e-10
   active_sort=np.sort(q[col].to_numpy());all_sort=np.sort(g0[col].to_numpy());positive=q[q[col]>0][col]
   P.append(dict(source=source,offset=off,code=code,control=ctrl,episodes=len(g0),active_episodes=n,total_alpha=total,active_alpha=q[col].sum(),inactive_alpha=g0[~g0.active][col].sum(),active_positive=int((q[col]>0).sum()),leave_best_active=total-active_sort[-1],leave_best_two_active=total-active_sort[-min(2,n):].sum(),leave_best_any_regime=total-all_sort[-1],leave_best_two_any=total-all_sort[-min(2,len(all_sort)):].sum()))
   for k in g0.episode:N.append(dict(source=source,offset=off,code=code,control=ctrl,removed_episode=int(k),removed_active=bool(g0[g0.episode==k].active.iloc[0]),remaining_alpha=float(total-g0[g0.episode==k][col].iloc[0])))
 T=pd.DataFrame(T);P=pd.DataFrame(P);A=pd.DataFrame(A);N=pd.DataFrame(N)
 for name,obj in [("episodes",T),("concentration",A),("relative_concentration",P),("leave_one",N)]:obj.to_csv(o/(name+".csv"),index=False)
 proof=dict(account_groups=len(A),episode_rows=len(T),relative_checks=len(P),leave_one_checks=len(N),maxerr=0.,daily_sha=hashlib.sha256((src/"daily.csv").read_bytes()).hexdigest(),not_new_backtest=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(A.round(4).to_string(index=False));print(P[P.control.isin(["passive","lagged"])].round(4).to_string(index=False))
if __name__=="__main__":main()
