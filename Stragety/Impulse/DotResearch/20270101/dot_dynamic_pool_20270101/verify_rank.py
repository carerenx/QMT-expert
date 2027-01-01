from pathlib import Path
import statistics
import numpy as np
import pandas as pd
import json
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_dynamic_pool_20270101"
prefix=(OUT/"screen.py").read_text(encoding="utf-8").split("# broad 2020 profile")[0]
exec(compile(prefix,"read_market","exec"))
monthly=pd.read_csv(OUT/"monthly_rounds.csv");memb=pd.read_csv(OUT/"members.csv")
pr=pd.read_csv(OUT/"pulse_rounds.csv",dtype={"selected":str,"base":str})
assert len(monthly)==len(memb)==2376 and len(pr)==2088
sampledates=["2021-02-01","2023-07-03","2025-05-06"]
assert set(sampledates)<=set(memb.start)
verify=0;pv=0;rows=[];cohorts=[];core={}
preregroot=20270101;rng=np.random.default_rng(preregroot)
for group,codes in groups.items():
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    liq=mat("liq");m120=mat("m120");m240=mat("m240");downs=mat("downs");blocks=mat("blocks")
    prev=mat("prevraw");trade=mat("trade20");qual=mat("qual")
    buy=mat("buy_adj");sell=mat("sell_adj");vol=mat("vol");older=mat("scoreold");raw=mat("buy_raw");bc=mat("buy_cap");sc=mat("sell_cap")
    good=(liq>=1e8)&(prev>3)&(prev<90)&(trade>=18)&np.isfinite(m240)&np.isfinite(m120)&(downs>0)&np.isfinite(blocks).all(axis=2)
    cix={c:k for k,c in enumerate(codes)}
    def rank(ix,score):return sorted(ix,key=lambda k:(-score[k],codes[k]))
    def percentiles(ix,val):
        # independent empirical percentile, midpoint ranks for tied values
        vv=val[ix];return {k:(sum(vv<val[k])+0.5*(sum(vv==val[k])+1))/len(ix) for k in ix}
    for day in sampledates:
        i=days.get_loc(day);z=memb[(memb.group==group)&(memb.start==day)];assert len(z)==4
        ix=np.flatnonzero(good[i]);k=max(5,len(ix)//4)
        r=(np.log1p(m240[i])-np.log1p(ETF["m240"][i]))/downs[i]
        const=(blocks[i]>ETF["blocks"][i]).mean(axis=1)
        q1,q2=percentiles(ix,r),percentiles(ix,const)
        Q=np.full(len(codes),np.nan)
        for l in ix:Q[l]=(q1[l]+q2[l])/2
        for v,s in [("liq",liq[i]),("M120",m120[i]),("M240",m240[i]),("Q",Q)]:
            row=z[z.variant==v].iloc[0]
            assert row.cutoff==str(days[i-1].date()) and row.seats==k and row.eligible==len(ix)
            chosen=rank(ix,s)[:k]
            assert row.members.split()==[codes[l] for l in chosen],(group,day,v)
            rr=monthly[(monthly.group==group)&(monthly.start==day)&(monthly.variant==v)].iloc[0];j=days.get_loc(rr.end)
            gross=(sell[j,chosen]/buy[i,chosen]-1).mean()
            assert abs(gross-rr.gross)<1e-10
            verify+=1
    grouppr=pr[pr.group==group];schedule=grouppr[grouppr.variant=="liq"].sort_values("start")
    ranks=[];retvs=[];eligs=[];caps=[]
    for p in schedule.itertuples():
        i=days.get_loc(p.start);j=days.get_loc(p.end);m=days.get_loc(p.formed)
        st=ns["states"].loc[days[i]]
        assert (p.mode=="dip" and st.raw_dip and j-i==11) or (p.mode=="jump" and st.raw_jump and not st.raw_dip and j-i==2)
        ix=np.flatnonzero(good[m]&qual[i]);score=vol[i] if p.mode=="dip" else older[i]
        ix=[l for l in ix if np.isfinite(score[l])];s=rank(ix,score);top=s[:5];next5=s[5:10]
        assert len(top)==len(next5)==5
        rs=sell[j]/buy[i]-1
        qq=(10000/np.maximum(raw[i],.01)/100).astype(int)*100
        cap=(qq>=100)&(bc[i]>=qq)&(sc[j]>=qq)&qual[i]
        for x in grouppr[grouppr.start==p.start].itertuples():
            expected=[cix[c] for c in x.selected.split()] if isinstance(x.selected,str) else []
            base5=[cix[c] for c in x.base.split()]
            assert base5==top and abs(rs[expected].sum()/5-x.gross)<1e-10 and abs(rs[top].sum()/5-x.basegross)<1e-10
            assert x.capacity==cap[expected].sum() and x.n==len(expected)
            pv+=1
        bins=np.array_split(rank(ix,liq[i]),5);sttop=set(top)
        matched=sum(len(sttop.intersection(q))*rs[q].mean() for q in bins if len(q))/5
        rows.append(dict(group=group,date=p.start,mode=p.mode,eligible=len(ix),top=float(rs[top].mean()-.006),next=float(rs[next5].mean()-.006),matched=float(matched-.006),all=float(rs[ix].mean()-.006),cap=int(cap[top].sum()),nextcap=int(cap[next5].sum())))
        ranks.append(np.asarray(s));retvs.append(rs);caps.append(cap)
    if group=="external":
        rv=np.asarray(retvs);ca=np.asarray(caps)
        for size in (105,250,500):
            for n in range(200):
                choice=rng.choice(len(codes),size,replace=False)
                mask=np.zeros(len(codes),bool);mask[choice]=True
                result=[];capacity=[]
                for q,s in enumerate(ranks):
                    picks=s[mask[s]][:5]
                    result.append(float(rv[q,picks].sum()/5-.006*len(picks)/5));capacity.append(int(ca[q,picks].sum()))
                for z,p in enumerate(schedule.itertuples()):
                    cohorts.append(dict(size=size,rep=n,date=p.start,mode=p.mode,ret=result[z],capacity=capacity[z]))
    print("checked",group,flush=True)
tab=pd.DataFrame(rows);co=pd.DataFrame(cohorts)
tab.to_csv(OUT/"rank_diagnostic.csv",index=False);co.to_csv(OUT/"cohort_paths.csv",index=False)
summ=[];cs=[]
for period in ("full","early","late"):
    for mode in ("all","dip","jump"):
        def part(df):
            q=df
            if period=="early":q=q[q.date<"2024-01-01"]
            if period=="late":q=q[q.date>="2024-01-01"]
            if mode!="all":q=q[q["mode"]==mode]
            return q
        x=part(tab)
        for g,z in x.groupby("group"):
            diff=z.top-z.matched
            summ.append(dict(group=g,period=period,mode=mode,n=len(z),eligible=z.eligible.mean(),top=z.top.mean(),next=z.next.mean(),matched=z.matched.mean(),all=z["all"].mean(),delta_next=(z.top-z.next).mean(),delta_matched=diff.mean(),trim3=np.sort(diff)[:-3].mean(),cap=z.cap.mean()/5,compound=np.prod(1+z.top)-1))
        cx=part(co)
        orig=x[x.group=="original"].top.mean();external=x[x.group=="external"].top.mean()
        for size,z in cx.groupby("size"):
            rr=z.groupby("rep").ret.mean();cc=z.groupby("rep").capacity.mean()/5
            cs.append(dict(period=period,mode=mode,size=int(size),n=len(rr),mean=rr.mean(),p10=rr.quantile(.1),p50=rr.median(),p90=rr.quantile(.9),orig=orig,external=external,orig_percentile=(rr<=orig).mean(),external_percentile=(rr<=external).mean(),cap=cc.mean()))
pd.DataFrame(summ).to_csv(OUT/"rank_summary.csv",index=False);pd.DataFrame(cs).to_csv(OUT/"cohort_summary.csv",index=False)
(OUT/"verification.json").write_text(json.dumps(dict(formation_checks=verify,pulse_checks=pv,cohort_paths=len(co),rank_paths=len(tab),fixed_seed=preregroot),indent=2))
assert verify==108 and pv==2088 and len(co)==34800
print("Verified",verify,pv,len(co),flush=True)
print(pd.DataFrame(cs).query("period=='full'").to_string(index=False),flush=True)
print(pd.DataFrame(summ).query("group in ['original','external','all'] and period=='full'").to_string(index=False),flush=True)

