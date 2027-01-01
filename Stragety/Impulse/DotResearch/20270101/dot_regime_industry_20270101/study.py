from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_regime_industry_20270101";OLD=R/"dot_regime_style_20270101"
sys.path.insert(0,str(R/"lib"))
# Use exact previous validated feature reader, extend only prior liquidity output; both clocks in one pass.
source=(OLD/"study.py").read_text(encoding="utf-8-sig").split("allrows=[];sentinel={}")[0]
source=source.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_regime_industry_20270101"')
source=source.replace('sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','base=np.arange(start,len(days)-10,10);shift=np.arange(start+5,len(days)-10,10);sched=np.r_[base,shift];end=sched+10;N=len(sched)')
source=source.replace('return dict(r10=r10[sched]','return dict(liq=liq[sched],r10=r10[sched]')
exec(compile(source,"verified_feature_reader","exec"),globals())
I=pd.read_csv(R/"industry72/industries.csv",dtype={"code":str,"industry":str})
assert len(I)==4025 and I.code.is_unique and I.industry.nunique()==81
assert hashlib.sha256((R/"industry72/industries.csv").read_bytes()).hexdigest()=="791cf5af1f789fd8d2576aaf73f893400e47be7f27c8615fbad7347dc160e18c"
industry=dict(zip(I.code,I.industry));labels=dict(zip(I.industry,I.label));groups=[];codes=[];arr=[]
for g,path,n in folders:
 f=R/path;au=pd.read_csv(f/"audit.csv",dtype={"code":str});cs=sorted(c for c in au.loc[au.accepted,"code"] if c!="510300");assert len(cs)==n and not set(cs)&set(codes) and all(c in industry for c in cs)
 ac=actions(f)
 for k,c in enumerate(cs):
  arr.append(read(c,f,ac));groups.append(g);codes.append(c)
  if (k+1)%60==0:print(g,k+1,flush=True)
 print(g,"loaded",len(cs),flush=True)
assert len(codes)==972
M={k:np.stack([a[k] for a in arr],axis=1) for k in arr[0]};del arr
codes=np.asarray(codes);groups=np.asarray(groups);ind=np.asarray([industry[c] for c in codes]);allinds=sorted(set(ind));assert len(allinds)==79
lookup=pd.read_csv(OLD/"consensus_paths.csv",dtype={"start":str,"end":str})
lookup=lookup.set_index(["schedule","group","start","end"]);assert lookup.index.is_unique
paths=[];diagnostic=[];plans=[];support=[];allnames=[]
def rank(ix,score,direction):
 return sorted(ix,key=lambda k:(-direction*score[k],codes[k]))
def diverse(order,count=5):
 out=[];seen=set()
 for k in order:
  if ind[k] not in seen:out.append(k);seen.add(ind[k])
  if len(out)==count:break
 return out
for clock,offset,sc in [("base",0,base),("shift5",len(base),shift)]:
 for jj,i in enumerate(sc):
  if jj<7:continue
  j=offset+jj;date=str(days[i].date());exit=str(days[i+10].date())
  q=M["qual"][j]&np.isfinite(M["r10"][j]);past=M["past"][j]&np.isfinite(M["r10"][j])&np.isfinite(M["old"][j])
  r=M["returns"][j];r10=M["r10"][j];old=M["old"][j];r20=M["r20"][j];vol=M["vol"][j];liq=M["liq"][j]
  for g,_,_ in folders:
   state=lookup.loc[(clock,g,date,exit),"state"];assert state in ("M","R","C");direction=-1 if state=="M" else 1 if state=="R" else 0
   # other groups exclusively estimate the industry factor at decision
   other=groups!=g;med={};oldmed={};longmed={};size={}
   for k in allinds:
    ix=np.flatnonzero(other&past&(ind==k))
    if len(ix)>=5:
     med[k]=float(np.median(r10[ix]));oldmed[k]=float(np.median(old[ix]));longmed[k]=float(np.median(r20[ix]));size[k]=len(ix)
   covered=np.array([k in med for k in ind]);ix=np.flatnonzero((groups==g)&q&covered);assert len(ix)>=5,(clock,date,g,len(ix))
   whole=float(r[ix].mean());sector10=np.array([med.get(k,np.nan) for k in ind]);sector_old=np.array([oldmed.get(k,np.nan) for k in ind]);sector20=np.array([longmed.get(k,np.nan) for k in ind])
   raw=(r10-EF["r10"][j])/np.where(vol>0,vol,np.nan);resid=(r10-sector10)/np.where(vol>0,vol,np.nan)
   industries=sorted(set(ind[ix]));sector_order=lambda d:sorted(industries,key=lambda k:(-d*med[k],k))[:5]
   def sector_picks(d,within):
    out=[]
    for k in sector_order(d):
     z=ix[ind[ix]==k]
     sc=liq if within=="liq" else resid;di=1 if within=="liq" else d;out.append(rank(z,sc,di)[0])
    return out
   def calc(sel):
    n=len(sel);gross=float(r[sel].sum()/5) if n else 0.;pool=whole*n/5;peer=[];names=set(sel)
    for k in sel:
     z=np.flatnonzero(q&(ind==ind[k])&other)
     z=[x for x in z if x not in names]
     peer.append(float(r[z].mean()) if len(z) else np.nan)
    peer_value=float(sum(peer)/5) if np.isfinite(peer).all() else np.nan
    return dict(n=n,gross=gross,pool=pool,peer=peer_value,cap=int(M["cap"][j,sel].sum()) if n else 0,corp=int(M["corp"][j,sel].sum()) if n else 0,stocks=" ".join(codes[sel]),industries=" ".join(ind[sel]),peer_ok=int(np.isfinite(peer).sum()))
   raw_m=calc(rank(ix,raw,1)[:5]);raw_r=calc(rank(ix,raw,-1)[:5]);neut_m=calc(rank(ix,resid,1)[:5]);neut_r=calc(rank(ix,resid,-1)[:5]);sector_m=calc(sector_picks(1,"liq"));sector_r=calc(sector_picks(-1,"liq"))
   diagnostic.append(dict(schedule=clock,group=g,start=date,end=exit,state=state,raw_m=raw_m["gross"],raw_r=raw_r["gross"],neutral_m=neut_m["gross"],neutral_r=neut_r["gross"],sector_m=sector_m["gross"],sector_r=sector_r["gross"],sector_m_industry=sector_m["peer"],sector_r_industry=sector_r["peer"],whole=whole,n_qualified=len(ix),n_total=int(((groups==g)&q).sum()),n_industries=len(industries)))
   support.append(dict(schedule=clock,group=g,start=date,qualified=len(ix),all_qualified=int(((groups==g)&q).sum()),industry_count=len(industries),supported_other=len(med),state=state))
   if direction:
    raw_sel=rank(ix,raw,direction)[:5];n_sel=rank(ix,resid,direction)[:5]
    d_sel=diverse(rank(ix,resid,direction))
    h=ix[(sector20[ix]>0)&((r10[ix]-sector10[ix])*direction>0)]
    if direction==-1:h=h[(old[h]-sector_old[h])>0]
    chosen={"raw_inverse":raw_sel,"neutral_inverse":n_sel,"neutral_diverse":d_sel,"sector_inverse_liquid":sector_picks(direction,"liq"),"sector_inverse_resid":sector_picks(direction,"resid"),"sector_momentum_liquid":sector_picks(1,"liq"),"healthy_repair":diverse(rank(h,resid,direction))}
   else:chosen={name:[] for name in ["raw_inverse","neutral_inverse","neutral_diverse","sector_inverse_liquid","sector_inverse_resid","sector_momentum_liquid","healthy_repair"]}
   base_raw=raw_m["gross"] if direction==1 else raw_r["gross"] if direction==-1 else 0.
   for name,sel in chosen.items():
    z=calc(sel)
    paths.append(dict(schedule=clock,group=g,start=date,end=exit,state=state,policy=name,direction=direction,raw_matched=base_raw*z["n"]/5,**z))
  if (jj+1)%30==0: print(clock,jj+1,"windows",flush=True)
P=pd.DataFrame(paths);D=pd.DataFrame(diagnostic);P.to_csv(O/"paths.csv",index=False);D.to_csv(O/"diagnostic.csv",index=False);pd.DataFrame(support).to_csv(O/"support.csv",index=False)
assert len(D)==(128+127)*7 and len(P)==len(D)*7
assert (P.n<=5).all() and (P.peer_ok==P.n).all()
P["period"]=np.where(P.start<"2024-01-01","early","late");rows=[]
for (clock,g,name),W in P.groupby(["schedule","group","policy"]):
 for per,Q in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  Q=Q.sort_values("start");n=len(Q);on=Q.n.to_numpy()>0;fraction=Q.n.to_numpy()/5;gross=Q.gross.to_numpy();pool=Q.pool.to_numpy();peer=Q.peer.to_numpy();raw=Q.raw_matched.to_numpy()
  # equal exposure: everything net of same turnover cost fraction
  for cost in [.003,.006]:
   net=gross-cost*fraction;pdlt=gross-pool;sdlt=peer-pool;stock=gross-peer;assert np.allclose(pdlt,sdlt+stock)
   rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"industry/{clock}/{g}/{name}/{per}/{cost}".encode()).digest()[:8],"little"));dr=np.zeros(5000)
   # Year-stratified same invested-fraction random dates; applies each date's observed selected policy return per invested fraction only to selected-date permutations as conditional timing diagnostic.
   # On flat dates the policy had no candidate outcomes. Use frozen hypothetical raw same direction? Instead random sign-free whole-pool return on same exact exposure shuffled across dates; separate explicitly.
   year=Q.start.str[:4].to_numpy()
   # use diagnostic whole-pool label for all dates, not observed portfolio if policy is cash
   diag=D[(D.schedule==clock)&(D.group==g)].set_index("start").loc[Q.start]
   w=diag.whole.to_numpy()-cost
   for y in np.unique(year):
    ix=np.flatnonzero(year==y);perm=rng.random((5000,len(ix))).argsort(axis=1);dr+=(fraction[ix][perm]*w[ix][None,:]).sum(axis=1)/n
   pct=(dr<net.mean()-1e-12).mean()+.5*(abs(dr-net.mean())<=1e-12).mean()
   eq=np.r_[1,np.cumprod(1+net)]
   rows.append(dict(schedule=clock,group=g,policy=name,period=per,cost=cost,n=n,invested=int(on.sum()),avg_slots=float(Q.n.mean()),net=net.mean(),gross=gross.mean(),whole_alpha=pdlt.mean(),sector_alpha=sdlt.mean(),stock_alpha=stock.mean(),trim3_total=np.sort(pdlt)[:-3].mean(),trim3_sector=np.sort(sdlt)[:-3].mean(),trim3_stock=np.sort(stock)[:-3].mean(),vs_raw=(gross-raw).mean(),random_pool_exposure=dr.mean(),percentile=pct,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),all_selected_cap=int(((Q.cap==Q.n)&on).sum()),five_full_cap=int(((Q.cap==5)&(Q.n==5)).sum()),corp=int(Q.corp.sum())))
X=pd.DataFrame(rows);X.to_csv(O/"summary.csv",index=False)
gate={}
for name in X.policy.unique():
 z=X[(X.policy==name)&(X.cost==.006)&X.period.isin(["early","late"])]
 passed=[]
 for g,Q in z.groupby("group"):
  term=Q.trim3_sector if name.startswith("sector_") and name.endswith("liquid") else Q.trim3_stock
  if ((Q.invested>=10)&(Q.net>0)&(Q.vs_raw>0)&(Q.trim3_total>0)&(term>0)).all():passed.append(g)
 gate[name]=dict(groups=passed,pass_gate=len(passed)>=5)
res=dict(stocks=len(codes),industry_count=len(allinds),paths=len(P),diagnostic=len(D),clocks={"base":128,"shift5":127},gate=gate,coverage_min=float((D.n_qualified/D.n_total).min()),coverage_avg=float((D.n_qualified/D.n_total).mean()),peer_missing=int((P.peer_ok!=P.n).sum()))
(O/"result.json").write_text(json.dumps(res,indent=2),encoding="utf8");print(res,flush=True)
print(X[(X.cost==.006)&(X.period=="all")][["schedule","group","policy","invested","net","sector_alpha","stock_alpha","trim3_total","trim3_stock","vs_raw","five_full_cap"]].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
