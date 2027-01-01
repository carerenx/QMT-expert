from pathlib import Path
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_transition_20270101")
s=(O/"daily.py").read_text(encoding="utf-8-sig").split("corr=np.empty")[0]
needle="exec(compile(source,"
s=s.replace(needle,'''source=source.replace('return dict(liq=liq[sched],ten=p[sched,30]','return dict(badj=scale*p[:,41],sadj=scale*p[:,40],pentry=p[:,41],capbuy=np.minimum(v[:,40],v[:,41])*.01,capsell=np.minimum(v[:,39],v[:,40])*.01,exitvalid=(np.abs(p[:,40]/ref-1)<.093),rat10all=r10,oldall=r10old,pastall=past,corpall=np.cumsum((ca!=0)|(sp!=1)),liq=liq[sched],ten=p[sched,30]')
'''+needle)
assert 'rat10all' in s;exec(compile(s,"same_frozen_daily_features","exec"),globals())
S=pd.read_csv(O/"daily_states.csv");E0=pd.read_csv(O/"events.csv");E1=pd.read_csv(O/"maturity/events.csv")
E=pd.concat([E0[E0.method=="repeat"],E1[E1.method=="confidence5"]],ignore_index=True)
gidx={v:k for k,v in enumerate(G)};cidx={c:k for k,c in enumerate(codes)}
# extend prior-close style state for only the final dates with no complete 10-day entrants.
last=int(S.i.max());X=[]
for i in range(last+1,len(days)):
 cr=[]
 for g in G:
  z=(groups==g)&M["pastall"][i]&np.isfinite(M["rat10all"][i])&np.isfinite(M["oldall"][i])
  cr.append(pd.Series(M["rat10all"][i,z]).rank().corr(pd.Series(M["oldall"][i,z]).rank()))
 for gi,g in enumerate(G):
  x=np.delete(np.asarray(cr),gi);st="M" if (x>0).sum()>=4 else "R" if (x<0).sum()>=4 else "C";X.append(dict(group=g,i=i,day=str(days[i].date()),state=st))
X=pd.DataFrame(X);X.to_csv(O/"exit_state_extension.csv",index=False)
state=pd.concat([S[["group","i","day","state"]],X],ignore_index=True).set_index(["group","i"]).state
assert state.index.is_unique
rows=[];decision=[];maxdelta=0.;wide_delta=0.
for n,e in enumerate(E.itertuples()):
 g=e.group;i=int(e.i);j=i-int(sched[0]);assert sched[j]==i and state.loc[(g,i)]==e.style
 other=groups!=g
 prior=M["past"][j]&np.isfinite(M["r10"][j])&np.isfinite(M["old"][j]);q=M["qual"][j]&np.isfinite(M["r10"][j])
 support=set(k for k in set(ind) if int((other&prior&(ind==k)).sum())>=5)
 peer=np.flatnonzero(other&q&np.isin(ind,list(support)));assert len(peer)>0
 ix=np.asarray([cidx[c] for c in str(e.codes).split() if c!="nan"],dtype=int)
 qty=(5000*.994/M["pentry"][i,ix]/100).astype(int)*100
 w=qty*M["pentry"][i,ix]/50000;assert abs(w.sum()-e.fraction)<1e-10
 peer_sectors=str(e.wide_sectors).split();assert len(peer_sectors)==5
 secix=[peer[ind[peer]==k] for k in peer_sectors];assert all(len(x)>0 for x in secix)
 stock_peers=[peer[ind[peer]==ind[k]] for k in ix]
 opposite="R" if e.state=="M" else "M"
 lost=next((h for h in range(1,11) if state.loc[(g,i+h)]!=e.state),10)
 flip=next((h for h in range(1,11) if state.loc[(g,i+h)]==opposite),10)
 decision.append(dict(group=g,method=e.method,day=e.day,state=e.state,i=i,lost_h=lost,flip_h=flip,first_exit_state=state.loc[(g,i+lost)],flip_exit_state=state.loc[(g,i+flip)]))
 for h in range(1,11):
  ret=M["sadj"][i+h]/M["badj"][i]-1;et=EF["sadj"][i+h]/EF["badj"][i]-1
  gross=float(np.dot(w,ret[ix]));net=gross-.006*w.sum()
  broad=float(ret[peer].mean());sector=float(np.dot(w,[float(ret[z].mean()) for z in stock_peers])) if len(ix) else 0
  wide=float(sum(float(ret[z].mean()) for z in secix)/5-.006)
  cap=(qty>=100)&(qty<=M["capbuy"][i,ix])&(qty<=M["capsell"][i+h,ix])&M["exitvalid"][i+h,ix]
  corp=int((M["corpall"][i+h,ix]>M["corpall"][i,ix]).sum())
  rows.append(dict(group=g,method=e.method,day=e.day,original_end=e.end,exit=str(days[i+h].date()),i=i,state=e.state,h=h,basket=net,basket_alpha=gross-broad*w.sum(),basket_etf=net-(et-.002)*w.sum(),wide=wide,wide_alpha=wide+.006-broad,wide_etf=wide-(et-.002),sector_alpha=sector-broad*w.sum(),stock_alpha=gross-sector,selected=len(ix),cap=int(cap.sum()),corp=corp,fraction=float(w.sum())))
  if h==10:
   maxdelta=max(maxdelta,abs(net-e.basket));wide_delta=max(wide_delta,abs(wide-e.wide));assert abs(net-e.basket)<1e-10 and abs(wide-e.wide)<1e-10,(g,e.day,net,e.basket,wide,e.wide)
 if (n+1)%300==0:print(n+1,len(E),flush=True)
P=pd.DataFrame(rows);D=pd.DataFrame(decision);P.to_csv(O/"exit_horizon_paths.csv",index=False);D.to_csv(O/"exit_decisions.csv",index=False)
assert len(P)==10*len(E) and len(D)==len(E)
assert (D.lost_h<=D.flip_h).all()
print("fixed10 exact match",len(E),maxdelta,wide_delta,flush=True)
summary=[];chosen=[]
for (g,method),W in P.groupby(["group","method"]):
 T=D[(D.group==g)&(D.method==method)].sort_values("i")
 for per,Q in [("all",T),("early",T[T.day<"2024-01-01"]),("late",T[T.day>="2024-01-01"])]:
  if per=="early":Q=Q[Q.i+10<days.searchsorted("2024-01-01")]
  Q=Q.sort_values("i");n=len(Q)
  Mx={k:W.pivot(index="day",columns="h",values=k).loc[Q.day,range(1,11)].to_numpy() for k in ["basket","basket_alpha","basket_etf","wide","wide_alpha","wide_etf","cap","selected","corp","fraction"]}
  for rule,h in [("fixed10",np.full(n,10)),("fixed3",np.full(n,3)),("lost",Q.lost_h.to_numpy()),("flip",Q.flip_h.to_numpy())]:
   def get(k):return Mx[k][np.arange(n),h-1]
   net=get("basket");wide=get("wide");a=get("basket_alpha");et=get("basket_etf");base=Mx["basket"][:,9];short=Mx["basket"][:,2];dq=net-base;ds=net-short
   yr=Q.day.str[:4].to_numpy();st=Q.state.to_numpy();rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"exit/{g}/{method}/{per}/{rule}".encode()).digest()[:8],"little"));draws=np.zeros(5000);draw_w=np.zeros(5000)
   for y in np.unique(yr):
    for label in np.unique(st):
     ix=np.flatnonzero((yr==y)&(st==label))
     if not len(ix):continue
     z=rng.random((5000,len(ix))).argsort(axis=1);hs=h[ix][z]-1
     draws+=Mx["basket"][ix[None,:],hs].sum(axis=1)/n;draw_w+=Mx["wide"][ix[None,:],hs].sum(axis=1)/n
   eq=np.r_[1,np.cumprod(1+net)];trim=lambda v:float(np.sort(v)[:-3].mean())
   row=dict(group=g,method=method,period=per,rule=rule,n=n,avg_h=float(h.mean()),median_h=float(np.median(h)),basket=float(net.mean()),wide=float(wide.mean()),basket_alpha=float(a.mean()),basket_etf=float(et.mean()),diff10=float(dq.mean()),trim10=trim(dq),diff3=float(ds.mean()),trim3=trim(ds),trim_etf=trim(et),trim_alpha=trim(a),wide_alpha=float(get("wide_alpha").mean()),wide_etf=float(get("wide_etf").mean()),permuted=float(draws.mean()),pct=float((draws<net.mean()-1e-12).mean()+.5*(abs(draws-net.mean())<=1e-12).mean()),wide_permuted=float(draw_w.mean()),wide_pct=float((draw_w<wide.mean()-1e-12).mean()+.5*(abs(draw_w-wide.mean())<=1e-12).mean()),seat_cap=float(get("cap").sum()/max(1,get("selected").sum())),complete_cap=int(((get("cap")==10)&(get("selected")==10)).sum()),corp=int(get("corp").sum()),exposure_days=float((h*get("fraction")).sum()),compound=float(eq[-1]-1),dd=float((eq/np.maximum.accumulate(eq)-1).min()))
   summary.append(row)
   if per=="all":
    for k,z in enumerate(Q.itertuples()):chosen.append(dict(group=g,method=method,day=z.day,state=z.state,rule=rule,h=int(h[k]),basket=net[k],wide=wide[k],alpha=a[k],etf=et[k]))
Z=pd.DataFrame(summary);Z.to_csv(O/"exit_summary.csv",index=False);pd.DataFrame(chosen).to_csv(O/"exit_chosen.csv",index=False)
Agg=Z.groupby(["method","period","rule"],as_index=False).agg(n=("n","mean"),avg_h=("avg_h","mean"),basket=("basket","mean"),wide=("wide","mean"),basket_alpha=("basket_alpha","mean"),basket_etf=("basket_etf","mean"),diff10=("diff10","mean"),trim10=("trim10","mean"),diff3=("diff3","mean"),trim3=("trim3","mean"),trim_etf=("trim_etf","mean"),pct=("pct","mean"),wide_pct=("wide_pct","mean"),seat_cap=("seat_cap","mean"),dd=("dd","mean"),positive=("basket",lambda v:int((v>0).sum())))
Agg.to_csv(O/"exit_aggregate.csv",index=False);print(Agg.to_string(index=False,float_format=lambda x:f"{100*x:.3f}"),flush=True)
gate={}
for (method,rule),W in Z[Z.period.isin(["early","late"]) & Z.rule.isin(["lost","flip"])].groupby(["method","rule"]):
 passed=[]
 for g,Q in W.groupby("group"):
  if ((Q.n>=10)&(Q.basket>0)&(Q.trim10>0)&(Q.trim3>0)&(Q.trim_etf>0)&(Q.basket>Q.permuted)&(Q.seat_cap>=.8)).all():passed.append(g)
 gate[f"{method}/{rule}"]=passed
(O/"exit_result.json").write_text(json.dumps(dict(entries=len(E),paths=len(P),previous_fixed10_exact=len(E),max_delta=maxdelta,wide_max_delta=wide_delta,gate=gate),indent=2),encoding="utf8");print(gate,flush=True)
