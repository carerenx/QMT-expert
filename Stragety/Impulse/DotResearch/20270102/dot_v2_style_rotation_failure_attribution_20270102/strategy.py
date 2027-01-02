"""Study524: exact fee-inclusive performance attribution for state style candidates."""
from pathlib import Path
import argparse,hashlib,json,importlib.util
import numpy as np,pandas as pd
S=[
(509,"dot_v2_etf_share_creation_absorption_rotation_20270102","absorb","source","slip","equal","passive300","passive500","lagged","inverse"),
(511,"dot_v2_multi_issuer_etf_flow_consensus_rotation_20270102","absorb","source","slip","equal","passive300","passive500","lagged","inverse"),
(515,"dot_v2_account_opening_sentiment_style_rotation_20270102","absorb","source","slip","equal","passive300","passive500","lagged","inverse"),
(518,"dot_v2_ipo_supply_pressure_style_rotation_20270102","absorb","source","slip","equal","passive300","passive500","lagged","inverse"),
(520,"dot_v2_float_turnover_velocity_rotation_20270102","absorb","source","slip","equal","passive300","passive500","lagged","inverse"),
(521,"dot_v2_online_conditional_style_premium_20270102","adaptive","source","slip","equal_hold","large75_hold","risk_parity","blind","inverse"),
(522,"dot_v2_relative_option_pressure_rotation_20270102","mapped","sample","pressure","equal","first_hold","second_hold","lagged","inverse"),
(523,"dot_v2_option_turnover_price_pressure_20270102","mapped","sample","pressure","equal","first_hold","second_hold","lagged","inverse")]
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");A=[];B=[];M=[];N=0;E=0
 for num,name,cand,period_col,cost_col,*controls in S:
  src=r/name;daily=src/"daily.csv";prior=pd.read_csv(src/"paired.csv");cols=[period_col,"offset","capital",cost_col,"policy","date","nav","ret","fees","gross_turn"]
  d=pd.read_csv(daily,usecols=cols);d=d[d.policy.isin([cand]+controls)];M.append(dict(study=num,path=name+"/daily.csv",bytes=daily.stat().st_size,sha256=sha(daily),rows=len(d),paired_sha=sha(src/"paired.csv")))
  for key,g in d.groupby([period_col,"offset","capital",cost_col]):
   sample,offset,cap,cost=key;c=g[g.policy==cand].set_index("date").sort_index();assert len(c)>0 and c.index.is_unique
   prev=c.nav/(1+c.ret);np.testing.assert_allclose(prev,np.r_[cap,c.nav.iloc[:-1]],rtol=1e-9,atol=1e-7)
   cr=c.ret+c.fees/prev
   for ctl in controls:
    b=g[g.policy==ctl].set_index("date").sort_index()
    if not len(b):continue # 521 recent proxy omits selected controls
    assert c.index.equals(b.index);bp=b.nav/(1+b.ret);np.testing.assert_allclose(bp,np.r_[cap,b.nav.iloc[:-1]],rtol=1e-9,atol=1e-7);br=b.ret+b.fees/bp
    net=np.log1p(c.ret)-np.log1p(b.ret);add=np.log1p(cr)-np.log1p(br);drag=(np.log1p(c.ret)-np.log1p(cr))-(np.log1p(b.ret)-np.log1p(br));err=float(np.max(abs(net-(add+drag))));assert err<1e-12;E=max(E,err);N+=len(net)
    k=prior[(prior[period_col]==sample)&(prior.offset==offset)&(prior.capital==cap)&(prior[cost_col]==cost)&(prior.control==ctl)&(prior.window=="all")];assert len(k)==1
    assert abs(net.sum()-float(k.log_alpha.iloc[0]))<1e-9,(num,key,ctl,net.sum(),k.log_alpha.iloc[0])
    nm=z.pair(c.ret,b.ret);gm=z.pair(cr,br);K=dict(study=num,sample=sample,offset=offset,capital=cap,cost=str(cost),control=ctl,net_log_alpha=float(net.sum()),fee_addback_log_alpha=float(add.sum()),differential_fee_drag=float(drag.sum()),net_trim3=nm["trim3"],addback_trim3=gm["trim3"],net_lo=nm["lo"],addback_lo=gm["lo"],candidate_fees=float(c.fees.sum()/cap),control_fees=float(b.fees.sum()/cap),candidate_turn=float(c.gross_turn.sum()/cap),control_turn=float(b.gross_turn.sum()/cap),rows=len(net));A.append(K)
    month=pd.DataFrame(dict(net=net,fee_addback=add,fee_drag=drag)).groupby(net.index.str[:7]).sum()
    for dt,q in month.iterrows():B.append(dict(study=num,sample=sample,offset=offset,capital=cap,cost=str(cost),control=ctl,month=dt,**q.to_dict()))
  print(num,len(A),flush=True)
 a=pd.DataFrame(A);b=pd.DataFrame(B);T=[]
 for key,g in a.groupby(["study","sample","capital","cost","control"]):
  T.append(dict(zip(["study","sample","capital","cost","control"],key))|dict(pairs=len(g),median_net=g.net_log_alpha.median(),median_addback=g.fee_addback_log_alpha.median(),median_drag=g.differential_fee_drag.median(),net_positive=int((g.net_log_alpha>0).sum()),addback_positive=int((g.fee_addback_log_alpha>0).sum()),fee_rescue=int(((g.net_log_alpha<=0)&(g.fee_addback_log_alpha>0)).sum()),net_ci=int((g.net_lo>0).sum()),addback_ci=int((g.addback_lo>0).sum()),net_trim=int((g.net_trim3>0).sum()),addback_trim=int((g.addback_trim3>0).sum())))
 t=pd.DataFrame(T);a.to_csv(o/"pairs.csv",index=False);b.to_csv(o/"monthly_attribution.csv",index=False);t.to_csv(o/"summary.csv",index=False);pd.DataFrame(M).to_csv(o/"source_manifest.csv",index=False);proof=dict(studies=len(S),pairs=len(a),matched_daily_rows=N,max_identity_error=E,prior_paired_exact=True,fee_addback_not_frictionless=True,does_not_remove_adverse_fill_price_or_replay_cash=True);(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()

