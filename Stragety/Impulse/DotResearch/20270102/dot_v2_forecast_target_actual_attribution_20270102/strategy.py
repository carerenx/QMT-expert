"""Study550: ex-post exact paired attribution of actual risk-target policy comparisons."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np,pandas as pd
SPEC=[
 ("543","dot_v2_option_blend_risk_target_actual_20270102","product","w",("blend","settle_blend","atm"),("ewma","close60","passive_hold","oracle_hold","static75_hold")),
 ("546","dot_v2_joint_option_risk_target_actual_20270102","pair",("w_a","w_b"),("blend","settle","atm"),("direct_ewma","direct_close60","equal_hold","oracle_hold","static75_hold")),
 ("548","dot_v2_har_risk_target_actual_20270102","product","w",("har_cal","har_plain","har_iv_fallback","har_iv_fixed50","har_matched","fixed_blend"),("ewma","close60","passive_hold","oracle_hold","static75_hold","har_matched")),
]
def agg(v,index):
 z=pd.Series(v,index=index).groupby(index.str[:7]).sum().to_numpy();n=len(z)
 rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(3000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(3000,-1)[:,:n];q=z[ix].sum(1)
 return float(z.sum()),float(np.sort(z)[:-min(3,n)].sum()),float(np.quantile(q,.025)),float(np.quantile(q,.975))
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();T=[];audit=[];matches=0;rows=0
 for num,n,key,w,cands,controls in SPEC:
  src=a.root/n/"daily.csv";cols=[key,"offset","capital","stress","policy","date","nav","ret","fees"]+([w] if isinstance(w,str) else list(w))
  D=pd.read_csv(src,usecols=cols);D["equity"]=D[w] if isinstance(w,str) else D[list(w)].sum(axis=1)
  assert len(D)==D.drop_duplicates([key,"offset","capital","stress","policy","date"]).shape[0]
  old=pd.read_csv(a.root/n/"paired.csv");old=old[old.window=="all"]
  group=[key,"offset","capital","stress"]
  for k,g in D.groupby(group,sort=False):
   prod,off,cap,stress=k;paths={p:x.sort_values("date").set_index("date") for p,x in g.groupby("policy")}
   for c in cands:
    A=paths[c];aa=A.ret.to_numpy();fee_a=A.fees.to_numpy()/(A.nav.to_numpy()/(1+aa));a_net=np.log1p(aa);a_gross=np.log1p(aa+fee_a)
    for b in controls:
     if b==c:continue
     B=paths[b];assert A.index.equals(B.index)
     bb=B.ret.to_numpy();fee_b=B.fees.to_numpy()/(B.nav.to_numpy()/(1+bb))
     delta=a_net-np.log1p(bb);gross=a_gross-np.log1p(bb+fee_b);cost=delta-gross
     net,nt,nlo,nhi=agg(delta,A.index);gr,gt,glo,ghi=agg(gross,A.index)
     assert abs(net-gr-cost.sum())<1e-10
     if c==cands[0]:
      z=old[(old[key]==prod)&(old.offset==off)&(old.capital==cap)&(old.stress==stress)&(old.control==b)]
      assert len(z)==1 and abs(net-float(z.log_alpha.iloc[0]))<1e-10;matches+=1
     T.append(dict(study=num,product=prod,offset=off,capital=cap,stress=stress,candidate=c,control=b,days=len(A),net=net,gross_accounting=gr,fee_effect=cost.sum(),net_trim=nt,gross_trim=gt,net_ci_lo=nlo,gross_ci_lo=glo,net_ci_hi=nhi,gross_ci_hi=ghi,exposure_delta=float((A.equity-B.equity).mean()),exposure_a=float(A.equity.mean()),exposure_b=float(B.equity.mean()),fee_a=float(A.fees.sum()/cap),fee_b=float(B.fees.sum()/cap)))
     rows+=len(A)
  audit.append(dict(study=num,source_days=len(D),source_sha=hashlib.sha256(src.read_bytes()).hexdigest()))
  print(num,len(T),rows,flush=True)
 Q=pd.DataFrame(T);Q["net_pos"]=Q.net>0;Q["gross_pos"]=Q.gross_accounting>0;Q["rescued"]=(Q.net<=0)&(Q.gross_accounting>0);Q["net_ci"]=Q.net_ci_lo>0;Q["gross_ci"]=Q.gross_ci_lo>0;Q["net_trim_pos"]=Q.net_trim>0;Q["gross_trim_pos"]=Q.gross_trim>0
 S=Q.groupby(["study","product","candidate","control"]).agg(paths=("net","size"),median_net=("net","median"),median_gross=("gross_accounting","median"),median_fee_effect=("fee_effect","median"),median_exposure_delta=("exposure_delta","median"),net_positive=("net_pos","sum"),gross_positive=("gross_pos","sum"),rescued=("rescued","sum"),net_ci=("net_ci","sum"),gross_ci=("gross_ci","sum"),net_trim=("net_trim_pos","sum"),gross_trim=("gross_trim_pos","sum")).reset_index()
 Q.to_csv(a.out/"paired_attribution.csv",index=False);S.to_csv(a.out/"summary.csv",index=False);pd.DataFrame(audit).to_csv(a.out/"source_audit.csv",index=False)
 proof=dict(pairs=len(Q),matched_daily_rows=rows,previous_primary_pair_exact=matches,accounting_addback_not_executable=True,selected_secondary_exploratory=True);(a.out/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
 print(S[(S.study=="548")&(S["product"]=="MO")&(S.candidate.isin(["har_iv_fallback","har_matched"]))].round(5).to_string(index=False))
if __name__=="__main__":main()
