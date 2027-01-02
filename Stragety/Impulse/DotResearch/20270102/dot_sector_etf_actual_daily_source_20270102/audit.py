from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,re
from io import StringIO
R=Path.cwd();O=R/'research/dot_sector_etf_actual_daily_source_20270102';cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());A=pd.read_csv(O/'daily_raw.csv',dtype={'code':str});codes=['512000','512480','512170','512660','512690','512800']
# Issuer documents, including direct contradictory audited annual report.
proof=[
('512000','2025-08-01','2025-08-04',2.,0.,'',True,'https://www.sse.com.cn/disclosure/fund/announcement/c/new/2025-07-29/512000_20250729_PP6C.pdf','issuer notice exact 1:2 next ex date'),
('512170','2021-02-24','2021-02-25',3.,0.,'',True,'https://www.sse.com.cn/disclosure/fund/announcement/c/2021-02-25/512170_20210225_1.pdf','issuer result & interim confirm 3:1 units and resume'),
('512480','2021-03-26','2021-03-29',2.,0.,'',True,'https://www.sse.com.cn/disclosure/fund/announcement/c/new/2021-08-31/512480_20210831_1_iEpxMOQa.pdf','issuer interim actual 1:2 and March26 clearing'),
('512480','2026-07-02','2026-07-03',2.,0.,'',True,'https://www.kysec.cn/uploadfile/2026/0701/1782885319259946.pdf','issuer-authored notice 1:2 ex date, reproduced by broker'),
('512690','2021-05-14','2021-05-17',2.,0.,'',True,'https://pdf.dfcfw.com/pdf/H2_AN202105171492198104_1.pdf','issuer result exact units and resume May17'),
('512690','2021-12-30','2021-12-31',1.,.35,'2022-01-06',True,'https://pdf.dfcfw.com/pdf/H2_AN202112291537271726_1.pdf','issuer declared 3.50 per10 payable Jan6'),
('512800','2025-07-04','2025-07-07',2.,0.,'',True,'https://www.sse.com.cn/disclosure/fund/announcement/c/new/2025-07-07/512800_20250707_PJ9L.pdf','issuer result reconciles 6.955b to13.910b exact 2'),
('512660','2021-06-24','2021-06-24',4.,0.,'',False,'https://st.gtfund.com/report_root/2022/03/%E5%9B%BD%E6%B3%B0%E4%B8%AD%E8%AF%81%E5%86%9B%E5%B7%A5%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%912021%E5%B9%B4%E5%B9%B4%E5%BA%A6%E6%8A%A5%E5%91%8A.pdf#page=85','REJECT vendor: issuer annual section10 explicit no split, start7,995,079,995+38,824,000,000-38,667,000,000=8,152,079,995 end; raw trade no reference discontinuity')
]
P=pd.DataFrame(proof,columns=['code','accounting_date','effective','split','cash','payment','accepted','issuer_url','proof']);P.to_csv(O/'issuer_actions_verified.csv',index=False)
vendor=[]
for c in codes:
 html=(O/'raw'/f'{c}_actions.html').read_text(encoding='utf8')
 for t in pd.read_html(StringIO(html)):
  if '拆分折算日' in t.columns:
   for x in t.itertuples(index=False,name=None):
    if re.match(r'^\d{4}-\d{2}-\d{2}$',str(x[1])):vendor.append(dict(code=c,type='split',date=x[1],ratio=float(str(x[3]).split(':')[1]),cash=np.nan,payment=''))
  if '除息日' in t.columns:
   for x in t.itertuples(index=False,name=None):
    if re.match(r'^\d{4}-\d{2}-\d{2}$',str(x[2])):vendor.append(dict(code=c,type='cash',date=x[2],ratio=1.,cash=float(re.search(r'现金([0-9.]+)元',str(x[3])).group(1))/10,payment=x[4]))
V=pd.DataFrame(vendor);V.to_csv(O/'vendor_parsed_actions.csv',index=False);assert len(V)==8
assert set(V[V.type=='split'].date)==set(P[P.split>1].accounting_date)
out=[];qa=[];acts=[];missing=[]
for c in codes:
 T=A[A.code==c].sort_values('date').copy();assert T.date.is_unique and len(T)>1690
 assert set(T.date)<=set(cal)
 for d in sorted(set(cal)-set(T.date)):
  proof0=P[(P.code==c)&(P.accounting_date==d)&P.accepted];assert len(proof0)==1;missing.append(dict(code=c,date=d,reason='issuer split nontrading session',issuer_url=proof0.iloc[0].issuer_url))
 T['implied']=T.amount/(100*T.volume_lot);assert ((T.implied>=T.low*.99)&(T.implied<=T.high*1.01)).all()
 p=T.close.shift(1);T['split']=1.;T['cash']=0.;T['payment']=''
 for z in P[P.code==c].itertuples():
  ix=T.index[T.date==z.effective];assert len(ix)==1;i=ix[0];before=float(p.loc[i]);op=float(T.loc[i,'open']);cl=float(T.loc[i,'close']);rr=op/((before-z.cash)/z.split)-1
  if z.accepted:T.loc[i,'split']=z.split;T.loc[i,'cash']=z.cash;T.loc[i,'payment']=z.payment;assert abs(rr)<.11,(z,rr)
  else:assert abs(op/before-1)<.11 and abs(rr)>1.0
  acts.append(dict(code=c,effective=z.effective,accepted=z.accepted,prev_close=before,open=op,raw_gap=op/before-1,source_action_sim_gap=rr,actual_accepted_gap=rr if z.accepted else op/before-1))
 T['prev_raw']=p;T['reference']=(p-T.cash)/T.split;T['normalized_open_gap']=T.open/T.reference-1;T['economic_return']=(T.close*T.split+T.cash)/p-1;T['reference_return']=T.close/T.reference-1
 assert (T.normalized_open_gap.dropna().abs()<.115).all();assert (T.reference_return.dropna().abs()<.115).all()
 T['signal_index']=(1+T.economic_return.fillna(0)).cumprod()
 T['market_ref_index']=(1+T.reference_return.fillna(0)).cumprod()
 out.append(T)
 qa.append(dict(code=c,days=len(T),missing=len(cal)-len(T),actual_turnover_amount_in_range=len(T),median_amount=T.amount.median(),raw_gap_gt11_5=(abs(T.open/p-1)>.115).sum(),normalized_gap_gt11_5=(abs(T.normalized_open_gap)>.115).sum(),accepted_actions=int(P[(P.code==c)&P.accepted].shape[0]),rejected_vendor=int(P[(P.code==c)&~P.accepted].shape[0]),economic_total_return=T.signal_index.iloc[-1]-1))
Q=pd.concat(out);Q.to_csv(O/'adjusted_daily.csv',index=False);pd.DataFrame(qa).to_csv(O/'quality.csv',index=False);pd.DataFrame(acts).to_csv(O/'action_reconciliation.csv',index=False);pd.DataFrame(missing).to_csv(O/'missing_sessions.csv',index=False)
result=json.loads((O/'result.json').read_text());result.update(dict(accepted_actions=int(P.accepted.sum()),rejected_vendor=int((~P.accepted).sum()),missing_sessions=len(missing),turnover_range_pass=len(A),price_gaps_resolved=int(sum(x['raw_gap_gt11_5'] for x in qa)),adjusted_open_gap_disputes=0));(O/'result.json').write_text(json.dumps(result,indent=2))
print(pd.DataFrame(qa).to_string(index=False));print(pd.DataFrame(acts).round(5).to_string(index=False),flush=True)

