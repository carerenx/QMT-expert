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
rescued_runids=set()
active_plan=None
def allocation(s,account,data,names,reserve_fn=None):
    old=original_allocation(s,account,data,names,reserve_fn)
    if active_plan is None or active_plan["variant"]!="zero_rescue" or s["day"]!=active_plan["start"].replace("-","") or s["refill"] or s["opening"] or len(names)!=5:return old
    if any(data[c]["volume"]<=0 or data[c]["outside"] for c in names):return old
    nav=account["cash"];available=nav*s["exposure"]
    assert s["exposure"]==.5
    actual={c:cost(100*ceiling(data[c],1)) for c in names}
    floors={c:math.ceil(actual[c]*102+1e-6)/100 for c in names}
    if not all(old[c]+1e-8<actual[c] for c in names) or sum(floors.values())<=available+1e-8:return old
    from itertools import combinations
    priority=[c for c in active_plan["priority"].split() if c in names]
    assert len(priority)==5
    feasible=[c for c in priority if floors[c]<=nav*.25+1e-8]
    chosen=None
    for k in range(len(feasible),0,-1):
        options=[x for x in combinations(feasible,k) if sum(floors[c] for c in x)<=available+1e-8]
        if options:chosen=options[0];break
    if not chosen:return old
    ans=dict.fromkeys(names,0.);ans.update({c:floors[c] for c in chosen})
    assert sum(ans.values())<=available+1e-6 and max(ans.values())<=nav*.25+1e-6
    rescued_runids.add(active_runid)
    return ans
# Also allow fewer targets without changing the rest of V307 purchase source.
p=(SRC/"paired_pool307.py").read_text(encoding="utf-8-sig")
node=next(n for n in ast.parse(p).body if isinstance(n,ast.FunctionDef) and n.name=="purchase")
src=ast.get_source_segment(p,node);assert 'len(set(s["targets"])) == 5' in src
exec(compile(src.replace('len(set(s["targets"])) == 5','1 <= len(set(s["targets"])) <= 5'),"purchase_partial_slots","exec"),globals())
sourcehash={f:sha256((SRC/f).read_bytes()).hexdigest() for f in ("paper_clock289.py","paper_review296.py","review_native302.py","single_exit306.py","paired_pool307.py","listing_core.py")}
from pathlib import Path
import sys,pandas as pd,numpy as np,json,hashlib,math
from collections import defaultdict
ROOT=Path(r'C:\01MyProject\QMT-expert\output\impulse');OUT=ROOT/'dot_pulse_intraday_overnight_verified_actions_20270102';sys.path.insert(0,str(ROOT/'lib'));import pyarrow.parquet as pq
days=pd.DatetimeIndex(pd.read_csv(ROOT/'v64/data/calendar.csv',parse_dates=['date']).date);expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit='m');ns=dict(pq=pq,expected=expected)
folders=[('original','v64/data',105),('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)]
r=pd.read_csv(ROOT/'v306/rounds.csv',dtype={'start':str,'expected':str});events=r[(r['mode']=='dip')&(r.qualified==1)].sort_values('start');assert len(events)==19
pairs=pd.read_csv(ROOT/'v308/pairs.csv',dtype={'start':str});assert set(events.start)==set(pairs.start);confirm_map=dict(zip(pairs.start,pairs.confirmed));native=pd.read_csv(ROOT/'v306/stocks.csv',dtype={'start':str,'code':str});native=native[(native['mode']=='dip')&(native.qualified==1)]
jday=[days.get_loc(v) for v in events.start];assert all(days[j+12].strftime('%Y%m%d')==v.expected for j,v in zip(jday,events.itertuples()))
def read(c,f,acts):
 t=pq.ParquetFile(f/(c+'.pq')).read(columns=['timestamp','open','close','volume','turnover']);assert pd.DatetimeIndex(t['timestamp'].to_numpy()).equals(expected)
 pp,v,amt=[t[k].to_numpy().reshape(-1,241) for k in ['close','volume','turnover']]
 if c!='510300':pp=pp.round(2)
 assert np.isfinite(pp).all() and (pp>0).all() and (v>=0).all() and (amt>=0).all()
 close=pp[:,-1];cash=np.zeros(len(days));split=np.ones(len(days))
 for z in acts[acts.code==c].itertuples():
  i=days.get_loc(z.date);cash[i]=z.cash;split[i]=z.split
 ref=(np.r_[close[0],close[:-1]]-cash)/split
 for k,dd,vv in [('000728','2020-10-22',9.36),('600179','2020-12-07',5.09)]:
  if c==k:ref[days.get_loc(dd)]=vv
 R=np.log(close/ref);opening=t['open'].to_numpy().reshape(-1,241)[:,0];opening=opening.round(2) if c!='510300' else opening;assert np.isfinite(opening).all() and (opening>0).all();night=np.log(opening/ref);dayret=np.log(close/opening);assert np.max(abs(R-night-dayret))<1e-10
 return dict(log=R,tenraw=pp[:,30],valid=(pd.Series(amt.sum(axis=1)).rolling(20).median().shift(1).to_numpy()>=1e8)&(pp[:,30]>3)&(pp[:,30]<90)&(v[:,30]>0)&(np.abs(pp[:,30]/ref-1)<.093),vol=pd.Series(R).rolling(20).std().shift(1).to_numpy(),ten_adj=np.cumprod(close/ref)/close*pp[:,30],adj=np.cumprod(close/ref),ref=ref,intraday=pd.Series(dayret).rolling(20).std().shift(1).to_numpy(),overnight=pd.Series(night).rolling(20).std().shift(1).to_numpy())
f=ROOT/'v64/data';E=read('510300',f,pd.read_csv(f/'actions.csv',dtype={'code':str}));M=E['log'];groups={};D={};plans=[];need_events=defaultdict(set)
for g,path,n in folders:
 f=ROOT/path;au=pd.read_csv(f/'audit.csv',dtype={'code':str});codes=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(codes)==n and not set(codes)&set(D);groups[g]=codes;acts=pd.read_csv(f/'actions.csv',dtype={'code':str})
 data=[]
 for k,c in enumerate(codes):
  a=read(c,f,acts);D[c]={'tenraw':a['tenraw']};v=[]
  for j in jday:
   y=a['log'][j-60:j];m=M[j-60:j];assert len(y)==60
   cv=float(np.cov(y,m,ddof=0)[0,1]);var=float(np.var(m));vy=float(np.var(y));bt=cv/max(var,1e-12);sy=cv/max(np.sqrt(var),1e-12);iv=np.sqrt(max(vy-sy**2,0));frac=max(sy,0)**2/max(vy,1e-12)
   z0=a['log'][j-20:j];dn=float(np.mean(np.minimum(z0,0.)**2));up=float(np.mean(np.maximum(z0,0.)**2));share=dn/max(dn+up,1e-12);v.append((a['valid'][j],a['vol'][j],a['tenraw'][j],a['ref'][j],dn,up,a['intraday'][j],a['overnight'][j]))
  data.append(v)
  if (k+1)%100==0:print('features',g,k+1,flush=True)
 a=np.array(data).transpose(1,0,2)
 for n0,j in enumerate(jday):
  z=a[n0];ix=np.flatnonzero((z[:,0]>0)&np.isfinite(z[:,1:]).all(axis=1));assert len(ix)>=10
  order=np.array(sorted(ix,key=lambda k:(-z[k,1],codes[k])))
  ds=days[j].strftime('%Y%m%d');confirm=bool(confirm_map[ds]);calc=E['adj'][j+2]/E['ten_adj'][j]-1>1e-12;assert confirm==calc
  base=order[:5]
  if g=='original':
   act=sorted(native[native.start==ds].code.unique());assert len(act)==5
   if set(act)!=set(codes[k] for k in base):
    base=np.array([codes.index(c) for c in act]);assert np.all(z[base,0]>0)
  # Preserve original target set; rank within that set by known high-volatility score for 3/4 seats.
  ordered=sorted(base,key=lambda k:(-z[k,1],codes[k]))
  intraday=np.array(sorted(ix,key=lambda k:(-z[k,6],codes[k]))[:5]);overnight=np.array(sorted(ix,key=lambda k:(-z[k,7],codes[k]))[:5])
  for capital in [30000,50000]:
   for variant,ii in [('base',base),('intraday',intraday),('overnight',overnight)]:
    names=[codes[k] for k in ii]
    plans.append(dict(group=g,variant=variant,rep=-1,scope='core',capital=capital,start=str(days[j].date()),formed=str(days[j].date()),eligible=len(ix),picks=' '.join(names),confirmed=confirm,planned_seats=len(names),priority=' '.join(codes[k] for k in ordered),mean_price=float(np.mean(z[ii,2])),mean_daily_vol=float(np.mean(z[ii,1])),mean_intra_vol=float(np.mean(z[ii,6])),mean_overnight_vol=float(np.mean(z[ii,7])),changed=5-len(set(ii)&set(base))))
    for c in names:need_events[c].add(j)
 print('group planned',g,len(codes),flush=True)
assert len(D)==972
pframe=pd.DataFrame(plans);pframe.to_csv(OUT/"plans.csv",index=False)
print("PLANS",len(plans),"unique chosen",len(need_events),flush=True)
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
        last=min(i+22,len(days)-1)
        rawcache[c,i]=(z[i:last+1].copy(),ref[i:last+1].copy(),{k-i:v for k,v in action.items() if i<=k<=last})
    if (no+1)%100==0:print("fixtures",no+1,flush=True)
# discard price features
del D
listingdates={('603179','2022-04-26'):(30,'2022-04-27'),('600850','2026-06-26'):(20,'2026-06-26'),("600570","2022-08-18"):(30,"2022-08-19"),("002881","2022-06-10"):(30,"2022-06-10"),("002030","2021-05-19"):(60,"2021-05-19"),("000538","2022-05-05"):(40,"2022-05-05"),("002179","2022-06-13"):(40,"2022-06-13"),("603288","2022-04-29"):(10,"2022-05-05"),("603501","2022-07-28"):(35,"2022-07-29")}
# preserve snapshots, cash, integer shares, and minute marks across each day. Unknown listing remains locked.
trade_rows=[];daily=[];results=[];issues=[];orders=[];invalid_quotes=[];active_runid="";checkcount=0
def run(plan,pressure,hold):
    global checkcount,active_runid,active_plan
    capital=float(plan["capital"])
    i=days.get_loc(plan["start"]);names=plan["picks"].split();index={c:k for k,c in enumerate(names)}
    variant=plan["variant"];group=plan["group"];rep=plan["rep"];runid=f"{int(capital)}/{group}/{variant}/{rep}/{plan['start']}/{pressure}/{hold}"
    active_runid=runid;active_plan=plan
    if not names:
        return dict(**plan,pressure=pressure,hold=hold,runid=runid,ret=0.,ret_mark=0.,settled=True,end=str(days[i+hold].date()),firstseats=0,endseats=0,fees=0.,fill_count=0,order_count=0,dd=0.,cash=capital,due=0.,unsold=0,invested=0.,corp=0,checks=0)
    fx=[rawcache[c,i] for c in names];n=len(fx[0][0]);localdays=days[i:i+n];dates=localdays.strftime("%Y-%m-%d").tolist()
    bars=np.stack([x[0] for x in fx],axis=2).transpose(0,1,2,3) # day,minute,stock,field
    ref=np.stack([x[1] for x in fx],axis=1);assert bars.shape==(n,241,len(names),6)
    if pressure=="half":bars[:,:,:,4:6]*=.5
    m=SimpleNamespace(bars=bars,reference=ref,close=bars[:,-1,:,3],sell_tax=np.where(localdays<"2023-08-28",.001,.0005))
    old=dict(cash=capital,positions={},due={},locks={});curve=[capital];fees=0.;trcount=0;ocount=0;firstseats=0;endseats=0;invested=0.;corp=0;checks=0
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
            ent=before*flow*.8-(extra*.2 if (c,day)==('600570','2022-08-18') else 0.);assert ent>=-1e-8
            if ent:
                if pay is None or not isinstance(pay,str) or len(pay)!=10 or pay<day:
                    pay="9999-12-31";issues.append(dict(runid=runid,day=day,code=c,reason="payment_unverified",factor=factor,qty=before,extra=extra))
                due[pay]=due.get(pay,0.)+ent
            action_records[c]=[before,float(ref[j,index[c]]),extra,first,ent,pay or day]
        for pay in list(due):
            if pay<=day:cash+=due.pop(pay)
        free={c:qty-locks.get(c,["",0])[1] for c,qty in pos.items()}
        targets=names if j<hold else []
        s=dict(day=day.replace("-",""),mode="dip" if targets else "cash",targets=targets,opening=pos.copy(),initial=cash,due=due,locks=locks,actions=action_records,refill=bool(j==3 and plan["confirmed"]),exposure=1. if j>=3 and plan["confirmed"] else .5)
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
        if j==0:firstseats=len(held);invested=sum(q*m.close[j,index[c]] for c,q in held.items())/capital
        if j==hold-1:endseats=len(held)
        daily.append(dict(runid=runid,day=day,phase="hold" if targets else "exit",cash=state["cash"],nav=curve[-1],due=sum(due.values()),positions=" ".join(c+"="+str(q) for c,q in sorted(held.items())),locks=" ".join(c+"="+str(v[1]) for c,v in locks.items()),actions=json.dumps(action_records,sort_keys=True),checks=checks))
        # Serialize/reload exact daily checkpoint, verify state equality before next session.
        old=dict(cash=state["cash"],positions=state["positions"],due=state["due"],locks=state["locks"])
        restored=json.loads(json.dumps(old,sort_keys=True,allow_nan=False));assert restored==old;old=restored
        if j>=hold and not old["positions"] and not old["due"] and not old["locks"]:break
    settled=not old["positions"] and not old["due"] and not old["locks"]
    checkcount+=checks
    arr=np.array(curve);dd=float((arr/np.maximum.accumulate(arr)-1).min())
    return dict(**plan,pressure=pressure,hold=hold,runid=runid,ret=(old["cash"]/capital-1) if settled else None,ret_mark=arr[-1]/capital-1,settled=settled,end=day,firstseats=firstseats,endseats=endseats,fees=fees,fill_count=trcount,order_count=ocount,dd=dd,cash=old["cash"],due=sum(old["due"].values()),unsold=sum(old["positions"].values()),invested=invested,corp=corp,checks=checks,rescue_used=runid in rescued_runids)
for k,plan in enumerate(plans):
    results.append(run(plan,"strict",12))
    results.append(run(plan,"half",12))
    if (k+1)%100==0:print("replay",k+1,"/",len(plans),flush=True)
for name,rr in [("rounds",results),("daily",daily),("fills",trade_rows),("orders",orders),("issues",issues),("invalid_quotes",invalid_quotes)]:pd.DataFrame(rr).to_csv(OUT/(name+".csv"),index=False)
result=dict(plans=len(plans),rounds=len(results),orders=len(orders),fills=len(trade_rows),days=len(daily),checks=checkcount,unique_stocks=len(need_events),issues=len(issues),invalid_quotes=len(invalid_quotes),invalid_paths=len(set(x["runid"] for x in invalid_quotes)),unsettled=sum(not r["settled"] for r in results),source_hashes=sourcehash)
(OUT/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8");print(result,flush=True)
