"""Continuous 2026 idle bond sweep around frozen actual stock pulse events.
No actual trading or broker. Buy bond only after current no-signal; stock entry
after real liquidation bar; ledger and cash constraints for both asset classes.
"""
from pathlib import Path
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd

def module(p,name):
 s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def prepare(root):
 base=module(root/"dot_v2_cross_asset_state_defense_actual_20270102"/"strategy.py","defense")
 D,j0,cl,op,adj,breath,B,Q,S,acts,proof=base.prepare(root);D0=D[j0:]
 k=module(Path(__file__).parent/"event_kernel.py","event_kernel")
 T=pd.read_csv(root/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv")
 M=pd.read_csv(root/"dot_historical_constituent_true_5m_audit_20270102"/"matrix_manifest.csv")
 source=root/"dot_historical_constituent_true_5m_audit_20270102";reco=root/"dot_v2_recovered_official_status_20270102"
 J=pd.read_csv(reco/"recovered_manifest.csv");G=pd.read_csv(reco/"group_coverage.csv")
 T=T[(T.date>="2026-01-01")&(T.group==T.state_pool)].merge(M,on=["date","group"],validate="one_to_one");assert len(T)==10 and T.fresh.all()
 events={};manifest=[]
 for e in T.itertuples():
    x=G[(G.date==e.date)&(G.group==e.group)&(G.gate=="regular")];assert len(x)==1 and bool(x.combined_clean.iloc[0])
    if e.clean:f=source/"matrices"/e.file;sha=e.sha
    else:
      z=J[(J.date==e.date)&(J.group==e.group)&(J.gate=="regular")];assert len(z)==1;f=reco/z.file.iloc[0];sha=z.sha256.iloc[0]
    events[e.date]=(e,k.fixture_from_file(f,sha));manifest.append(dict(date=e.date,mode=e.mode,group=e.group,file=str(f.relative_to(root)),sha=sha))
 p=json.loads((root/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"));actions={(x["code"],x["ex"]):x for x in p}
 return D,D0,cl,B,Q,acts,events,actions,k,base,manifest,proof

def run(D,D0,cl,B,Q,acts,events,actions,k,base,capital,scenario,policy,code=None,fraction=0.,end=None):
 dates=D0 if end is None else [x for x in D0 if x<=end];dia={d:j for j,d in enumerate(D0)}
 cash=float(capital);last=cash;bond=0;due={};idle=0;rows=[];stock=[];bondorders=[];eventrows=[];check=[];skipped=[];i=0
 press=scenario=="joint";impact=.0015 if press else .0005;flow=.005 if press else .01
 while i<len(dates):
    dt=dates[i];j=dia[dt];initial_cash=cash;initial_bond=bond;old_due=sum(due.values());cash_credit=0.;entitlement=0.;today=[]
    if code:
      if dt in acts[code]:
        div,split,pay=acts[code][dt];assert split==1
        if div and bond:entitlement=bond*div;due[pay]=due.get(pay,0.)+entitlement
      for pay in list(due):
        if pay<=dt:cash_credit+=due.pop(pay)
      cash+=cash_credit
    if dt in events:
      ev,fixture=events[dt];idle=0;last_sale=-1
      # Only current 10am event is known. Sell bond after completed 10am.
      if bond:
        for b in range(6,23):
          if not Q[code][j] or not (base.bar_ok(B[code][j,b-1]) and base.bar_ok(B[code][j,b])):continue
          prev,bar=B[code][j,b-1:b+1];cap=int(min(prev[4],bar[4])*flow);n=min(bond,cap)
          if n<bond:n=n//100*100
          if n<=0:continue
          px=round(float(bar[2]),3);f=base.fee(n*px,impact);bond-=n;cash+=n*px-f;last_sale=b
          rec=dict(date=dt,code=code,side=-1,qty=n,price=px,fee=f,bar_end=int(base.GRID[b]),cap=cap,reason="current_signal",cash_after=cash);today.append(rec);bondorders.append(rec)
          if not bond:break
      if bond:
        skipped.append(dict(date=dt,mode=ev.mode,reason="bond_not_liquidated",remaining_bond=bond))
      else:
        # independent bond ledger before handing off to unchanged stock cash kernel
        cc=initial_cash+cash_credit;bb=initial_bond
        for x in today:cc-=x["side"]*x["qty"]*x["price"]+x["fee"];bb+=x["side"]*x["qty"]
        err=max(abs(cc-cash),abs(bb-bond));assert err<1e-6 and abs(old_due+entitlement-cash_credit-sum(due.values()))<1e-6
        check.append(dict(date=dt,error=err,phase="signal",bond=bond,cash=cash))
        cap_now=cash+sum(due.values());entry_floor=last_sale+1 if last_sale>=0 else (7+int(press) if policy=="delay_only" else None)
        result,orders,day,issues,checks=k.run(fixture,ev,cap_now,scenario,"base",actions,D,entry_floor=entry_floor,initial_cash=cash,initial_due=due)
        assert not issues,(dt,issues);assert checks[0]["max_error"]<1e-6
        stock.extend(orders);result["entry_floor"]=entry_floor;result["bond_liquidation_bars"]=len(today);result["bond_sale_notional"]=sum(x["price"]*x["qty"] for x in today);result["cash_start"]=cash;eventrows.append(result)
        # For prefix replay, truncate emitted day ledger, not event information, after cutoff.
        for z in day:
          d=z["day"]
          if d not in dates:break
          nav=z["nav"];rows.append(dict(date=d,phase="stock_"+z["phase"],event=dt,nav=nav,ret=nav/last-1,cash=z["cash"],bond=0,bond_value=0.,due=z["due"],stock_value=nav-z["cash"]-z["due"],idle=0));last=nav
          if d!=dt and d in events:skipped.append(dict(date=d,mode=events[d][0].mode,reason="prior_stock_active",remaining_bond=0))
        if not result["settled"]:
          skipped.append(dict(date=dt,mode=ev.mode,reason="unsettled_stock_path",remaining_bond=0));break
        cash=result["cash"];due={};i=dia[day[-1]["day"]]+1
        continue
    else:
      idle+=1
      if code and fraction>0 and idle>=3:
        # No signal at 10am. Known 10am quote, never next signal or future price.
        if Q[code][j] and base.bar_ok(B[code][j,5]):
          mark=B[code][j,5,3];nav0=cash+sum(due.values())+bond*mark;target=int(nav0*fraction/(100*mark))*100
          for b in range(6,23):
            if bond>=target:break
            if not (base.bar_ok(B[code][j,b-1]) and base.bar_ok(B[code][j,b])):continue
            prev,bar=B[code][j,b-1:b+1];cap=int(min(prev[4],bar[4])*flow);px=round(float(bar[1]),3)
            n=min(target-bond,cap//100*100,int(cash/(px*100))*100)
            while n>0 and n*px+base.fee(n*px,impact)>cash+1e-8:n-=100
            if n<=0:continue
            f=base.fee(n*px,impact);bond+=n;cash-=n*px+f;assert cash>=-1e-6 and n%100==0
            rec=dict(date=dt,code=code,side=1,qty=n,price=px,fee=f,bar_end=int(base.GRID[b]),cap=cap,reason="three_idle_sessions",cash_after=cash);today.append(rec);bondorders.append(rec)
    cc=initial_cash+cash_credit;bb=initial_bond
    for x in today:cc-=x["side"]*x["qty"]*x["price"]+x["fee"];bb+=x["side"]*x["qty"]
    err=max(abs(cc-cash),abs(bb-bond));assert err<1e-6 and abs(old_due+entitlement-cash_credit-sum(due.values()))<1e-6 and cash>=-1e-6
    mark=float(cl.loc[dt,code])*bond if code else 0.;nav=cash+sum(due.values())+mark;assert nav>0
    rows.append(dict(date=dt,phase="idle" if dt not in events else "blocked_signal",event="",nav=nav,ret=nav/last-1,cash=cash,bond=bond,bond_value=mark,due=sum(due.values()),stock_value=0.,idle=idle));last=nav
    check.append(dict(date=dt,error=err,phase="idle",bond=bond,cash=cash));i+=1
 return [pd.DataFrame(x) for x in (rows,stock,bondorders,eventrows,check,skipped)]

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 D,D0,cl,B,Q,acts,events,actions,k,base,manifest,proof=prepare(r)
 old=pd.read_csv(r/"dot_v2_recovered_official_status_20270102"/"combined_paths.csv");old=old[(old.date>="2026-01-01")&(old.group=="zz500")&(old.gate=="regular")]
 # Exact fixed capital reproduction before continuous strategy experiment.
 n=0
 for dt,(ev,fix) in events.items():
    for cap in (30000,50000):
      for sc in ("normal","joint"):
        a0,b,c,issues,ch=k.run(fix,ev,cap,sc,"base",actions,D);z=old[(old.date==dt)&(old.capital==cap)&(old.scenario==sc)];assert len(z)==1 and not issues
        for name in ("ret","marked_dd","firstseats","days","orders","cash"):assert abs(float(a0[name])-float(z.iloc[0][name]))<1e-8,(dt,name,a0[name],z.iloc[0][name])
        n+=1
 names=("cash","delay_only","511010_full","511010_half","511260_full","511260_half");sets=[];summ=[];pairs=[];cut="2026-08-31"
 # Same prefix even when later signals removed; inspect all actual bond/stock orders before cutoff.
 p0=run(D,D0,cl,B,Q,acts,events,actions,k,base,50000,"joint","511010_full","511010",1.)
 altered={dt:x for dt,x in events.items() if dt<=cut};p1=run(D,D0,cl,B,Q,acts,altered,actions,k,base,50000,"joint","511010_full","511010",1.)
 for q0,q1 in zip(p0[:3],p1[:3]):
    if len(q0) and len(q1):
      day="day" if "day" in q0 else "date";x=q0[q0[day]<=cut].reset_index(drop=True);y=q1[q1[day]<=cut].reset_index(drop=True);pd.testing.assert_frame_equal(x,y,check_exact=True)
 for cap in (20000,30000,50000,200000):
  for sc in ("normal","joint"):
   V={}
   for pol in names:
    code=pol[:6] if pol[:3]=="511" else None;fraction=(1. if pol.endswith("full") else .5) if code else 0.
    data=run(D,D0,cl,B,Q,acts,events,actions,k,base,cap,sc,pol,code,fraction);v,st,bo,ev,ch,sk=data
    key=dict(start_capital=cap,scenario=sc,policy=pol)
    for q in data:
      for name,val in key.items():q[name]=val
    sets.append(data);V[pol]=v.set_index("date").ret;curve=np.r_[cap,v.nav];net=v.nav.iloc[-1]/cap-1
    summ.append(dict(**key,days=len(v),net=net,drawdown=(curve/np.maximum.accumulate(curve)-1).min(),events=len(ev),skips=len(sk),stock_fills=len(st),bond_fills=len(bo),bond_fees=bo.fee.sum() if len(bo) else 0.,stock_fees=st.fee.sum() if len(st) else 0.,mean_bond_weight=(v.bond_value/v.nav).mean(),final_bond=int(v.bond.iloc[-1]),final_stock_value=v.stock_value.iloc[-1],mean_firstseats=ev.firstseats.mean() if len(ev) else np.nan))
   for pol in names[1:]:
    q=pd.concat([V[pol],V["cash"]],axis=1).dropna();d=np.log1p(q.iloc[:,0])-np.log1p(q.iloc[:,1]);z=d.groupby(d.index.str[:7]).sum().to_numpy();m=len(z);rng=np.random.default_rng(20270102);idx=((rng.integers(0,m,(10000,int(np.ceil(m/3))))[:,:,None]+np.arange(3))%m).reshape(10000,-1)[:,:m];t=z[idx].sum(1)
    pairs.append(dict(start_capital=cap,scenario=sc,policy=pol,days=len(q),months=m,log_delta=z.sum(),trim3=np.sort(z)[:-3].sum(),lo=np.quantile(t,.025),hi=np.quantile(t,.975)))
 for i,name in enumerate(("daily","stock_orders","bond_orders","events","checks","skipped")):pd.concat([x[i] for x in sets],ignore_index=True).to_csv(o/(name+".csv"),index=False)
 S=pd.DataFrame(summ);P=pd.DataFrame(pairs);S.to_csv(o/"summary.csv",index=False);P.to_csv(o/"paired.csv",index=False);pd.DataFrame(manifest).to_csv(o/"matrix_manifest.csv",index=False)
 q=pd.read_csv(o/"checks.csv");p=dict(fixed_event_exact=n,continuous_accounts=len(sets),future_event_prefix_pass=True,stock_source_groups=len(events),bond_source_sha=proof["matrix_sha"],max_bond_ledger_error=q.error.max(),full_year_accounts=int((S.days==len(D0)).sum()))
 (o/"proof.json").write_text(json.dumps(p,indent=2));print(S[(S.start_capital==50000)&(S.scenario=="joint")].round(5).to_string(index=False));print(P[(P.start_capital==50000)&(P.scenario=="joint")].round(5).to_string(index=False));print(p)
if __name__=="__main__":main()
