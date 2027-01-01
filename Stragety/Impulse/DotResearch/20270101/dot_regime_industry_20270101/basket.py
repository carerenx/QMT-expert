from pathlib import Path
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_industry_20270101")
s=(O/"study.py").read_text(encoding="utf-8-sig").split("paths=[];diagnostic=[]")[0]
# Add only additional already-available fields required to calculate whole-share size and capacity.
needle="exec(compile(source,"
s=s.replace(needle,'''source=source.replace('return dict(liq=liq[sched],r10=r10[sched]','return dict(liq=liq[sched],ten=p[sched,30],entry=p[sched,41],buycap=bc,sellcap=sc,exitok=(np.abs(p[end,40]/ref[end]-1)<.093),r10=r10[sched]')
'''+needle)
exec(compile(s,"basket_frozen_features","exec"),globals())
paths=[];stockrows=[];sector_diag=[]
for clock,offset,sc in [("base",0,base),("shift5",len(base),shift)]:
 for jj,i in enumerate(sc):
  if jj<7:continue
  j=offset+jj;date=str(days[i].date());exit=str(days[i+10].date())
  q=M["qual"][j]&np.isfinite(M["r10"][j]);past=M["past"][j]&np.isfinite(M["r10"][j])&np.isfinite(M["old"][j])
  r=M["returns"][j];r10=M["r10"][j];r20=M["r20"][j];liq=M["liq"][j];ten=M["ten"][j];entry=M["entry"][j]
  for g,_,_ in folders:
   st=lookup.loc[(clock,g,date,exit),"state"];direction=-1 if st=="M" else 1 if st=="R" else 0
   other=groups!=g;med={}
   for k in allinds:
    ix0=np.flatnonzero(other&past&(ind==k))
    if len(ix0)>=5:med[k]=float(np.median(r10[ix0]))
   supported=np.asarray([k in med for k in ind]);ix=np.flatnonzero((groups==g)&q&supported);peerix=np.flatnonzero(other&q&supported)
   assert len(ix)>=5 and len(peerix)>0
   breadth=float((r20[other&past]>0).mean());bear=bool(breadth<=.4 and EF["r20"][j]<0)
   pool=float(r[ix].mean());peerpool=float(r[peerix].mean());available=sorted(set(ind[ix]))
   ranked=sorted(available,key=lambda k:(-direction*med[k],k)) if direction else []
   # Pure sector equal-weight proxy independent of choice of target stock. 
   if direction:
    ss=ranked[:5];sr=[float(r[peerix[ind[peerix]==k]].mean()) for k in ss]
    sr=np.array(sr);assert np.isfinite(sr).all()
    sector_diag.append(dict(schedule=clock,group=g,start=date,end=exit,state=st,bear=bear,breadth=breadth,gross=float(sr.sum()/5),peerpool=peerpool*len(sr)/5,alpha=float(sr.sum()/5-peerpool*len(sr)/5),sectors=" ".join(ss)))
   for ns,nk in [(5,1),(5,2),(3,3)]:
    slots=ns*nk;budget=50000/slots;orders=[]
    # Sector selection based on target eligible sector availability only; do not swap out an unaffordable industry later.
    for k in ranked[:ns]:
     z=[x for x in ix if ind[x]==k and ten[x]*100<=budget*.99]
     z=sorted(z,key=lambda x:(-liq[x],codes[x]))[:nk]
     for x in z:orders.append(x)
    for usegate in [False,True]:
     selected=[] if usegate and bear else orders
     for fee in [.003,.006]:
      qty=np.array([int(budget*(1-fee)/entry[x]/100)*100 for x in selected],dtype=int)
      w=qty*entry[selected]/50000 if selected else np.array([],dtype=float);assert (w>=0).all() and w.sum()<=1+1e-9
      gross=float((w*r[selected]).sum());net=float(gross-fee*w.sum());base_pool=pool*w.sum();base_other=peerpool*w.sum()
      pr=[]
      for k in selected:
       z=peerix[ind[peerix]==ind[k]];assert len(z)>0;pr.append(float(r[z].mean()))
      sector=float(np.dot(w,pr)) if selected else 0.
      fills=(qty>=100)&(qty<=M["buycap"][j,selected])&(qty<=M["sellcap"][j,selected])&M["exitok"][j,selected] if selected else np.array([],dtype=bool)
      row=dict(schedule=clock,group=g,start=date,end=exit,state=st,bear=bear,width=f"{ns}x{nk}",risk_gate=usegate,cost=fee,selected=len(selected),n_affordable=int((qty>=100).sum()),n_sectors=len(set(ind[selected])),full_cap=int(fills.sum()),all_cap=bool(len(selected)>0 and fills.all() and len(selected)==slots),fraction=float(w.sum()),gross=gross,net=net,pool_alpha=gross-base_pool,sector_alpha=sector-base_other,stock_alpha=gross-sector,whole_peer_alpha=gross-base_other,sector_proxy=sector,base_other=base_other,corp=int(M["corp"][j,selected].sum()) if selected else 0,codes=" ".join(codes[selected]),industries=" ".join(ind[selected]))
      assert abs(row["sector_alpha"]+row["stock_alpha"]-row["whole_peer_alpha"])<1e-12
      paths.append(row)
  if (jj+1)%40==0:print(clock,jj+1,flush=True)
P=pd.DataFrame(paths);P.to_csv(O/"basket_paths.csv",index=False);S=pd.DataFrame(sector_diag);S.to_csv(O/"pure_sector_proxy.csv",index=False);P["period"]=np.where(P.start<"2024-01-01","early","late")
X=[]
for (clock,g,width,gate,cost),W in P.groupby(["schedule","group","width","risk_gate","cost"]):
 for per,Q in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  Q=Q.sort_values("start");n=len(Q);a=Q.net.to_numpy();eq=np.r_[1,np.cumprod(1+a)];on=Q.fraction>0
  def trim(col):return np.sort(Q[col].to_numpy())[:-3].mean()
  X.append(dict(schedule=clock,group=g,width=width,risk_gate=gate,cost=cost,period=per,n=n,invested=int(on.sum()),fraction=Q.fraction.mean(),net=a.mean(),pool_alpha=Q.pool_alpha.mean(),sector_alpha=Q.sector_alpha.mean(),stock_alpha=Q.stock_alpha.mean(),trim3_pool=trim("pool_alpha"),trim3_sector=trim("sector_alpha"),trim3_stock=trim("stock_alpha"),trim3_net=trim("net"),complete_cap=int(Q.all_cap.sum()),seat_cap=Q.full_cap.sum()/max(1,Q.selected.sum()),selected=Q.selected.sum(),compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min()))
X=pd.DataFrame(X);X.to_csv(O/"basket_summary.csv",index=False)
# fixed width and risk comparisons at matched dollar exposure. Use unscaled baseline for account return comparison too.
Y=P.set_index(["schedule","group","start","width","risk_gate","cost"]);pairs=[]
for k,Q in P.groupby(["schedule","group","width","risk_gate","cost"]):
  clock,g,width,gate,cost=k
  Q=Q.copy()
  B=Y.xs((clock,g,"5x1",gate,cost),level=["schedule","group","width","risk_gate","cost"]).loc[Q.start]
  base= B.net.to_numpy();basef=B.fraction.to_numpy()
  expected=np.divide(base,Q.fraction.to_numpy()*0+basef,out=np.zeros(len(Q)),where=basef>0)*Q.fraction.to_numpy()
  match=(basef>0)|(Q.fraction.to_numpy()==0)
  d=Q.net.to_numpy()-expected
  for per,mask in [("all",np.ones(len(Q),bool)),("early",Q.start.to_numpy()<"2024-01-01"),("late",Q.start.to_numpy()>="2024-01-01")]:
   ok=mask&match;z=d[ok]
   pairs.append(dict(schedule=clock,group=g,width=width,risk_gate=gate,cost=cost,period=per,n=int(ok.sum()),unmatched=int((mask&~match).sum()),vs5x1=float(z.mean()),trim3=float(np.sort(z)[:-3].mean()),absolute_diff=float((Q.net.to_numpy()-base)[mask].mean())))
B=pd.DataFrame(pairs);B.to_csv(O/"basket_matched.csv",index=False)
S["period"]=np.where(S.start<"2024-01-01","early","late");R=[]
for (clock,g),W in S.groupby(["schedule","group"]):
 for per,Q in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  for gate in [False,True]:
   Q=Q.copy()
   if gate:Q=Q[~Q.bear]
   # Per invested opportunity, not time-weighted. hypothetical sector basket: no stock execution.
   a=Q.gross-.006*Q.sectors.str.split().str.len()/5
   R.append(dict(schedule=clock,group=g,period=per,risk_gate=gate,n=len(Q),net=a.mean(),alpha=Q.alpha.mean(),trim3_alpha=np.sort(Q.alpha.to_numpy())[:-3].mean(),trim3_net=np.sort(a.to_numpy())[:-3].mean()))
S2=pd.DataFrame(R);S2.to_csv(O/"pure_sector_summary.csv",index=False)
print("paths",len(P),"theoretical sector paths",len(S),flush=True)
print("\nRecent account results averaged over target pools")
T=X[(X.cost==.006)&(X.period=="late")].groupby(["schedule","width","risk_gate"],as_index=False).agg(net=("net","mean"),sector_alpha=("sector_alpha","mean"),stock_alpha=("stock_alpha","mean"),trim3_pool=("trim3_pool","mean"),trim3_net=("trim3_net","mean"),positive=("net",lambda x:int((x>0).sum())),invested=("fraction","mean"),seat_cap=("seat_cap","mean"),cap=("complete_cap","sum"))
T.to_csv(O/"basket_recent_aggregate.csv",index=False);print(T.to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print("\nAll-period prices by pool")
print(X[(X.cost==.006)&(X.period=="all")&~X.risk_gate][["schedule","group","width","net","trim3_pool","sector_alpha","stock_alpha","seat_cap","complete_cap"]].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print("\nSector theoretical recent",S2[(S2.period=="late")&~S2.risk_gate].groupby("schedule").agg(net=("net","mean"),alpha=("alpha","mean"),trim3_alpha=("trim3_alpha","mean"),trim3_net=("trim3_net","mean"),positive=("net",lambda s:int((s>0).sum()))).to_string(float_format=lambda x:f"{100*x:.3f}"))
