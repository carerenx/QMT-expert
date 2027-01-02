from pathlib import Path
import pandas as pd,numpy as np,json,re,hashlib,subprocess,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_original_pool_historical_provenance_20270102';O.mkdir(exist_ok=True);P=R.parent.parent/'Stragety'/'Impulse'/'main_data.py';s=P.read_text(encoding='utf-8-sig');codes=re.search(r'STOCKS = """(.*?)"""\.split',s,re.S)[1].split();M=pd.read_csv(R/'v157/members.csv',dtype=str).original.dropna().tolist();assert len(codes)==108 and len(M)==105
exclude=sorted(set(codes)-set(M));assert exclude==['000977','600745','600837']
D=pd.read_csv(R/'v64/data/audit.csv',dtype={'code':str});D=D[D.code.isin(codes)];D.to_csv(O/'universe_full_period_quality.csv',index=False);assert set(D[D.accepted].code)==set(M)
# Existing historical source provider used future full-interval complete data gate. Retain source hash and first repository introduction.
repo=R.parent.parent;g=['git','-C',str(repo),'-c','safe.directory=C:/01MyProject/QMT-expert'];log=subprocess.check_output(g+['log','--format=%H %aI %s','--follow','--','Stragety/Impulse/main_data.py'],text=True,encoding='utf8').splitlines();assert log
first=log[-1].split()[0];orig=subprocess.check_output(g+['show',first+':Stragety/Impulse/main_data.py']);origcodes=re.search(r'STOCKS = """(.*?)"""\.split',orig.decode('utf-8-sig'),re.S)[1].split();assert origcodes==codes
proof=dict(source='Stragety/Impulse/main_data.py',source_sha=hashlib.sha256(P.read_bytes()).hexdigest(),first_git_introduction=log[-1],original_list_sha=hashlib.sha256(orig).hexdigest(),listed=108,accepted=105,excluded=exclude,full_period='2020-01-01–2026-08-06',preperiod_list_evidence='not found in Git history of this file; no claim nobody had earlier private list')
(O/'provenance.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf8')
# Score screen only: same prior20 reference returns and liquidity/ST; compare to actual original five frozen targets.
A=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz');D0=A['dates'].tolist();C=A['codes'].tolist();ci={x:j for j,x in enumerate(C)};di={d:j for j,d in enumerate(D0)}
cl=A['close'];ref=A['preclose'];trade=A['trade'];st=A['st'];amount=A['amount'];vol=A['volume'];hi=A['high'];lo=A['low'];op=A['open']
def sym(c):return ('sh.' if c.startswith('6') else 'sz.')+c
K=repo/'Stragety'/'Impulse'/'DotResearch'/'20270102'/'dot_pulse_capital_minimum_viability_20270102'/'lot_cost_local.csv';T=pd.read_csv(K,dtype={'code':str});assert len(T)==400
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
raw={};manifest=[]
for c in exclude:
 p=R/'v64/raw'/(c+'.pq')
 if p.exists():
  V=pq.ParquetFile(p).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();V['date']=V.timestamp.dt.strftime('%Y-%m-%d');V['clock']=V.timestamp.dt.strftime('%H:%M');raw[c]=V[V.date.isin(T.date)].copy();manifest.append(dict(code=c,bytes=p.stat().st_size,sha=hashlib.file_digest(p.open('rb'),'sha256').hexdigest(),observed_dates=raw[c].date.nunique()))
(O/'raw_manifest.json').write_text(json.dumps(manifest,indent=2))
expected=[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 09:30','2020-01-01 11:30',freq='min')]+[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 13:01','2020-01-01 15:00',freq='min')]
out=[]
for (date,mode,cohort),W in T.groupby(['date','mode','cohort']):
 j=di[date];idx=[ci[sym(c)] for c in W.code];q=cl[j-20:j];r=ref[j-20:j];valid=np.isfinite(q)&np.isfinite(r)&(q>0)&(r>0)&((trade[j-20:j]==1)|((trade[j-20:j]==0)&(abs(q/r-1)<1e-7)));ok=valid.all(0)&np.isfinite(amount[j-20:j]).all(0)&(np.nanmedian(amount[j-20:j],axis=0)>=1e8)&(st[j]==0)&np.isfinite(ref[j])&(ref[j]>0)
 with np.errstate(invalid='ignore',divide='ignore'):rr=np.log(q.astype(float)/r.astype(float));score=np.std(rr,axis=0,ddof=1) if mode=='dip' else rr[:10].sum(0)
 threshold=float(np.min(score[idx]));ordered=bool(np.all(np.diff(score[idx])<=1e-8));assert np.isfinite(threshold)
 for c in exclude:
  k=ci[sym(c)];candidate_score=float(score[k]);higher=bool(ok[k] and np.isfinite(candidate_score) and candidate_score>threshold+1e-10)
  v=raw[c][raw[c].date==date].sort_values('timestamp') if c in raw else pd.DataFrame();qvalid=False;actual_p=actual_vol=pe=ve=ae=np.nan;known=False;eligible=False
  if len(v)==241 and v.clock.tolist()==expected and trade[j,k]==1:
   px=np.array([v.open.iloc[0],v.high.max(),v.low.min(),v.close.iloc[-1]]);b=np.array([op[j,k],hi[j,k],lo[j,k],cl[j,k]])
   pe=float(abs(px-b).max());ve=abs(v.volume.sum()/vol[j,k]-1);ae=abs(v.turnover.sum()/amount[j,k]-1);qvalid=pe<=.0051 and ve<=.01 and ae<=.01
   actual_p=float(v.close.iloc[30]);actual_vol=float(v.volume.iloc[26:31].sum());known=qvalid and np.isfinite(ref[j,k]) and ref[j,k]>0
   if known:eligible=bool(3<actual_p<90 and actual_vol>0 and abs(actual_p/ref[j,k]-1)<.093)
  out.append(dict(date=date,mode=mode,cohort=cohort,excluded_code=c,original_min_score=threshold,original_order_monotone=ordered,prior_eligible=bool(ok[k]),candidate_score=candidate_score,above_fifth_proxy=higher,minute_rows=len(v),actual_daily_verified=bool(qvalid),quote_known=bool(known),price=actual_p,volume=actual_vol,ref=ref[j,k],quote_eligible=eligible,possible_rank_disruption=higher and eligible,price_error=pe,volume_error=ve,amount_error=ae))
V=pd.DataFrame(out);V.to_csv(O/'excluded_rank_screen.csv',index=False)
S=V.groupby('excluded_code').agg(events=('date','size'),prior_eligible=('prior_eligible','sum'),above_fifth=('above_fifth_proxy','sum'),quote_known=('quote_known','sum'),possible_disruption=('possible_rank_disruption','sum')).reset_index()
S.to_csv(O/'summary.csv',index=False);print(S.to_string(index=False));print(V[V.possible_rank_disruption][['date','mode','excluded_code','original_min_score','candidate_score','price']].to_string(index=False))
r=dict(original_list=108,accepted=105,excluded=3,events=T.date.nunique(),original_rank_monotone_dates=V[V.original_order_monotone].date.nunique(),prior_rank_above_fifth=int(V.above_fifth_proxy.sum()),possible_disruption=int(V.possible_rank_disruption.sum()),disruption_dates=V[V.possible_rank_disruption].date.nunique(),unverified_high_rank=int((V.above_fifth_proxy&~V.quote_known).sum()))
(O/'result.json').write_text(json.dumps(r,indent=2));print(r)
