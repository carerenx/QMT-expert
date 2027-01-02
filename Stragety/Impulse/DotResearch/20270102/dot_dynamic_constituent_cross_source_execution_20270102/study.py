from pathlib import Path
import json,lzma,hashlib,io
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_dynamic_constituent_cross_source_execution_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102';W=D/'dot_historical_constituent_true_5m_execution_20270102';A=D/'dot_historical_constituent_true_5m_audit_20270102';H=R/'research/dot_dynamic_constituent_independent_execution_20270102'
protocol=dict(scope='Same date, group, actual target sequence, capital, cost, policy paired independently sourced windows. Windows true 5m and HF true 1m aggregated to 5m; both frozen. Compare strict source group and one-tick sensitivity separately; Windows quality whole scheduled+retry vs HF scheduled plus held retry, separate. No variants tuned. Compare actual journal rows by ticker, side, clock and occurrence; full equality requires size, price, fee and cash same. Distinguish data disagreement from engine entitlement/payment convention, no claim source independence as temporal performance evidence. Chronologic verification and known actions separated.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
def read(d,n,**kw):
 p=d/n
 if p.exists():return pd.read_csv(p,**kw)
 m=json.loads((d/(n+'.manifest.json')).read_text());z=lzma.decompress(b''.join((d/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(z).hexdigest()==m['sha256'];return pd.read_csv(io.BytesIO(z),**kw)
K=['date','group','capital','scenario','policy','mode']
w=read(W,'summary.csv');w=w[w.fresh&w.settled&w.all_held_5m_marked].copy()
a=read(A,'matrix_manifest.csv');a['win_strict']=a.clean&(a.active_days==a.strict_days)
w=w.merge(a[['date','group','win_strict']],on=['date','group'],validate='many_to_one')
h=read(H,'rounds.csv');h=h[h.settled&h.all_held_5m_marked]
p=h.merge(w,on=K,suffixes=('_hf','_win'),validate='many_to_one');assert (p.picks_hf==p.picks_win).all()
p['delta']=p.ret_hf-p.ret_win;p['dd_delta']=p.marked_dd_hf-p.marked_dd_win;p['seats_equal']=p.firstseats_hf==p.firstseats_win;p['confirm_equal']=p.confirmed_hf==p.confirmed_win;p['no_corp']=(p.corp_hf==0)&(p.corp_win==0)
p.to_csv(O/'paired_paths.csv',index=False)
rows=[]
for key,U in p.groupby(['quality_mode','policy','mode','capital','scenario']):
 for c,Q in [('all',U),('both_strict',U[U.win_strict]),('both_strict_no_corp',U[U.win_strict&U.no_corp])]:
  if Q.empty:continue
  rows.append(dict(quality=key[0],policy=key[1],mode=key[2],capital=key[3],scenario=key[4],scope=c,dates=Q.date.nunique(),groups=len(Q),hf=Q.ret_hf.mean(),win=Q.ret_win.mean(),delta=Q.delta.mean(),max_abs_delta=Q.delta.abs().max(),max_abs_dd=Q.dd_delta.abs().max(),equal_return=int((Q.delta.abs()<1e-7).sum()),equal_seats=int(Q.seats_equal.sum()),equal_confirm=int(Q.confirm_equal.sum())))
pd.DataFrame(rows).to_csv(O/'paired_summary.csv',index=False)
# Same ticker/side, completed 5m order bar, within-bar ordinal. Two providers can produce different choices; preserve unmatched.
K2=K+['day','code','side','bar_end']
wo=read(W,'orders_local.csv',dtype={'code':str});wo['code']=wo.code.str.zfill(6)
ho=read(H,'orders.csv',dtype={'code':str});ho['code']=ho.code.str.zfill(6)
select=p[K+['quality_mode','win_strict','no_corp']].copy()
wo=wo.merge(select,on=K,validate='many_to_many')
ho=ho.merge(select,on=K+['quality_mode'],validate='many_to_one')
K3=K2+['quality_mode']
for df in [wo,ho]:df['n']=df.groupby(K3).cumcount()
x=ho.merge(wo,on=K3+['n'],how='outer',suffixes=('_hf','_win'),indicator=True,validate='one_to_one')
x['same_qty']=x.qty_hf==x.qty_win;x['same_price']=abs(x.price_hf-x.price_win)<1e-7;x['same_fee']=abs(x.fee_hf-x.fee_win)<1e-7;x['same_cash']=abs(x.cash_after_hf-x.cash_after_win)<1e-6
x.to_csv(O/'journal_pairs.csv',index=False)
g=x.groupby(K+['quality_mode']).agg(n_hf=('qty_hf','count'),n_win=('qty_win','count'),same_qty=('same_qty','sum'),same_price=('same_price','sum'),same_fee=('same_fee','sum'),same_cash=('same_cash','sum')).reset_index();g=g.merge(p[K+['quality_mode','win_strict','no_corp','delta','dd_delta']],on=K+['quality_mode'],how='outer',validate='one_to_one')
g.to_csv(O/'journal_summary.csv',index=False)
z=p.query("quality_mode=='strict' and policy=='base' and win_strict and no_corp")
j=x[(x.quality_mode=='strict')&(x.policy=='base')&x.win_strict_hf.fillna(x.win_strict_win)&x.no_corp_hf.fillna(x.no_corp_win)]
r=dict(paired_paths=len(p),strict_paths=int((p.quality_mode=='strict').sum()),strict_both_no_corp_base=len(z),strict_both_no_corp_base_dates=z.date.nunique(),base_return_equal=int((z.delta.abs()<1e-7).sum()),base_max_abs_ret=float(z.delta.abs().max()),base_max_abs_dd=float(z.dd_delta.abs().max()),base_seats_equal=int(z.seats_equal.sum()),order_rows=len(j),order_same_clock=int((j._merge=='both').sum()),order_qty_equal=int(j.same_qty.sum()),order_price_equal=int(j.same_price.sum()),order_cash_equal=int(j.same_cash.sum()))
(O/'result.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2));print(pd.DataFrame(rows).query("quality=='strict' and policy=='base' and capital==50000 and scenario=='joint'").to_string(index=False))
# Strict HF plus Windows regular sample is valuable for execution reconciliation, not a strict two-source price-quality certification.
for q in ['strict','tick']:
 U=p[p.quality_mode==q];J=x[x.quality_mode==q]
 r[q+'_compared_paths']=len(U);r[q+'_equal_return']=int((U.delta.abs()<1e-7).sum());r[q+'_max_abs_ret']=float(U.delta.abs().max());r[q+'_max_abs_dd']=float(U.dd_delta.abs().max());r[q+'_same_seats']=int(U.seats_equal.sum());r[q+'_orders']=len(J);r[q+'_same_clock']=int((J._merge=='both').sum());r[q+'_same_qty']=int(J.same_qty.sum());r[q+'_same_price']=int(J.same_price.sum());r[q+'_same_cash']=int(J.same_cash.sum())
C=read(H,'eligibility.csv').merge(a,on=['date','group'],validate='one_to_one');C.to_csv(O/'coverage_intersection.csv',index=False)
r['hf_strict_groups']=int(C.primary_eligible.sum());r['hf_strict_and_win_regular']=int((C.primary_eligible&C.clean).sum());r['hf_strict_and_win_strict']=int((C.primary_eligible&C.win_strict).sum())
for k,v in list(r.items()):
 if isinstance(v,float) and not np.isfinite(v):r[k]=None
(O/'result.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
