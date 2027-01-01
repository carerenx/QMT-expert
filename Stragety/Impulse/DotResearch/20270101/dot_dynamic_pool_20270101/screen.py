from pathlib import Path
import sys,json,math,statistics,hashlib
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse")
OUT=ROOT/"dot_dynamic_pool_20270101"
base=(ROOT/"dot_regime_redesign_20270101/screen.py").read_text(encoding="utf-8").split("allrows=[];counts=[];ss=[]")[0]
base=base.replace("return dict(qual=qualification,scoreold=",''' 
    downside=roll(np.minimum(np.log(ratios),0)**2,120)**.5
    return dict(adj=adj,prevraw=np.r_[np.nan,close[:-1]],liq=liq,trade20=roll((amt.sum(axis=1)>0).astype(float),20,"sum"),m120=lagret(adj,100,21),m240=lagret(adj,220,21),downs=downside,blocks=np.stack([lagret(adj,20,21+20*k) for k in range(6)],axis=1),qual=qualification,scoreold=''')
ns={};exec(compile(base,"formation_reader","exec"),ns)
days=ns["days"];a,b=ns["a"],ns["b"];ETF=ns["ETF"]
folders=[("original","v64/data",105),("E","v73/E/data",134),("F","v73/F/data",123),("C","v73/C/data",127),("D","v73/D/data",123),("V84","v84/data",257),("peer72","audit72/peer/data",103)]
keys=["adj","prevraw","liq","trade20","m120","m240","downs","blocks","qual","scoreold","vol","buy_adj","sell_adj","buy_raw","buy_cap","sell_cap","corporate"]
D={};groups={};orig={}
for group,path,n in folders:
    folder=ROOT/path;au=pd.read_csv(folder/"audit.csv",dtype={"code":str})
    codes=sorted(c for c in au.loc[au.accepted,"code"] if c!="510300")
    assert len(codes)==n and not set(codes)&set(D)
    acts=ns["acts"](folder);groups[group]=codes
    for j,c in enumerate(codes):
        x=ns["load"](c,folder,acts);D[c]={k:x[k] for k in keys}
        if (j+1)%50==0:print(group,j+1,flush=True)
    print(group,len(codes),"verified",flush=True)
groups["external"]=sorted(set(D)-set(groups["original"]));groups["all"]=sorted(D)
assert len(D)==972 and len(groups["external"])==867
# broad 2020 profile, only coverage diagnostics
ranking=pd.read_csv(ROOT/"v84/ranking.csv",dtype={"code":str})
ranking["included"]=ranking.code.isin(D)
coverage={}
for label,x in ranking.groupby("included"):
    coverage[str(label)]=dict(n=len(x),median_turnover=float(x.turnover.median()),index300=int(x.index300.sum()),median_cap=float(x.TOTAL_MARKET_CAP.median()))
coverage["included_outside_profile"]=sorted(set(D)-set(ranking.code))
# fixed common schedules
month=days.to_period("M")
starts=np.flatnonzero(np.r_[True,month[1:]!=month[:-1]])
starts=starts[(starts>=days.searchsorted("2021-02-01"))&(starts<=b)]
sched=[(int(i),int(j)) for i,j in zip(starts[:-1],starts[1:])]
states=ns["states"];dip=np.zeros(len(days),bool);jump=dip.copy()
dip[a:b+1]=states.raw_dip.astype(bool);jump[a:b+1]=states.raw_jump.astype(bool)
pulses=[];i=int(starts[0]);last=int(starts[-1])
while i<last:
    mode="dip" if dip[i] else "jump" if jump[i] else None
    if mode:
        j=i+(11 if mode=="dip" else 2)
        if j>=last:break
        pulses.append((i,j,mode));i=j+1
    else:i+=1
variants=["liq","M120","M240","Q"]
rows=[];prows=[];members=[]
for group,codes in groups.items():
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    liq=mat("liq");m120=mat("m120");m240=mat("m240");downs=mat("downs");blocks=mat("blocks")
    prev=mat("prevraw");trades=mat("trade20");qual=mat("qual")
    buy=mat("buy_adj");sell=mat("sell_adj");vol=mat("vol");older=mat("scoreold");raw=mat("buy_raw");bc=mat("buy_cap");sc=mat("sell_cap")
    good=(liq>=1e8)&(prev>3)&(prev<90)&(trades>=18)&np.isfinite(m240)&np.isfinite(m120)&(downs>0)&np.isfinite(blocks).all(axis=2)
    rris=np.log1p(m240)-np.log1p(ETF["m240"][:,None]);risk=rris/downs
    consistency=(blocks>ETF["blocks"][:,None,:]).mean(axis=2)
    previous={v:set() for v in variants};monthly={}
    def rank(idx,values):return sorted(idx,key=lambda k:(-values[k],codes[k]))
    def weights_percentile(idx,values):
        a=pd.Series(values[idx]).rank(method="average",pct=True).to_numpy()
        out=np.full(len(codes),np.nan);out[idx]=a;return out
    def capacity(i,j,ix,total):
        qq=(total/np.maximum(raw[i,ix],.01)/100).astype(int)*100
        return int(((qq>=100)&(bc[i,ix]>=qq)&(sc[j,ix]>=qq)&qual[i,ix]).sum())
    for i,j in sched:
        idx=np.flatnonzero(good[i]);n=len(idx);k=max(5,n//4)
        if n<k:continue
        sQ=(weights_percentile(idx,risk[i])+weights_percentile(idx,consistency[i]))/2
        scores={"liq":liq[i],"M120":m120[i],"M240":m240[i],"Q":sQ}
        rs=sell[j]/buy[i]-1
        bins=np.array_split(rank(idx,liq[i]),5)
        et=float(ETF["sell_adj"][j]/ETF["buy_adj"][i]-1)
        for v,scoresv in scores.items():
            order=rank(idx,scoresv);sel=order[:k];bottom=order[-k:];ss=set(sel);monthly[i,v]=sel
            expected=sum(len(ss.intersection(z))*float(rs[z].mean()) for z in bins if len(z))/k
            gross=float(rs[sel].mean());whole=float(rs[idx].mean())
            turn=1-len(ss&previous[v])/k;previous[v]=ss
            r=dict(group=group,variant=v,start=str(days[i].date()),end=str(days[j].date()),n=n,k=k,gross=gross,net06=gross-.006,net03=gross-.003,whole=whole,matched=expected,bottom=float(rs[bottom].mean()),etf=et,turnover=turn,qualified=int(qual[i,sel].sum()),capacity=capacity(i,j,sel,50000/k))
            rows.append(r)
            members.append(dict(group=group,variant=v,start=r["start"],cutoff=str(days[i-1].date()),members=" ".join(codes[t] for t in sel),eligible=n,seats=k))
    for i,j,mode in pulses:
        monthstart=max(q for q in starts if q<=i)
        idx=np.flatnonzero(good[monthstart]&qual[i])
        score=vol[i] if mode=="dip" else older[i]; idx=[x for x in idx if np.isfinite(score[x])]
        base5=rank(idx,score)[:5]
        rs=sell[j]/buy[i]-1
        grossbase=float(rs[base5].sum()/5); nbase=len(base5)
        for v in variants:
            if (monthstart,v) not in monthly:continue
            sel=rank(set(monthly[monthstart,v])&set(idx),score)[:5]
            gross=float(rs[sel].sum()/5)
            # Full equal tactical budget intentionally no half/add.
            prows.append(dict(group=group,variant=v,start=str(days[i].date()),end=str(days[j].date()),formed=str(days[monthstart].date()),mode=mode,n=len(sel),base_n=nbase,selected=" ".join(codes[t] for t in sel),base=" ".join(codes[t] for t in base5),gross=gross,net06=gross-.006*len(sel)/5,basegross=grossbase,basenet=grossbase-.006*nbase/5,capacity=capacity(i,j,sel,10000)))
    print(group,"monthly",len(sched),"pulse",len(pulses),flush=True)
def summarize(data,kind):
    frame=pd.DataFrame(data);out=[]
    for (group,v),z in frame.groupby(["group","variant"]):
        for p,q in [("full",z),("early",z[z.start<"2024-01-01"]),("late",z[z.start>="2024-01-01"])]:
            q=q.sort_values("start");n=len(q)
            delta=q.gross-q.matched if kind=="monthly" else q.net06-q.basenet
            net=q.net06.to_numpy();curve=np.r_[1,np.cumprod(1+net)];peak=np.maximum.accumulate(curve)
            r=dict(group=group,variant=v,period=p,n=n,gross=float(q.gross.mean()),net06=float(q.net06.mean()),compound=float(curve[-1]-1),dd=float(np.min(curve/peak-1)),delta=float(delta.mean()),trim3=float(np.sort(delta.to_numpy())[:-3].mean()),wins=int((q.net06>0).sum()))
            if kind=="monthly":r.update(net03=float(q.net03.mean()),whole=float(q.whole.mean()),matched=float(q.matched.mean()),bottom=float(q.bottom.mean()),etf=float(q.etf.mean()),turnover=float(q.turnover.mean()),qualified=float(q.qualified.sum()/q.k.sum()),capacity=float(q.capacity.sum()/q.k.sum()),avgk=float(q.k.mean()))
            else:r.update(base=float(q.basenet.mean()),avgk=float(q.n.mean()),avgbase=float(q.base_n.mean()),capacity=float(q.capacity.sum()/q.n.sum()))
            out.append(r)
    return pd.DataFrame(out)
ms=summarize(rows,"monthly");ps=summarize(prows,"pulse")
def gate(s,minn):
    out={}
    for v in variants:
        ok=[]
        for group in groups:
            z=s[(s.group==group)&(s.variant==v)&s.period.isin(["early","late"])]
            if len(z)==2 and ((z.n>=minn)&(z.net06>0)&(z.trim3>0)).all():ok.append(group)
        out[v]=dict(passed=ok,pass_gate="original" in ok and "external" in ok and sum(g in ok for g,_,_ in folders[1:])>=4)
    return out
mg=gate(ms,15);pg=gate(ps,10)
for name,x in [("monthly_rounds",pd.DataFrame(rows)),("pulse_rounds",pd.DataFrame(prows)),("members",pd.DataFrame(members)),("monthly_summary",ms),("pulse_summary",ps)]:x.to_csv(OUT/(name+".csv"),index=False)
result=dict(stocks=len(D),groups={k:len(v) for k,v in groups.items()},monthly_periods=len(sched),pulse_events=len(pulses),monthly_paths=len(rows),pulse_paths=len(prows),monthly_gate=mg,pulse_gate=pg,coverage=coverage)
(OUT/"result.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
print(json.dumps(result,ensure_ascii=True),flush=True)
print(ms[ms.period=="full"].to_string(index=False),flush=True);print(ps[ps.period=="full"].to_string(index=False),flush=True)

