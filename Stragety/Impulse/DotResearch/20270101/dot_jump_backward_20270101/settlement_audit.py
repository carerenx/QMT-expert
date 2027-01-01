from pathlib import Path
import sys
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_jump_backward_20270101")
exec(compile((O/"stock_replay.py").read_text(encoding="utf-8-sig").split("# three fixed groups")[0],"frozen_functions","exec"),globals())
initial=pd.read_csv(O/"stock_rounds.csv")
unsettled=initial[~initial.settled].copy()
pays={("600660","2015-04-15"):"2015-04-15",("600036","2017-06-14"):"2017-06-14",("600161","2019-06-14"):"2019-06-14",("600663","2015-06-05"):"2015-06-05",("002646","2016-07-15"):"2016-07-15",("002081","2017-06-14"):"2017-06-14"}
listingdates={("600161","2019-06-14"):(20,"2019-06-17")}
retry=[];gap=[];rawcache={}
for (group,start),sub in unsettled.groupby(["group","start"]):
 f=R/{"original":"v64","E":"v73/E","F":"v73/F"}[group]
 p={k:sub.iloc[0][k] for k in ["group","variant","rep","scope","start","formed","eligible","picks"]};i=idxdates[start];names=p["picks"].split()
 data={}
 for c in names:
  z,ref,actions,valid,*_=raw_data(c,f);last=min(i+15,len(days)-1)
  bad=np.flatnonzero(~valid[i:last+1])
  if len(bad):
   j=i+bad[0];gap.append(dict(group=group,start=start,code=c,first_invalid=str(days[j].date()),finite_labels=int(np.isfinite(z[j]).all(axis=1).sum()),ref=float(ref[j]),close=float(z[j,-1,3]),volume=float(np.nansum(z[j,:,4]))))
   last=min(last,j-1)
  data[c]=(z[i:last+1].copy(),ref[i:last+1].copy(),{k-i:v for k,v in actions.items() if i<=k<=last})
 L=min([len(v[0]) for v in data.values()] or [16])
 for basis in ["gross","tax_reserved"]:
  for c,(z,ref,acts) in data.items():
   a={}
   for k,(cash,split,pay) in acts.items():
    key=(c,str(days[i+k].date()));pay=pays.get(key,pay)
    if basis=="tax_reserved" and key in pays:
     cash=max(0.,cash*.8-.2*max(0.,split-1)) # conservative short-term cash/bonus tax reservation
    a[k]=(cash,split,pay)
   rawcache[c,i]=(z[:L],ref[:L],{k:v for k,v in a.items() if k<L})
  for pressure in sub.pressure:
   if L==0:
    retry.append(dict(**p,pressure=pressure,basis=basis,settled=False,reason="no verified first day"));continue
   try:
    rr=run(p,pressure,3);rr["basis"]=basis;rr["available_days"]=L;retry.append(rr)
   except (AssertionError,ValueError,KeyError) as e:
    retry.append(dict(**p,pressure=pressure,basis=basis,settled=False,reason=str(e)))
print("retried",len(retry),"settled",sum(x["settled"] for x in retry),flush=True)
for name,rr in [("amended_rounds",retry),("amended_gaps",gap),("amended_daily",daily),("amended_fills",trade_rows),("amended_orders",orders),("amended_issues",issues),("amended_invalid_quotes",invalid_quotes)]:pd.DataFrame(rr).to_csv(O/(name+".csv"),index=False)
print(pd.DataFrame(retry)[["group","start","pressure","basis","settled","ret","ret_mark","unsold","due"]].to_string(index=False))
