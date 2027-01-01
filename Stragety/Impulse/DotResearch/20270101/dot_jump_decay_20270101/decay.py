from pathlib import Path
from types import SimpleNamespace
from collections import defaultdict
from decimal import Decimal,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from math import isclose
import sys,ast,math,json,statistics
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");SRC=ROOT.parent.parent/"Stragety/Impulse"
OUT=ROOT/"dot_jump_execution_20270101"
# Read only explicit offline functions, to avoid loading unrelated research dependencies or broker modules.
def pure(file,names):
    source=(SRC/file).read_text(encoding="utf-8-sig")
    tree=ast.parse(source)
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes}==set(names)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(SRC/file),"exec"),globals())
pure("paper_clock289.py",["check","finite"])
pure("paper_review296.py",["same","quotes","ceiling","cost","allocation","settle","issue"])
pure("review_native302.py",["cent_reserves"])
rawissue=(SRC/"paper_review296.py").read_text(encoding="utf-8-sig")
inode=next(n for n in ast.parse(rawissue).body if isinstance(n,ast.FunctionDef) and n.name=="issue")
isrc=ast.get_source_segment(rawissue,inode)
ilines=isrc.splitlines()
matching=[i for i,l in enumerate(ilines) if 'check(not q["outside"]' in l]
assert len(matching)==1
k=matching[0]; indent=ilines[k][:-len(ilines[k].lstrip())]
ilines[k:k+1]=[indent+'if q["outside"]:',indent+'    invalid_quotes.append(dict(runid=active_runid,day=s["day"],code=code,minute=minute,side=side))',indent+'    continue']
exec(compile("\n".join(ilines),"review_issue_missing_quote","exec"),globals())

pure("single_exit306.py",["quote","liquidate","mark"])
pure("paired_pool307.py",["purchase"])
# V307 original allocation distributes all cash among specified names; when fewer than 5 filter seats, 
# preserve planned empty slots by capping buying room to full-account equal slots at all hold sessions.
original_allocation=allocation
def allocation(s,account,data,names,reserve_fn=None):
    result=original_allocation(s,account,data,names,reserve_fn)
    if len(s["targets"])==5:return result
    nav=account["cash"]+sum(account["pos"].get(c,0)*data[c]["close"] for c in s["targets"])
    return {c:min(v,nav/5) for c,v in result.items()}
# Also allow fewer targets without changing the rest of V307 purchase source.
p=(SRC/"paired_pool307.py").read_text(encoding="utf-8-sig")
node=next(n for n in ast.parse(p).body if isinstance(n,ast.FunctionDef) and n.name=="purchase")
src=ast.get_source_segment(p,node);assert 'len(set(s["targets"])) == 5' in src
exec(compile(src.replace('len(set(s["targets"])) == 5','1 <= len(set(s["targets"])) <= 5'),"purchase_partial_slots","exec"),globals())
sourcehash={f:sha256((SRC/f).read_bytes()).hexdigest() for f in ("paper_clock289.py","paper_review296.py","review_native302.py","single_exit306.py","paired_pool307.py","listing_core.py")}

p=(ROOT/"dot_dynamic_pool_20270101/screen.py").read_text(encoding="utf-8")
prefix=p.split("# broad 2020 profile")[0]
prefix=prefix.replace("return dict(adj=adj,prevraw=", "return dict(open_adj=scale*o[:,0],tenraw=ten,adj=adj,prevraw=")
prefix=prefix.replace('keys=["adj"','keys=["open_adj","tenraw","ten_adj","adj"')
exec(compile(prefix,"decay_reader","exec"))
OUT=ROOT/"dot_jump_decay_20270101"
pr=pd.read_csv(ROOT/"dot_jump_execution_20270101/plans.csv",dtype={"picks":str})
schedule=pr[(pr.group=="original")&(pr.variant=="top")].sort_values("start")
primary={days.get_loc(r.start):days.get_loc(r.formed) for r in schedule.itertuples()}
assert len(primary)==36
states=ns["states"];candidate=[]
for d,rr in states.iterrows():
    if rr.raw_jump and not rr.raw_dip and d>=pd.Timestamp("2021-02-01"):
        i=days.get_loc(d)
        if i+15>=len(days) or any(abs(i-x)<=3 for x in set(primary)|set(candidate)):continue
        candidate.append(i)
month=days.to_period("M");starts=np.flatnonzero(np.r_[True,month[1:]!=month[:-1]])
events=sorted([(i,m,"main") for i,m in primary.items()]+[(i,int(starts[starts<=i][-1]),"supplemental") for i in candidate])
assert len(candidate)==13 and len(events)==49
plans=[];need_events=defaultdict(set);diagnostic=[];decisionrows=[];unavailable=[]
def planrow(group,variant,i,m,sample,codes,selected,n):
    names=[codes[j] for j in selected]; assert len(names)==5
    rr=dict(group=group,variant=variant,rep=-1,scope="core",start=str(days[i].date()),formed=str(days[m].date()),eligible=n,picks=" ".join(names),sample=sample)
    def path(x):
        return np.array([x["buy_adj"][i],x["adj"][i],x["open_adj"][i+1],x["adj"][i+1],x["open_adj"][i+2],x["adj"][i+2],x["open_adj"][i+3],x["sell_adj"][i+3]],float)
    px=np.stack([path(D[c]) for c in names]);ep=path(ETF)
    wealth=px/px[:,[0]];ew=ep/ep[0];d=np.diff(wealth,axis=1).mean(axis=0);de=np.diff(ew)
    assert abs(d.sum()-(wealth[:,-1]-1).mean())<1e-12
    labels=["entry_to_close1","overnight12","day2","overnight23","day3","overnight34","exit_morning4"]
    for k,label in enumerate(labels):
        diagnostic.append(dict(group=group,variant=variant,start=rr["start"],sample=sample,segment=label,stock=float(d[k]),etf=float(de[k]),excess=float(d[k]-de[k])))
    decisions={}
    for j in range(2):
        ret=np.array([D[c]["adj"][i+j]/D[c]["ten_adj"][i]-1 for c in names]);et=ETF["adj"][i+j]/ETF["ten_adj"][i]-1
        rel=ret-et
        flags={"market":et<=0,"rel":float(rel.mean())<0 and int((rel<0).sum())>=3}
        flags["both"]=flags["market"] and flags["rel"]
        for pol,value in flags.items():
            if value and pol not in decisions:decisions[pol]=j+1
        decisionrows.append(dict(group=group,variant=variant,start=rr["start"],sample=sample,decision_day=str(days[i+j].date()),decision_after=j+1,market_ret=et,relative_mean=rel.mean(),laggers=int((rel<0).sum()),**flags))
    for pol in ("market","rel","both"):rr[pol]=decisions.get(pol,3)
    if variant=="top" or group in ("original","external","all"):
        plans.append(rr)
        for c in names:need_events[c].add(i)
for group,codes in groups.items():
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    liq=mat("liq");prev=mat("prevraw");trades=mat("trade20");m120=mat("m120");m240=mat("m240");downs=mat("downs");blocks=mat("blocks")
    qual=mat("qual");older=mat("scoreold")
    good=(liq>=1e8)&(prev>3)&(prev<90)&(trades>=18)&np.isfinite(m240)&np.isfinite(m120)&(downs>0)&np.isfinite(blocks).all(axis=2)
    for i,m,sample in events:
        idx=np.flatnonzero(good[m]&qual[i]&np.isfinite(older[i]))
        order=sorted(idx,key=lambda k:(-older[i,k],codes[k]));assert len(order)>=5,(group,days[i],len(order))
        if sample=="main":
            row=pr[(pr.group==group)&(pr.variant=="top")&(pr.start==str(days[i].date()))].iloc[0]
            assert row.picks.split()==[codes[k] for k in order[:5]]
        for variant,k in [("top",0),("next",5),("rank11_15",10),("rank16_20",15)]:
            if len(order[k:k+5])<5:
                unavailable.append(dict(group=group,variant=variant,start=str(days[i].date()),sample=sample,eligible=len(order),reason="fewer_than_five_in_rank_band"))
                continue
            planrow(group,variant,i,m,sample,codes,order[k:k+5],len(order))
        bins=np.array_split(sorted(idx,key=lambda k:(-liq[i,k],codes[k])),5);top=set(order[:5]);chosen=[]
        for j,bin in enumerate(bins):
            count=len(top.intersection(bin))
            pool=[k for k in bin if k not in top]
            if len(pool)<count:pool=list(bin)
            sh=sorted(pool,key=lambda k:sha256(f"20270101/{group}/{days[i].date()}/{j}/{codes[k]}".encode()).digest())
            chosen.extend(sh[:count])
        assert len(set(chosen))==5
        planrow(group,"matched_random",i,m,sample,codes,chosen,len(order))
pd.DataFrame(plans).to_csv(OUT/"plans.csv",index=False)
pd.DataFrame(diagnostic).to_csv(OUT/"price_decay.csv",index=False)
pd.DataFrame(decisionrows).to_csv(OUT/"decisions.csv",index=False)
pd.DataFrame(unavailable).to_csv(OUT/"unavailable.csv",index=False)
print("plans",len(plans),"unique",len(need_events),"supplemental",len(candidate),flush=True)
# Load a second independent raw stream only for selected stock/date intervals.
foldersmap={c:ROOT/path for group,path,n in folders for c in groups[group]}
actionsmap={}
for group,path,n in folders:
    f=ROOT/path; x=pd.read_csv(f/"actions.csv",dtype={"code":str,"date":str,"payment":str})
    for c,z in x.groupby("code"):actionsmap[c]={days.get_loc(r.date):(float(r.cash),float(r.split),r.payment) for r in z.itertuples()}
rawcache={}
for no,(c,evs) in enumerate(sorted(need_events.items())):
    f=foldersmap[c]
    t=ns["pq"].ParquetFile(f/(c+".pq")).read(columns=["timestamp","open","high","low","close","volume","turnover"])
    assert pd.DatetimeIndex(t["timestamp"].to_numpy()).equals(ns["expected"])
    z=np.stack([t[k].to_numpy().reshape(-1,241) for k in ["open","high","low","close","volume","turnover"]],axis=2)
    z[:,:,:4]=z[:,:,:4].round(2)
    close=z[:,-1,3]; action=actionsmap.get(c,{})
    cash=np.zeros(len(days));split=np.ones(len(days))
    for k,(d,s,pay) in action.items():cash[k]=d;split[k]=s
    ref=(np.r_[close[0],close[:-1]]-cash)/split
    if c=="000728":ref[days.get_loc("2020-10-22")]=9.36
    if c=="600179":ref[days.get_loc("2020-12-07")]=5.09
    assert np.allclose(z[:,30,3],D[c]["tenraw"],rtol=0,atol=1e-9)
    for i in evs:
        last=min(i+15,len(days)-1)
        rawcache[c,i]=(z[i:last+1].copy(),ref[i:last+1].copy(),{k-i:v for k,v in action.items() if i<=k<=last})
    if (no+1)%100==0:print("fixtures",no+1,flush=True)
# discard price features
del D
listingdates={("600570","2022-08-18"):(30,"2022-08-19"),("002881","2022-06-10"):(30,"2022-06-10"),("002030","2021-05-19"):(60,"2021-05-19"),("000538","2022-05-05"):(40,"2022-05-05"),("002179","2022-06-13"):(40,"2022-06-13"),("603288","2022-04-29"):(10,"2022-05-05"),("603501","2022-07-28"):(35,"2022-07-29")}
# preserve snapshots, cash, integer shares, and minute marks across each day. Unknown listing remains locked.
trade_rows=[];daily=[];results=[];issues=[];orders=[];invalid_quotes=[];active_runid="";checkcount=0
def run(plan,pressure,hold):
    global checkcount,active_runid
    i=days.get_loc(plan["start"]);names=plan["picks"].split();index={c:k for k,c in enumerate(names)}
    variant=plan["variant"];group=plan["group"];rep=plan["rep"];runid=f"{group}/{variant}/{rep}/{plan['start']}/{pressure}/{hold}"
    active_runid=runid
    if not names:
        return dict(**plan,pressure=pressure,hold=hold,runid=runid,ret=0.,ret_mark=0.,settled=True,end=str(days[i+hold].date()),firstseats=0,endseats=0,fees=0.,fill_count=0,order_count=0,dd=0.,cash=50000.,due=0.,unsold=0,invested=0.,corp=0,checks=0)
    fx=[rawcache[c,i] for c in names];n=len(fx[0][0]);localdays=days[i:i+n];dates=localdays.strftime("%Y-%m-%d").tolist()
    bars=np.stack([x[0] for x in fx],axis=2).transpose(0,1,2,3) # day,minute,stock,field
    ref=np.stack([x[1] for x in fx],axis=1);assert bars.shape==(n,241,len(names),6)
    if pressure=="half":bars[:,:,:,4:6]*=.5
    m=SimpleNamespace(bars=bars,reference=ref,close=bars[:,-1,:,3],sell_tax=np.where(localdays<"2023-08-28",.001,.0005))
    old=dict(cash=50000.,positions={},due={},locks={});curve=[50000.];fees=0.;trcount=0;ocount=0;firstseats=0;endseats=0;invested=0.;corp=0;checks=0
    for j,day in enumerate(dates):
        # Independent opening balances, reserve newly assigned shares until verified listing date.
        pos=old["positions"].copy();cash=old["cash"];due=old["due"].copy()
        locks={c:v for c,v in old["locks"].items() if v[0]>day}
        action_records={}
        for c,before in list(pos.items()):
            flow,factor,pay=fx[index[c]][2].get(j,(0.,1.,None))
            if not flow and factor==1:continue
            corp+=1;extra=0;first=day
            if factor!=1:
                k=(c,day);notice=listingdates.get(k)
                extra=int(math.floor(before*(factor-1)+1e-6))
                if notice is None or abs(extra-before*(factor-1))>1e-5 or abs(factor-1-notice[0]/100)>1e-8:
                    first="9999-12-31";issues.append(dict(runid=runid,day=day,code=c,reason="listing_unverified",factor=factor,qty=before,extra=extra))
                else:first=notice[1]
                pos[c]+=extra
                if extra and first>day:locks[c]=[first,extra]
            ent=before*flow
            if ent:
                if pay is None or not isinstance(pay,str) or len(pay)!=10 or pay<day:
                    pay="9999-12-31";issues.append(dict(runid=runid,day=day,code=c,reason="payment_unverified",factor=factor,qty=before,extra=extra))
                due[pay]=due.get(pay,0.)+ent
            action_records[c]=[before,float(ref[j,index[c]]),extra,first,ent,pay or day]
        for pay in list(due):
            if pay<=day:cash+=due.pop(pay)
        free={c:qty-locks.get(c,["",0])[1] for c,qty in pos.items()}
        targets=names if j<hold else []
        s=dict(day=day.replace("-",""),mode="jump" if targets else "cash",targets=targets,opening=pos.copy(),initial=cash,due=due,locks=locks,actions=action_records,refill=False,exposure=1.)
        a=dict(pos=pos.copy(),cash=cash,free=free.copy(),orders={},budget=None,exhausted=[])
        # Exact reviewed V307 buy and V306 sell functions, no order connection.
        try:
            state=purchase(m,j,index,s,a) if targets else liquidate(m,j,index,s,a)
        except ValueError as ex:
            # A genuine invalid archived quote/price conflict is not silently skipped.
            issues.append(dict(runid=runid,day=day,code="",reason="execution_validation:"+str(ex),factor=1,qty=0,extra=0))
            raise
        # Independently reconcile each fill against raw bar, prior quote, fees and T+1 opening inventory.
        csh=cash;held=pos.copy();sellfree=free.copy();deals=defaultdict(list)
        for key,o in state["orders"].items():
            assert o["filled"]==sum(v[0] for v in o["deals"].values())==o["final"] and o["closed"] is not None
            assert o["start"]<=o["closed"]-2<=o["start"]+10
            c=o["code"];k=index[c];side=o["side"];t=o["start"];prev=bars[j,t-2,k]
            assert prev[4]>0 and o["qty"]<=int(prev[4]*.01)
            limit=math.floor(min(prev[3]*101,ref[j,k]*109.5)+1e-8)/100 if side==1 else math.ceil(max(prev[3]*99,ref[j,k]*90.5)-1e-8)/100
            assert abs(limit-o["limit"])<1e-8
            assert o["qty"]%100==0 or side==-1
            gross=0.;sumfee=0.;left=o["qty"]
            for label,vals in sorted(o["deals"].items(),key=lambda z:int(z[0])):
                t1=int(label);qty,px,fee=vals;bb=bars[j,t1,k]
                assert t<=t1<=t+10 and 0<qty<=left and qty<=int(bb[4]*.01)
                assert qty%100==0 or qty==left and side==-1
                assert bb[4]>0 and bb[2]-.011<=bb[5]/bb[4]<=bb[1]+.011
                assert not(bb[1]==bb[2] and abs(bb[3]/ref[j,k]-1)>.045)
                assert abs(px-bb[1 if side==1 else 2])<1e-8 and side*(px-limit)<=1e-8
                gross+=qty*px;expected=max(5.,gross*.0003)+gross*(.00152+(m.sell_tax[j] if side==-1 else 0))
                assert abs(expected-sumfee-fee)<1e-7
                sumfee+=fee;left-=qty;deals[t1].append((c,side,qty,px,fee))
                trade_rows.append(dict(runid=runid,day=day,code=c,side=side,submit=t,minute=t1,qty=qty,px=px,fee=fee,prior_cap=int(prev[4]*.01),actual_cap=int(bb[4]*.01),limit=limit))
                checks+=1
            assert abs(gross-o["gross"])<1e-7 and abs(sumfee-o["fees"])<1e-7
            fees+=sumfee;trcount+=len(o["deals"]);ocount+=1
            orders.append(dict(runid=runid,day=day,code=c,side=side,submit=t,qty=o["qty"],filled=o["filled"],limit=limit,fee=sumfee,closed=o["closed"]))
        # Minute mark based on chronological fills, not daily close-only. Fees and claims included.
        for tick in range(241):
            for c,side,qty,px,fee in deals.get(tick,[]):
                if side==-1:
                    sellfree[c]-=qty;assert sellfree[c]>=0
                held[c]=held.get(c,0)+side*qty
                csh-=side*qty*px+fee;assert csh>=-1e-5 and held[c]>=0
                if not held[c]:del held[c]
            nav=csh+sum(due.values())+sum(q*bars[j,tick,index[c],3] for c,q in held.items())
            curve.append(float(nav))
        assert held==state["positions"] and abs(csh-state["cash"])<1e-6
        actual_free={c:n for c,n in state["free"].items() if n}
        assert {c:q for c,q in sellfree.items() if q}==actual_free
        assert abs(curve[-1]-(state["cash"]+sum(state["due"].values())+sum(q*m.close[j,index[c]] for c,q in state["positions"].items())))<1e-7
        if j==0:firstseats=len(held);invested=sum(q*m.close[j,index[c]] for c,q in held.items())/50000
        if j==hold-1:endseats=len(held)
        daily.append(dict(runid=runid,day=day,phase="hold" if targets else "exit",cash=state["cash"],nav=curve[-1],due=sum(due.values()),positions=" ".join(c+"="+str(q) for c,q in sorted(held.items())),locks=" ".join(c+"="+str(v[1]) for c,v in locks.items()),actions=json.dumps(action_records,sort_keys=True),checks=checks))
        # Serialize/reload exact daily checkpoint, verify state equality before next session.
        old=dict(cash=state["cash"],positions=state["positions"],due=state["due"],locks=state["locks"])
        restored=json.loads(json.dumps(old,sort_keys=True,allow_nan=False));assert restored==old;old=restored
        if j>=hold and not old["positions"] and not old["due"] and not old["locks"]:break
    settled=not old["positions"] and not old["due"] and not old["locks"]
    checkcount+=checks
    arr=np.array(curve);dd=float((arr/np.maximum.accumulate(arr)-1).min())
    return dict(**plan,pressure=pressure,hold=hold,runid=runid,ret=(old["cash"]/50000-1) if settled else None,ret_mark=arr[-1]/50000-1,settled=settled,end=day,firstseats=firstseats,endseats=endseats,fees=fees,fill_count=trcount,order_count=ocount,dd=dd,cash=old["cash"],due=sum(old["due"].values()),unsold=sum(old["positions"].values()),invested=invested,corp=corp,checks=checks)

for k,plan in enumerate(plans):
    for pressure in ("strict","half"):
        for hold in (1,2,3):
            results.append(run(plan,pressure,hold))
    if (k+1)%200==0:print("replay",k+1,"/",len(plans),flush=True)
for name,rr in [("rounds",results),("daily",daily),("fills",trade_rows),("orders",orders),("issues",issues),("invalid_quotes",invalid_quotes)]:pd.DataFrame(rr).to_csv(OUT/(name+".csv"),index=False)
result=dict(plans=len(plans),events=len(events),main=len(primary),supplemental=len(candidate),diagnostics=len(diagnostic),unavailable=len(unavailable),rounds=len(results),orders=len(orders),fills=len(trade_rows),days=len(daily),checks=checkcount,unique_stocks=len(need_events),issues=len(issues),invalid_quotes=len(invalid_quotes),invalid_paths=len(set(x["runid"] for x in invalid_quotes)),unsettled=sum(not r["settled"] for r in results),source_hashes=sourcehash)
(OUT/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8");print(result,flush=True)
