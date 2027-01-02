"""State-conditioned defensive sleeve with independently verified actual 5m
execution and fractional adjusted-open proxy (distinct). No broker API."""
from pathlib import Path
import argparse,importlib.util,hashlib,json,math
import numpy as np,pandas as pd
BASKETS={"A":["510300","511010","518880"],"B":["510500","511260","159934"]}
POLICIES=("state","same_gold","same_bond","same_equal","cash_residual","static60","equal","equity","gold","bond")
GRID=np.r_[575:691:5,785:901:5]
def mod(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def prepare(root):
 m=mod(root/"dot_v2_regime_etf_strategy_20270102"/"strategy.py","base")
 cl,adj,bars,act,quality,_=m.load(root);D=cl.index.tolist();F=pd.read_csv(root/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");F=F[F.excluded_group==-1].set_index("date").reindex(D)
 src=root/"dot_v2_defensive_etf_actual_source_20270102";a=mod(src/"audit.py","audit");proof=json.loads((src/"closing_convention_proof.json").read_text());f=src/"defensive_convention_matrices.npz";assert hashlib.sha256(f.read_bytes()).hexdigest()==proof["matrix_sha"]
 z=np.load(f);j0=D.index(z["dates"][0]);assert D[j0:]==z["dates"].tolist()
 op=pd.DataFrame({c:bars[c][:,0,0] for c in ("510300","510500")},index=D)
 close=cl[["510300","510500"]].copy();adj=adj[["510300","510500"]].copy();Q={};S={};B={}
 for c in ("510300","510500"):B[c]=bars[c][j0:];Q[c]=quality[c][j0:];S[c]=Q[c].copy()
 corp=pd.read_csv(root/"dot_cross_asset_20270102"/"actions.csv",dtype={"code":str})
 for k,c in enumerate(z["codes"].tolist()):
    d=a.daily(root,c).reindex(D);assert d.notna().all().all()
    ac={q.date:(float(q.cash),float(q.split),q.payment) for q in corp[corp.code==c].itertuples()}
    ref=(np.r_[d.close.iloc[0],d.close.to_numpy()[:-1]]-np.array([ac.get(dt,(0.,1.,""))[0] for dt in D]))/np.array([ac.get(dt,(0.,1.,""))[1] for dt in D]);assert (ref>0).all()
    close[c]=d.close;op[c]=d.open;adj[c]=np.cumprod(d.close.to_numpy()/ref);act[c]=ac
    B[c]=z["bars"][:,k];Q[c]=z["regular"][:,k];S[c]=z["strict"][:,k]
 return D,j0,close,op,adj,F.b20,B,Q,S,act,proof

def plans(adj,breadth,basket):
 cs=BASKETS[basket];trend=np.log(adj["510300"]).diff(60);b=breadth.reindex(adj.index);valid=trend.notna()&b.notna()
 bull=(trend>0)&(b>.5);bear=(trend<=0)&(b<=.5);eq=np.where(bull,1.,np.where(bear,0.,.5));state=np.where(valid,np.where(bull,"bull",np.where(bear,"bear","mixed")),"unknown")
 l=np.log(adj[cs[1:]]);r=l.diff(60);vol=l.diff().rolling(20).std()*np.sqrt(60);score=(r/vol).where((r>0)&(vol>0),-np.inf);defense=score.max(axis=1)>-np.inf
 chosen=score.to_numpy().argmax(1);dweight=(1-eq)*defense.to_numpy()
 W={}
 for p in POLICIES:
    v=np.zeros((len(adj),3))
    if p in ("state","same_gold","same_bond","same_equal","cash_residual"):
      v[:,0]=eq
      if p=="state":v[np.arange(len(adj)),chosen+1]=dweight
      elif p=="same_gold":v[:,2]=dweight
      elif p=="same_bond":v[:,1]=dweight
      elif p=="same_equal":v[:,1:]=dweight[:,None]/2
    elif p=="static60":v[:]=[.6,.2,.2]
    elif p=="equal":v[:]=1/3
    elif p=="equity":v[:,0]=1
    elif p=="gold":v[:,2]=1
    elif p=="bond":v[:,1]=1
    v[~valid]=0.;W[p]=v
 base=W["state"]
 for p in ("same_gold","same_bond","same_equal"):
    assert np.array_equal(base[:,0],W[p][:,0]) and np.allclose(base.sum(1),W[p].sum(1))
 assert np.all((base>=0)&(base<=1)) and np.all(base.sum(1)<=1+1e-10)
 return W,state,valid.to_numpy()

def fee(g,impact):return max(5.,g*.0003)+g*impact

def bar_ok(b):
 if not np.isfinite(b).all() or b[4]<=0 or (b[:4]<=0).any() or b[5]<0:return False
 return b[2]-.002<=b[5]/b[4]<=b[1]+.002 and b[2]<=min(b[0],b[3])+1e-8 and b[1]+1e-8>=max(b[0],b[3])

def actual(D,j0,cl,cs,B,quality,acts,W,state,offset,capital,stress):
 """Decision prior close; buy/sell genuine observed later bars only."""
 n=len(D);qty=np.zeros(3,np.int64);cash=float(capital);due={};last=capital;orders=[];rows=[];checks=[];impact=.0015 if stress else .0005;flow=.005 if stress else .01
 pending=-1;decision=-1;desired=np.zeros(3);start=j0+offset;keys={d:j for j,d in enumerate(D)};A=cl[cs].to_numpy(float);quality=np.stack([quality[c] for c in cs],axis=1);M=np.stack([B[c] for c in cs],axis=1)
 for j in range(j0,n):
    dt=D[j];i=j-j0;reference=A[j-1].copy()
    for k,c in enumerate(cs):
      a=acts[c].get(dt)
      if a:
        dividend,split,pay=a;reference[k]=(reference[k]-dividend)/split
        if qty[k] and dividend:due[pay]=due.get(pay,0.)+int(qty[k])*dividend
        # No stock split in actual 2026 defense data; if equity split, require integer entitlement.
        if split!=1 and qty[k]:
          q=qty[k]*split;assert abs(q-round(q))<1e-6,("unproved fractional split",c,dt,q);qty[k]=round(q)
    for pay in list(due):
      if pay<=dt:cash+=due.pop(pay)
    if j>=start and (j-start)%10==0:
      decision=j-1;desired=W[decision].copy();pending=j+2
    before_cash=cash;before_qty=qty.copy();sellable=qty.copy();today=[];target=qty.copy();missing=0;gap=0
    if j<=pending:
      assert decision<j
      first=M[i,:,0,:];valid0=np.array([quality[i,k] and bar_ok(first[k]) for k in range(3)])
      marks=np.where(valid0,first[:,3],reference);assert (marks>0).all() and np.isfinite(marks).all()
      nav0=cash+sum(due.values())+float(qty@marks);target=np.floor(nav0*desired/marks/100).astype(np.int64)*100
      target=np.where(valid0,target,qty);missing=int((~valid0&((desired>0)|(qty>0))).sum())
      for b in range(1,8):
        for side in (-1,1):
          sequence=range(3) if side<0 else sorted(range(3),key=lambda k:-(target[k]-qty[k])*marks[k])
          for k in sequence:
            delta=int(target[k]-qty[k])
            if side*delta<=0 or not valid0[k] or not (bar_ok(M[i,k,b-1]) and bar_ok(M[i,k,b])):continue
            prev,cur=M[i,k,b-1:b+1];cap=int(min(prev[4],cur[4])*flow)
            if side==-1:
              px=round(float(cur[2]),3);q=min(-delta,int(sellable[k]),cap)
              if q!=qty[k]:q=q//100*100
            else:
              px=round(float(cur[1]),3);q=min(delta,cap//100*100,int(cash/(px*100))*100)
              while q>0 and q*px+fee(q*px,impact)>cash+1e-8:q-=100
            if q<=0:continue
            f=fee(q*px,impact);assert q<=cap and cur[2]-.0011<=px<=cur[1]+.0011
            if side<0:assert q<=sellable[k];sellable[k]-=q
            else:assert q%100==0
            qty[k]+=side*q;cash-=side*q*px+f;assert cash>=-1e-6 and qty[k]>=0
            rec=dict(date=dt,signal_date=D[decision],state=state[decision],code=cs[k],side=side,qty=q,price=px,fee=f,bar_end=int(GRID[b]),capacity=cap,cash_after=cash);today.append(rec);orders.append(rec)
      gap=int(abs(qty-target).sum())
      if gap==0 and missing==0:pending=-1
    check_cash=before_cash;check_qty=before_qty.copy()
    for x in today:
      k=cs.index(x["code"]);check_qty[k]+=x["side"]*x["qty"];check_cash-=x["side"]*x["qty"]*x["price"]+x["fee"]
    err=max(abs(cash-check_cash),float(abs(check_qty-qty).max()));assert err<1e-6
    nav=cash+sum(due.values())+float(qty@A[j]);assert nav>0
    exposure=qty*A[j]/nav
    rows.append(dict(date=dt,signal_date=D[decision] if decision>=0 else "",state=state[decision] if decision>=0 else "warmup",ret=nav/last-1,nav=nav,cash=cash,receivable=sum(due.values()),qty_equity=qty[0],qty_bond=qty[1],qty_gold=qty[2],w_equity=exposure[0],w_bond=exposure[1],w_gold=exposure[2],desired_equity=desired[0],desired_bond=desired[1],desired_gold=desired[2],gross_turn=sum(x["qty"]*x["price"] for x in today),fees=sum(x["fee"] for x in today),unfilled_qty=gap,missing_quote_assets=missing))
    checks.append(dict(date=dt,error=err,nonnegative_cash=cash>=-1e-6,unfilled_qty=gap,missing_quote_assets=missing));last=nav
 return pd.DataFrame(rows),pd.DataFrame(orders),pd.DataFrame(checks)

def proxy(D,j0,adj,op,cl,cs,W,state,valid,offset,stress,period):
 """Fractional adjusted-price notional proxy, no actual minute fill claim."""
 C=adj[cs].to_numpy(float);O=(op[cs]*adj[cs]/cl[cs]).to_numpy(float);assert np.isfinite(O).all() and (O>0).all()
 if period=="pre2026":start=int(np.flatnonzero(valid)[0])+1;end=j0
 else:start=j0;end=len(D)
 cost=.004 if stress else .002 # turnover proxy, explicitly distinct from actual fees
 qty=np.zeros(3);cash=1.;last=1.;rows=[];decision=-1
 for j in range(start,end):
    if (j-j0-offset)%10==0 and valid[j-1]:
      decision=j-1;w=W[decision];values=qty*O[j];nav=cash+float(values.sum());turn=float(abs(nav*w-values).sum());charge=turn*cost;after=nav-charge;qty=after*w/O[j];cash=after*(1-w.sum())
    v=cash+float(qty@C[j]);rows.append(dict(date=D[j],ret=v/last-1,nav=v,state=state[decision] if decision>=0 else "warmup",cash_ratio=cash/v,exposure_equity=qty[0]*C[j,0]/v));last=v
 return pd.DataFrame(rows)

def metrics(v):
 z=v.ret.to_numpy();nav=np.cumprod(1+z);curve=np.r_[1.,nav];return dict(days=len(v),net=nav[-1]-1,annual=nav[-1]**(244/len(v))-1,dd=(curve/np.maximum.accumulate(curve)-1).min())

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 D,j0,cl,op,adj,breadth,B,Q,S,acts,source=prepare(r);paths=[];O=[];C=[];P=[];summ=[];pairs=[];dec=[]
 for basket,cs in BASKETS.items():
    W,state,valid=plans(adj,breadth,basket);cut=1000;v,ss,vv=plans(adj.iloc[:cut],breadth.iloc[:cut],basket)
    for k in POLICIES:assert np.array_equal(W[k][:cut],v[k])
    xx=adj.copy();bb=breadth.copy();xx.iloc[cut:]*=123.;bb.iloc[cut:]=.1;w2,_,_=plans(xx,bb,basket);assert all(np.array_equal(W[k][:cut],w2[k][:cut]) for k in POLICIES)
    for off in (0,5):
      for j in range(j0+off,len(D),10):
        dec.append(dict(basket=basket,offset=off,date=D[j],signal_date=D[j-1],market_state=state[j-1],**{p:" ".join(map(str,W[p][j-1])) for p in POLICIES}))
      for stress in (False,True):
        for p in POLICIES:
          for period in ("pre2026","2026_proxy"):
            z=proxy(D,j0,adj,op,cl,cs,W[p],state,valid,off,stress,period);k=dict(basket=basket,offset=off,stress=stress,policy=p,mode=period)
            for name,v in k.items():z[name]=v
            P.append(z);summ.append(dict(**k,capital=np.nan,gate="proxy",**metrics(z),equity_exposure=z.exposure_equity.mean(),cash_ratio=z.cash_ratio.mean()))
        for gate,quality in [("regular",Q),("strict",S)]:
          for cap in (20000,30000,50000,200000):
            result={}
            for p in POLICIES:
              z,b,c=actual(D,j0,cl,cs,B,quality,acts,W[p],state,off,cap,stress);k=dict(basket=basket,offset=off,stress=stress,policy=p,mode="actual2026",capital=cap,gate=gate)
              for name,v in k.items():z[name]=v;b[name]=v;c[name]=v
              paths.append(z);O.append(b);C.append(c);result[p]=z.set_index("date").ret
              summ.append(dict(**k,**metrics(z),equity_exposure=z.w_equity.mean(),cash_ratio=(z.cash/z.nav).mean(),bond_exposure=z.w_bond.mean(),gold_exposure=z.w_gold.mean(),fees=z.fees.sum(),turnover=z.gross_turn.sum()/cap,missing_quote_assets=z.missing_quote_assets.sum(),unfilled_days=int((z.unfilled_qty>0).sum())))
            for p in POLICIES[1:]:
              z=np.log1p(result["state"])-np.log1p(result[p]);v=z.groupby(z.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];x=v[ix].sum(1)
              pairs.append(dict(basket=basket,offset=off,stress=stress,capital=cap,gate=gate,control=p,months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-3].sum(),lo=np.quantile(x,.025),hi=np.quantile(x,.975)))
 A=pd.concat(paths);B0=pd.concat(O);C0=pd.concat(C);P0=pd.concat(P);T=pd.DataFrame(summ);K=pd.DataFrame(pairs);V=pd.DataFrame(dec)
 assert (A.cash>=-1e-6).all() and (B0.signal_date<B0.date).all() and (B0[B0.side==1].qty%100==0).all() and (C0.error<1e-6).all()
 for n,v in [("actual_daily",A),("orders",B0),("ledger_checks",C0),("proxy_daily",P0),("summary",T),("paired",K),("decisions",V)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(actual_accounts=len(paths),actual_days=len(A),actual_fills=len(B0),max_ledger_error=C0.error.max(),proxy_accounts=len(P),proxy_days=len(P0),prefix_pass=True,future_mutation_pass=True,source_matrix_sha=source["matrix_sha"],actual_dates=len(D)-j0,decision_sha=hashlib.sha256((o/"decisions.csv").read_bytes()).hexdigest());(o/"proof.json").write_text(json.dumps(proof,indent=2))
 print(T[(T["mode"]=="actual2026")&(T.capital==50000)&T.stress&(T.gate=="regular")].round(4).to_string(index=False));print(T[(T["mode"]=="pre2026")&T.stress].round(4).to_string(index=False));print(K[(K.capital==50000)&K.stress&(K.gate=="regular")].round(4).to_string(index=False));print(proof)
if __name__=="__main__":main()

