from pathlib import Path
import sys,json
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_strategy_response_20270101";OLD=R/"dot_regime_style_20270101"
sys.path.insert(0,str(R/"lib"))
source=(OLD/"study.py").read_text(encoding="utf-8-sig").split("allrows=[];sentinel={}")[0]
source=source.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_strategy_response_20270101"')
source=source.replace('sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','sched=np.arange(start,len(days)-10);end=sched+10;N=len(sched)')
source=source.replace('return dict(r10=r10[sched]','return dict(draw60=(a.shift(1)/a.rolling(60).max().shift(1)-1).to_numpy()[sched],ten=p[sched,30],entry=p[sched,41],buycap=bc,sellcap=sc,exitok=(np.abs(p[end,40]/ref[end]-1)<.093),r10=r10[sched]')
exec(compile(source,"previous_validated_features","exec"),globals())
rows=[]
for g,path,n in folders:
 f=R/path;au=pd.read_csv(f/"audit.csv",dtype={"code":str});cs=sorted(c for c in au.loc[au.accepted,"code"] if c!="510300");assert len(cs)==n;ac=actions(f);arr=[]
 for k,c in enumerate(cs):
  arr.append(read(c,f,ac))
  if (k+1)%60==0:print(g,k+1,flush=True)
 M={k:np.stack([z[k] for z in arr],axis=1) for k in arr[0]};codes=np.asarray(cs);del arr
 for j,i in enumerate(sched):
  score=(M["r10"][j]-EF["r10"][j])/np.where(M["vol"][j]>0,M["vol"][j],np.nan);q=M["qual"][j]&np.isfinite(score)&(M["ten"][j]*100<=9900)
  ix=np.flatnonzero(q);r=M["returns"][j];entry=M["entry"][j]
  for d in [1,-1]:
   sel=sorted(ix,key=lambda k:(-d*score[k],codes[k]))[:5];qty=np.array([int(10000*.994/entry[k]/100)*100 for k in sel],dtype=int)
   w=qty*entry[sel]/50000 if sel else np.array([],float);gross=float(np.dot(w,r[sel]));cap=(qty>=100)&(qty<=M["buycap"][j,sel])&(qty<=M["sellcap"][j,sel])&M["exitok"][j,sel] if sel else np.array([],bool)
   rows.append(dict(group=g,day=str(days[i].date()),end=str(days[i+10].date()),i=int(i),direction=d,stock=gross-.006*w.sum(),fraction=float(w.sum()),selected=len(sel),cap=int(cap.sum()),codes=" ".join(codes[sel]),corp=int(M["corp"][j,sel].sum()) if sel else 0))
 print(g,"direct stock arms",flush=True)
A=pd.DataFrame(rows);A.to_csv(O/"stock_arms.csv",index=False)
D=pd.read_csv(R/"dot_regime_transition_20270101/daily_candidates.csv");S=pd.read_csv(R/"dot_regime_transition_20270101/daily_states.csv");K=pd.read_csv(R/"dot_regime_commonality_20270101/daily_states.csv")
base=S[["group","day","end","i","state","votes","neg_votes","breadth","breadth_delta","etf_fwd"]].merge(K[["group","day","end","i","common","common_threshold","resid","resid_threshold","state"]],on=["group","day","end","i"],suffixes=("_style","_common"),validate="one_to_one");base=base[base.i>=start].copy()
features=pd.DataFrame(dict(i=sched,etf_r20=EF["r20"],etf_vol=EF["vol"],etf_dd60=EF["draw60"]))
base=base.merge(features,on="i",validate="many_to_one");base["common_dev"]=base.common-base.common_threshold;base["disp_dev"]=base.resid-base.resid_threshold;base["style_vote"]=(base.votes-base.neg_votes)/6
assert len(base)==9401
for di,suffix in [(1,"m"),(-1,"r")]:
 C=D[D.direction==di][["group","day","basket","fraction","selected","cap"]].rename(columns={k:"sector_"+suffix+"_"+k for k in ["basket","fraction","selected","cap"]})
 T=A[A.direction==di][["group","day","stock","fraction","selected","cap"]].rename(columns={k:"stock_"+suffix+"_"+k for k in ["stock","fraction","selected","cap"]})
 base=base.merge(C,on=["group","day"],validate="one_to_one").merge(T,on=["group","day"],validate="one_to_one")
base["ETF"]=base.etf_fwd-.002;base["cash"]=0.
base=base.rename(columns={"sector_m_basket":"sector_m","sector_r_basket":"sector_r","stock_m_stock":"stock_m","stock_r_stock":"stock_r"})
needed=["etf_r20","etf_vol","etf_dd60","breadth","breadth_delta","common_dev","disp_dev","style_vote","ETF","sector_m","sector_r","stock_m","stock_r"]
assert np.isfinite(base[needed].to_numpy()).all()
base.to_csv(O/"response_panel.csv",index=False)
audit=dict(stocks=972,groups=7,panel=len(base),daily_stock_arms=len(A),first=str(days[start].date()),last=str(days[sched[-1]].date()),features=needed[:8],arms=needed[8:])
(O/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf8");print(audit,flush=True)
