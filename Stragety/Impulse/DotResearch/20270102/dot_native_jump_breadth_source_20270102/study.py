from pathlib import Path
import pandas as pd,numpy as np,sys,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_jump_breadth_source_20270102';U=R/'dot_all_monthly_universe_20270102';man=json.loads((O/'source_manifest.json').read_text());A=np.load(U/'raw_daily.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));raw={k:A[k] for k in ['open','high','low','close','valid']};AC=Z['adj_close'];seg=Z['segment'];fixed=A['fixed'];ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);etf=ns['F']['510300'].reindex(d);out=[]
for x in man:
 p=O/'raw'/(x['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256'];q=pd.read_csv(p,dtype={'isST':str,'tradestatus':str,'code':str});q=q[q.code.isin(cm)];day=pd.Timestamp(x['date']);j=d.get_loc(day);k=np.array([cm[c] for c in q.code]);t=q.tradestatus.eq('1').to_numpy();v=raw['valid'][j,k];a=q[['open','high','low','close']].to_numpy(float);z=np.stack([raw[f][j,k] for f in ['open','high','low','close']],axis=1);m=t&v&(abs(a-z).max(axis=1)<.005);q0=m&q.isST.eq('0').to_numpy();f=dict(date=x['signal'],prior=x['date'],mapped=len(q),traded=int(t.sum()),matches=int(m.sum()),eligible=int(q0.sum()))
 for h in [5,10,20,60,120]:
  if j<h:continue
  r=AC[j,k]/AC[j-h,k]-1;z=q0&np.isfinite(r)&(seg[j,k]==seg[j-h,k]);f[f'n{h}']=int(z.sum());f[f'up{h}']=float((r[z]>0).mean());f[f'fixed_up{h}']=float((r[z&fixed[k]]>0).mean());f[f'med{h}']=float(np.median(r[z]));f[f'etf{h}']=float(etf.adj.iloc[j]/etf.adj.iloc[j-h]-1)
 f['etf_drawdown60']=float(etf.adj.iloc[j]/etf.adj.iloc[j-59:j+1].max()-1);out.append(f)
F=pd.DataFrame(out);F.to_csv(O/'features.csv',index=False);assert len(F)==37
E=pd.read_csv(R/'dot_v193_breadth_continuous_20270102'/'episode_aggregate.csv');E=E[(E['mode']=='jump')&(E.policy=='base')].merge(F,left_on='day',right_on='date',validate='many_to_one');assert len(E)==74
# Fixed ex-ante coarse economic hypotheses: rising market trend, deeply depressed rebound, broad mature advance, index-stock disagreement.
masks=dict(etf20_positive=E.etf20>0,etf60_positive=E.etf60>0,etf120_positive=E.etf120>0,deep_drawdown60=E.etf_drawdown60<=-.1,breadth20_positive=E.up20>=.6,breadth60_positive=E.up60>=.6,breadth20_depressed=E.up20<=.4,breadth60_depressed=E.up60<=.4,down60_rebound=(E.etf60<0)&(E.etf5>0),broad_rising60=(E.etf60>0)&(E.up60>=.6),up20_narrow=(E.etf20>0)&(E.up20<.5),down20_broad=(E.etf20<0)&(E.up20>.5))
for name,v in masks.items():E[name]=v
S=[];G=[]
for cap,W in E.groupby('capital'):
 for per,V in [('early',W[W.day<'2024-01-01']),('recent',W[W.day>='2024-01-01']),('all',W)]:
  for name in masks:
   for yes in [True,False]:
    flag=V[name]==yes;x=V.net.to_numpy()*flag.to_numpy();delta=x-V.net.to_numpy()*flag.mean();y=V.loc[flag,'net'];G.append(dict(capital=cap,period=per,policy=name,kept=yes,events=len(V),selected=int(flag.sum()),net=y.mean(),median=y.median(),net_trim3=np.sort(y)[:-3].mean() if len(y)>3 else np.nan,matched_risk=float(delta.mean()),trim3_matched=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan))
E.to_csv(O/'event_aggregate.csv',index=False);pd.DataFrame(G).to_csv(O/'regime_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(events=37,source_mapped=int(F.mapped.sum()),traded=int(F.traded.sum()),exact=int(F.matches.sum()),accounts=len(E),hypotheses=len(masks),method='prior-day actual membership, ETF and stock horizon; native account stage diagnostic only, not suppressed-order replay'),indent=2))
print(pd.DataFrame(G).query("capital==50000 and period=='all'").to_string(index=False,float_format=lambda z:f'{z:.4f}'),flush=True)

