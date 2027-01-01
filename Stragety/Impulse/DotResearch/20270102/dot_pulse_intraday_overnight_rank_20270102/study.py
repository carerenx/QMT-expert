from pathlib import Path
import hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_intraday_overnight_rank_20270102';O.mkdir(exist_ok=True);p=R/'dot_zero_lot_rescue_external_20270102/generated.py'
s=p.read_text(encoding='utf8').replace("OUT=ROOT/'dot_zero_lot_rescue_external_20270102'","OUT=ROOT/'dot_pulse_intraday_overnight_rank_20270102'")
# Same prior20 observations, same eligible set, compare volatility decomposition rather than overall volatility.
old="columns=['timestamp','close','volume','turnover']";assert s.count(old)==1;s=s.replace(old,"columns=['timestamp','open','close','volume','turnover']")
old="R=np.log(close/ref);assert np.isfinite(R).all()";assert s.count(old)==1;s=s.replace(old,"R=np.log(close/ref);opening=t['open'].to_numpy().reshape(-1,241)[:,0];opening=opening.round(2) if c!='510300' else opening;assert np.isfinite(opening).all() and (opening>0).all();night=np.log(opening/ref);dayret=np.log(close/opening);assert np.max(abs(R-night-dayret))<1e-10")
old="adj=np.cumprod(close/ref),ref=ref)";assert s.count(old)==1;s=s.replace(old,"adj=np.cumprod(close/ref),ref=ref,intraday=pd.Series(dayret).rolling(20).std().shift(1).to_numpy(),overnight=pd.Series(night).rolling(20).std().shift(1).to_numpy())")
old="dn,up))";assert s.count(old)==1;s=s.replace(old,"dn,up,a['intraday'][j],a['overnight'][j]))")
old="""  for capital in [20000,30000]:
   for variant,ii in [('base',base),('zero_rescue',base)]:""";new="""  intraday=np.array(sorted(ix,key=lambda k:(-z[k,6],codes[k]))[:5]);overnight=np.array(sorted(ix,key=lambda k:(-z[k,7],codes[k]))[:5])
  for capital in [30000,50000]:
   for variant,ii in [('base',base),('intraday',intraday),('overnight',overnight)]:"""
assert s.count(old)==1;s=s.replace(old,new)
s=s.replace("mean_price=float(np.mean(z[ii,2]))","mean_price=float(np.mean(z[ii,2])),mean_daily_vol=float(np.mean(z[ii,1])),mean_intra_vol=float(np.mean(z[ii,6])),mean_overnight_vol=float(np.mean(z[ii,7])),changed=5-len(set(ii)&set(base))")
(O/'protocol.json').write_text(json.dumps(dict(scope='old 19 qualified acute dips, seven nonoverlapping fixed historical pools of 972, 3w/5w, normal and half liquidity actual minute simulator, actual stock intraday OHLC/trade volumes; same native 12 day/refill and eligibility; no parameter tuning',arms='baseline total log close/reference volatility 20 sessions, high day volatility (log close / actual first minute open), high overnight (log first minute open / previous native ex-reference), only past20 complete actual bars before signal. Note source reference discrepancies in overnight and raw eligibility; preserve original reference for comparison until official full reference audit. Do not treat old 19 events as independent test after repeated research.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');(O/'source.json').write_text(hashlib.sha256(p.read_bytes()).hexdigest());exec(compile(s,'frozen_intraday_overnight_rank','exec'),globals())

