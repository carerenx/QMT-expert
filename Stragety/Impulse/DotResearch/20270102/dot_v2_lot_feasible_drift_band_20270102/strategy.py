
"""Study 445. Executable share-aware drift band: account granularity is not a market state."""
from pathlib import Path
import argparse,importlib.util,hashlib,json
import numpy as np,pandas as pd

BASKETS={"A":["510300","511010","518880"],"B":["510500","511260","159934"]}
TARGET=np.array([.4,.4,.2])
POLICIES=("band","monthly","quarterly","hold","feasible","interval")
GRID=np.r_[575:691:5,785:901:5]
BAND=.05

def module(path):
 s=importlib.util.spec_from_file_location("verified_390",path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def state_action(weights,policy,obs,initialized):
    """Known at prior close, checks every 20 trading days, 60 for quarterly."""
    if not initialized:return "initial",True
    if policy=="hold":return "hold",False
    diff=weights-TARGET
    state="in_band"
    if (abs(diff)>BAND+1e-12).any():
      k=int(np.argmax(abs(diff)))
      state=("equity","bond","gold")[k]+("_rich" if diff[k]>0 else "_cheap")
    if policy=="band":action=state!="in_band"
    elif policy=="monthly":action=True
    elif policy=="quarterly":action=obs%3==0
    else:raise ValueError(policy)
    return state,action

def feasible_action(qty,marks,nav,policy,initialized):
    """All data are from prior-close holdings and prices; no current bar/fee knowledge."""
    lots=nav*TARGET/(marks*100)
    lo=np.floor(lots)*100*marks/nav; hi=np.ceil(lots)*100*marks/nav
    w=qty*marks/nav
    if policy=="feasible":diff=w-lo
    elif policy=="interval":diff=np.where(w>hi,w-hi,np.where(w<lo,w-lo,0.))
    else:raise ValueError(policy)
    if not initialized: label="initial";action=True
    elif (abs(diff)>BAND+1e-12).any():
      k=int(np.argmax(abs(diff)));label=("equity","bond","gold")[k]+("_rich" if diff[k]>0 else "_cheap");action=True
    else:label="in_band";action=False
    return label,action,lo,hi

def selftest():
    assert state_action(TARGET,"band",1,True)==("in_band",False)
    assert state_action([.50,.35,.15],"band",1,True)==("equity_rich",True)
    assert state_action([.28,.46,.26],"band",1,True)==("equity_cheap",True)
    assert state_action(TARGET,"quarterly",3,True)[1]
    assert not state_action(TARGET,"quarterly",2,True)[1]
    assert not state_action([.8,.1,.1],"hold",3,True)[1]
    assert all(state_action(TARGET,p,0,False)[1] for p in POLICIES)
    marks=np.array([4.,120.,7.]);nav=20000.;qty=np.floor(nav*TARGET/(marks*100))*100
    assert not feasible_action(qty,marks,nav,"feasible",True)[1]
    assert not feasible_action(qty,marks,nav,"interval",True)[1]
    assert qty[1]==0
    assert feasible_action(qty+np.array([0.,200.,0.]),marks,nav,"interval",True)[1]

def metrics(v):
 z=v.ret.to_numpy();nav=np.cumprod(1+z);curve=np.r_[1.,nav];ann=nav[-1]**(244/len(z))-1
 return dict(days=len(z),net=nav[-1]-1,annual=ann,dd=(curve/np.maximum.accumulate(curve)-1).min(),vol=np.std(z,ddof=1)*np.sqrt(244),turnover=v.gross_turn.sum()/v.initial.iloc[0],fees=v.fees.sum()/v.initial.iloc[0],rebalance=int(v.trigger.sum()),cash_ratio=(v.cash/v.nav).mean())

def proxy(D,j0,adj,op,cl,cs,policy,offset,stress,start,end):
    """Fractional adjusted prior-close state and next observed open proxy.
    Not actual minute or integer fills, no cash additions or leverage."""
    C=adj[cs].to_numpy(float);O=(op[cs]*adj[cs]/cl[cs]).to_numpy(float)
    qty=np.zeros(3);cash=1.;last=1.;rows=[];initialized=False;rate=.004 if stress else .002
    for j in range(start,end):
      action=False;label="";turn=cost=0.
      if (j-start-offset)>=0 and (j-start-offset)%20==0:
        prev=qty*C[j-1];prior=cash+prev.sum()
        label,action=state_action(prev/prior,policy,(j-start-offset)//20,initialized)
        if action:
          val=qty*O[j];nav=cash+val.sum()
          # Fixed point for turnover-dependent cost; subtract before allocation.
          after=nav
          for _ in range(12):after=nav-rate*abs(after*TARGET-val).sum()
          turn=abs(after*TARGET-val).sum();cost=nav-after
          assert abs(cost-rate*turn)<1e-10 and after>0
          qty=after*TARGET/O[j];cash=after*(1-TARGET.sum());initialized=True
      nav=cash+qty@C[j];w=qty*C[j]/nav
      rows.append(dict(date=D[j],ret=nav/last-1,nav=nav,cash=cash,initial=1.,state=label,trigger=action,gross_turn=turn,fees=cost,w_equity=w[0],w_bond=w[1],w_gold=w[2]))
      last=nav
    return pd.DataFrame(rows)

def actual(m,D,j0,cl,cs,B,quality,acts,policy,offset,capital,stress):
    """Prior-close position drift; exact 100-share purchases, verified later bars,
    cash/dividend ledger, no short, no leverage, sell before buy, T+1."""
    n=len(D);qty=np.zeros(3,np.int64);cash=float(capital);due={};last=capital;orders=[];rows=[];checks=[];decisions=[]
    impact=.0015 if stress else .0005;flow=.005 if stress else .01
    pending=-1;decision=-1;desired=TARGET;start=j0+offset;A=cl[cs].to_numpy(float)
    quality=np.stack([quality[c] for c in cs],axis=1);M=np.stack([B[c] for c in cs],axis=1);initialized=False;state=""
    for j in range(j0,n):
      dt=D[j];i=j-j0;reference=A[j-1].copy();action=False;label=""
      if j>=start and (j-start)%20==0:
        prior_values=qty*A[j-1];prior=cash+sum(due.values())+prior_values.sum()
        w=prior_values/prior
        if policy in ("feasible","interval"):
          label,action,lo,hi=feasible_action(qty,A[j-1],prior,policy,initialized)
        else:
          label,action=state_action(w,policy,(j-start)//20,initialized)
          _,_,lo,hi=feasible_action(qty,A[j-1],prior,"feasible",initialized)
        required=float(np.max(100*A[j-1]/TARGET))
        decisions.append(dict(date=dt,signal_date=D[j-1],state=label,trigger=action,w_equity=w[0],w_bond=w[1],w_gold=w[2],floor_equity=lo[0],floor_bond=lo[1],floor_gold=lo[2],ceil_equity=hi[0],ceil_bond=hi[1],ceil_gold=hi[2],nav=prior,min_capital_all_assets=required,all_assets_feasible=bool((lo>0).all())))
        if action:decision=j-1;pending=j+2;initialized=True;state=label
      # Credit entitlements only after action decision on previous close.
      for k,c in enumerate(cs):
        a=acts[c].get(dt)
        if a:
          dividend,split,pay=a;reference[k]=(reference[k]-dividend)/split
          if qty[k] and dividend:due[pay]=due.get(pay,0.)+int(qty[k])*dividend
          if split!=1 and qty[k]:
            q=qty[k]*split;assert abs(q-round(q))<1e-6,("unproved fractional split",c,dt,q);qty[k]=round(q)
      for pay in list(due):
        if pay<=dt:cash+=due.pop(pay)
      before_cash=cash;before_qty=qty.copy();sellable=qty.copy();today=[];gap=0;missing=0
      if j<=pending:
        assert decision<j
        first=M[i,:,0,:];valid0=np.array([quality[i,k] and m.bar_ok(first[k]) for k in range(3)])
        marks=np.where(valid0,first[:,3],reference);assert (marks>0).all() and np.isfinite(marks).all()
        nav0=cash+sum(due.values())+float(qty@marks);target=np.floor(nav0*desired/marks/100).astype(np.int64)*100
        target=np.where(valid0,target,qty);missing=int((~valid0&((desired>0)|(qty>0))).sum())
        for b in range(1,8):
          for side in (-1,1):
            sequence=range(3) if side<0 else sorted(range(3),key=lambda k:-(target[k]-qty[k])*marks[k])
            for k in sequence:
              delta=int(target[k]-qty[k])
              if side*delta<=0 or not valid0[k] or not (m.bar_ok(M[i,k,b-1]) and m.bar_ok(M[i,k,b])):continue
              prev,cur=M[i,k,b-1:b+1];cap=int(min(prev[4],cur[4])*flow)
              if side==-1:
                px=round(float(cur[2]),3);q=min(-delta,int(sellable[k]),cap)
                if q!=qty[k]:q=q//100*100
              else:
                px=round(float(cur[1]),3);q=min(delta,cap//100*100,int(cash/(px*100))*100)
                while q>0 and q*px+m.fee(q*px,impact)>cash+1e-8:q-=100
              if q<=0:continue
              f=m.fee(q*px,impact);assert q<=cap and cur[2]-.0011<=px<=cur[1]+.0011
              if side<0:assert q<=sellable[k];sellable[k]-=q
              else:assert q%100==0
              qty[k]+=side*q;cash-=side*q*px+f;assert cash>=-1e-6 and qty[k]>=0
              rec=dict(date=dt,signal_date=D[decision],state=state,code=cs[k],side=side,qty=q,price=px,fee=f,bar_end=int(GRID[b]),capacity=cap,cash_after=cash);today.append(rec);orders.append(rec)
        gap=int(abs(qty-target).sum())
        if gap==0 and missing==0:pending=-1
      check_cash=before_cash;check_qty=before_qty.copy()
      for x in today:
        k=cs.index(x["code"]);check_qty[k]+=x["side"]*x["qty"];check_cash-=x["side"]*x["qty"]*x["price"]+x["fee"]
      err=max(abs(cash-check_cash),float(abs(check_qty-qty).max()));assert err<1e-6
      nav=cash+sum(due.values())+float(qty@A[j]);assert nav>0;w=qty*A[j]/nav
      rows.append(dict(date=dt,ret=nav/last-1,nav=nav,cash=cash,initial=capital,receivable=sum(due.values()),state=label,trigger=action,qty_equity=qty[0],qty_bond=qty[1],qty_gold=qty[2],w_equity=w[0],w_bond=w[1],w_gold=w[2],gross_turn=sum(x["qty"]*x["price"] for x in today),fees=sum(x["fee"] for x in today),unfilled_qty=gap,missing_quote_assets=missing,error=err))
      last=nav
    return pd.DataFrame(rows),pd.DataFrame(orders),pd.DataFrame(decisions)

def paired(x,y):
 d=np.log1p(x.set_index("date").ret)-np.log1p(y.set_index("date").ret)
 q=d.groupby(d.index.str[:7]).sum().to_numpy();n=len(q);rng=np.random.default_rng(20270102)
 i=((rng.integers(0,n,(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];z=q[i].sum(1)
 return dict(months=n,log_alpha=q.sum(),trim3=np.sort(q)[:-3].sum() if n>3 else np.nan,lo=np.quantile(z,.025),hi=np.quantile(z,.975))

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--loader",type=Path,default=None);a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True);selftest()
 m=module(a.loader or r/"dot_v2_cross_asset_state_defense_actual_20270102"/"strategy.py")
 D,j0,cl,op,adj,breadth,B,Q,S,acts,source=m.prepare(r);A=[];O=[];P=[];K=[];C=[];T=[]
 for basket,cs in BASKETS.items():
  for offset in (0,10):
   for stress in (False,True):
    for gate,q in [("regular",Q),("strict",S)]:
     for cap in (20000,50000,200000):
      vals={}
      for policy in POLICIES:
       k=dict(basket=basket,offset=offset,stress=stress,policy=policy,mode="actual",period="2026_actual",capital=cap,gate=gate)
       z,b,c=actual(m,D,j0,cl,cs,B,q,acts,policy,offset,cap,stress);vals[policy]=z.copy()
       for v in (z,b,c):
        for n,x in k.items():v[n]=x
       A.append(z);O.append(b);C.append(c);T.append(dict(**k,**metrics(z)))
      for primary in ("feasible","interval"):
       for policy in ("band","monthly","quarterly","hold"):K.append(dict(basket=basket,offset=offset,stress=stress,primary=primary,control=policy,mode="actual",period="2026_actual",capital=cap,gate=gate,**paired(vals[primary],vals[policy])))
 # Exact baseline against frozen 444, and actual prefix invariance.
 A=pd.concat(A);O=pd.concat(O);C=pd.concat(C);T=pd.DataFrame(T);K=pd.DataFrame(K)
 prior=pd.read_csv(r/"dot_v2_cross_asset_band_rebalance_20270102"/"actual_daily.csv")
 only=A[A.policy.isin(["band","monthly","quarterly","hold"])]
 keys=["basket","offset","stress","policy","capital","gate","date"];cols=["ret","nav","cash","qty_equity","qty_bond","qty_gold","trigger","gross_turn","fees","w_equity","w_bond","w_gold"]
 pd.testing.assert_frame_equal(only.sort_values(keys).reset_index(drop=True)[keys+cols],prior.sort_values(keys).reset_index(drop=True)[keys+cols],check_exact=False,rtol=1e-10,atol=1e-10)
 cs=BASKETS["A"];z,_,_=actual(m,D,j0,cl,cs,B,Q,acts,"feasible",0,50000,True);cut=j0+100
 z2,_,_=actual(m,D[:cut],j0,cl.iloc[:cut],cs,{k:v[:100] for k,v in B.items()},{k:v[:100] for k,v in Q.items()},acts,"feasible",0,50000,True);pd.testing.assert_frame_equal(z.iloc[:100].reset_index(drop=True),z2)
 cl2=cl.copy();cl2.iloc[cut:]*=1.01;z3,_,_=actual(m,D,j0,cl2,cs,B,Q,acts,"feasible",0,50000,True)
 pd.testing.assert_frame_equal(z.iloc[:100].reset_index(drop=True),z3.iloc[:100].reset_index(drop=True))
 assert (A.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all() and (A.error<1e-6).all()
 for n,z in [("actual_daily",A),("orders",O), ("decisions",C),("summary",T),("paired",K)]:z.to_csv(o/(n+".csv"),index=False)
 proof=dict(actual_accounts=A.groupby(["basket","offset","stress","policy","capital","gate"]).ngroups,actual_days=len(A),actual_fills=len(O),baseline_exact_rows=len(only),decisions=len(C),max_ledger_error=A.error.max(),prefix=True,future_mutation=True,matrix_sha=source["matrix_sha"],actual_dates=len(D)-j0)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&T.stress&(T.gate=="regular")].round(4).to_string(index=False))
if __name__=="__main__":main()
