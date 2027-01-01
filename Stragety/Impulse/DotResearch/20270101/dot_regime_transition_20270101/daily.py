from pathlib import Path
import sys,json,hashlib,warnings
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_regime_transition_20270101";OLD=R/"dot_regime_style_20270101"
sys.path.insert(0,str(R/"lib"))
source=(OLD/"study.py").read_text(encoding="utf-8-sig").split("allrows=[];sentinel={}")[0]
source=source.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_regime_transition_20270101"')
source=source.replace('sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','sched=np.arange(start-15,len(days)-10);end=sched+10;N=len(sched)')
source=source.replace('return dict(r10=r10[sched]','return dict(liq=liq[sched],ten=p[sched,30],entry=p[sched,41],buycap=bc,sellcap=sc,exitok=(np.abs(p[end,40]/ref[end]-1)<.093),r10=r10[sched]')
exec(compile(source,"previous_validated_features", "exec"),globals())
I=pd.read_csv(R/"industry72/industries.csv",dtype={"code":str,"industry":str})
assert hashlib.sha256((R/"industry72/industries.csv").read_bytes()).hexdigest()=="791cf5af1f789fd8d2576aaf73f893400e47be7f27c8615fbad7347dc160e18c"
industry=dict(zip(I.code,I.industry));codes=[];groups=[];arr=[]
for g,path,n in folders:
 f=R/path;au=pd.read_csv(f/"audit.csv",dtype={"code":str});cs=sorted(c for c in au.loc[au.accepted,"code"] if c!="510300");assert len(cs)==n and not set(cs)&set(codes) and all(c in industry for c in cs);ac=actions(f)
 for k,c in enumerate(cs):
  arr.append(read(c,f,ac));groups.append(g);codes.append(c)
  if (k+1)%60==0:print(g,k+1,flush=True)
 print(g,"loaded",len(cs),flush=True)
assert len(codes)==972
M={k:np.stack([a[k] for a in arr],axis=1) for k in arr[0]};del arr
codes=np.asarray(codes);groups=np.asarray(groups);ind=np.asarray([industry[c] for c in codes]);inds=sorted(set(ind));G=[g for g,_,_ in folders]
past=M["past"]&np.isfinite(M["r10"])&np.isfinite(M["old"])
corr=np.empty((N,len(G)))
for k,g in enumerate(G):
 for j in range(N):
  z=(groups==g)&past[j]
  corr[j,k]=pd.Series(M["r10"][j,z]).rank().corr(pd.Series(M["old"][j,z]).rank())
assert np.isfinite(corr).all()
previous=pd.read_csv(OLD/"consensus_paths.csv",dtype={"start":str,"end":str})
states=[];candidates=[];checks=0
for gi,g in enumerate(G):
 other=groups!=g;C=np.delete(corr,gi,axis=1);pos=(C>0).sum(axis=1);neg=(C<0).sum(axis=1);style=np.where(pos>=4,"M",np.where(neg>=4,"R","C"))
 # precompute peer industry score arrays by exact formation universe; target excluded
 meds=np.full((N,len(inds)),np.nan);oldmed=np.full_like(meds,np.nan);cnt=np.zeros_like(meds,dtype=int)
 with warnings.catch_warnings():
  warnings.simplefilter("ignore",RuntimeWarning)
  for h,k in enumerate(inds):
   ix=np.flatnonzero(other&(ind==k))
   if not len(ix):continue
   p=past[:,ix];cnt[:,h]=p.sum(axis=1);z=np.where(p,M["r10"][:,ix],np.nan);o=np.where(p,M["old"][:,ix],np.nan)
   meds[:,h]=np.where(cnt[:,h]>=5,np.nanmedian(z,axis=1),np.nan);oldmed[:,h]=np.where(cnt[:,h]>=5,np.nanmedian(o,axis=1),np.nan)
 breadth=np.sum(past[:,other]&(M["r20"][:,other]>0),axis=1)/np.sum(past[:,other],axis=1)
 broad_delta=np.r_[np.full(10,np.nan),breadth[10:]-breadth[:-10]]
 prev="";age=0;last_nonneutral="";last_sector="";last_breadth="";sector_age=0
 prev_lookup=previous[previous.group.eq(g)].set_index("start")
 for j,i in enumerate(sched):
  date=str(days[i].date());exit=str(days[i+10].date());cur=style[j]
  age=age+1 if cur==prev else 1
  first=cur!="C" and cur!=prev
  flip=cur!="C" and last_nonneutral!="" and cur!=last_nonneutral
  if cur!="C":last_nonneutral=cur
  valid=np.isfinite(meds[j])&np.isfinite(oldmed[j])
  sector_corr=float(pd.Series(meds[j,valid]).rank().corr(pd.Series(oldmed[j,valid]).rank()))
  sector_state="M" if sector_corr>0 else "R" if sector_corr<0 else "C"
  sector_age=sector_age+1 if sector_state==last_sector else 1
  sector_first=sector_state!="C" and last_sector!="" and sector_state!=last_sector
  # first breadth transition only.
  bstate=("expansion" if EF["r20"][j]>0 else "repair") if broad_delta[j]>=.1 else ("divergence" if EF["r20"][j]>0 else "deterioration") if broad_delta[j]<=-.1 else "stable"
  bfirst=bstate in ("expansion","repair") and bstate!=last_breadth
  if date in prev_lookup.index:
   for z in prev_lookup.loc[[date]].itertuples():assert z.state==cur,(g,date,z.state,cur)
   checks+=len(prev_lookup.loc[[date]])
  states.append(dict(group=g,day=date,end=exit,i=int(i),state=cur,age=age,votes=int(pos[j]),neg_votes=int(neg[j]),first=first,flip=flip,confirm=age==3 and cur!="C",sector_corr=sector_corr,sector_state=sector_state,sector_first=sector_first,sector_age=sector_age,breadth=float(breadth[j]),breadth_delta=float(broad_delta[j]),breadth_state=bstate,breadth_first=bfirst,etf_r20=float(EF["r20"][j]),etf_fwd=float(EF["returns"][j])))
  prev=cur;last_sector=sector_state;last_breadth=bstate
  if i<start:continue
  q=M["qual"][j]&np.isfinite(M["r10"][j]);covered=np.isin(ind,np.asarray(inds)[valid]);ix=np.flatnonzero(q&covered&(groups==g));peerix=np.flatnonzero(q&covered&other)
  assert len(ix)>=5 and len(peerix)>0
  r=M["returns"][j];liq=M["liq"][j];ten=M["ten"][j];entry=M["entry"][j]
  pool=float(r[ix].mean());peerpool=float(r[peerix].mean())
  md={inds[h]:float(meds[j,h]) for h in np.flatnonzero(valid)}
  # Actual target sector availability and pure other-six sector return, both decided from known eligibility
  av=sorted(set(ind[ix])&set(ind[peerix]));pa=sorted(set(ind[peerix]))
  peer_ret={k:float(r[peerix[ind[peerix]==k]].mean()) for k in pa}
  for direction in (1,-1):
   ranked=sorted(av,key=lambda k:(-direction*md[k],k))[:5]
   wide=sorted(pa,key=lambda k:(-direction*md[k],k))[:5]
   widegross=sum(peer_ret[k] for k in wide)/5;widefraction=len(wide)/5
   sel=[]
   for k in ranked:
    z=ix[(ind[ix]==k)&(ten[ix]*100<=4950)]
    z=sorted(z,key=lambda k:(-liq[k],codes[k]))[:2];sel.extend(z)
   qty=np.array([int(5000*.994/entry[x]/100)*100 for x in sel],dtype=int)
   w=qty*entry[sel]/50000 if sel else np.array([],dtype=float);assert w.sum()<=1+1e-9
   gross=float(np.dot(w,r[sel])) if sel else 0.
   fills=(qty>=100)&(qty<=M["buycap"][j,sel])&(qty<=M["sellcap"][j,sel])&M["exitok"][j,sel] if sel else np.array([],dtype=bool)
   sector=float(np.dot(w,[peer_ret[ind[k]] for k in sel])) if sel else 0.
   candidates.append(dict(group=g,day=date,end=exit,i=int(i),direction=direction,state=cur,wide=widegross-.006*widefraction,wide_fraction=widefraction,wide_alpha=widegross-peerpool*widefraction,wide_etf=widegross-.006*widefraction-(EF["returns"][j]-.002)*widefraction,wide_sectors=" ".join(wide),basket=gross-.006*w.sum(),fraction=float(w.sum()),basket_alpha=gross-peerpool*w.sum(),basket_etf=gross-.006*w.sum()-(EF["returns"][j]-.002)*w.sum(),sector_alpha=sector-peerpool*w.sum(),stock_alpha=gross-sector,pool_alpha=gross-pool*w.sum(),peerpool=peerpool,pool=pool,selected=len(sel),cap=int(fills.sum()),complete_cap=len(sel)==10 and bool(fills.all()),corp=int(M["corp"][j,sel].sum()) if sel else 0,codes=" ".join(codes[sel]),sectors=" ".join(ind[sel])))
 print(g,"daily states and candidates",flush=True)
S=pd.DataFrame(states);P=pd.DataFrame(candidates);S.to_csv(O/"daily_states.csv",index=False);P.to_csv(O/"daily_candidates.csv",index=False)
assert checks==len(previous), (checks,len(previous))
assert len(P)==int((sched>=start).sum())*7*2 and P.set_index(["group","day","direction"]).index.is_unique
# Reconcile price-proxy selection and net with the previous width=5x2, frozen base and shifted date slices.
old_b=pd.read_csv(R/"dot_regime_industry_20270101/basket_paths.csv");old_b=old_b[(old_b.width=="5x2")&~old_b.risk_gate&(old_b.cost==.006)&(old_b.state!="C")].copy();old_b["direction"]=np.where(old_b.state=="M",-1,1)
Z=old_b.merge(P,left_on=["group","start","direction"],right_on=["group","day","direction"],validate="one_to_one")
assert len(Z)==len(old_b);assert np.allclose(Z.net,Z.basket,atol=1e-10,rtol=1e-10)
assert (Z.codes_x.fillna("")==Z.codes_y.fillna("")).all()
audit=dict(stocks=len(codes),groups=len(G),industry_count=len(inds),daily_states=len(S),daily_candidates=len(P),previous_state_matches=checks,previous_basket_matches=len(Z),first=str(days[start].date()),last=str(days[sched[-1]].date()))
(O/"audit.json").write_text(json.dumps(audit,indent=2),encoding="utf8");print(audit,flush=True)
