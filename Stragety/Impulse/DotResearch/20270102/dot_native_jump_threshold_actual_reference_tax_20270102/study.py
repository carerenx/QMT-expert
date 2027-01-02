from pathlib import Path
import sys,json,hashlib,tempfile,types,inspect,textwrap,time
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_jump_threshold_actual_reference_tax_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';Q0=R/'dot_native_actual_reference_repair_20270102'
protocol=dict(scope='integrated exact native 3 capitals × original/2.6% candidate with verified-source actual historic raw reference price and conservative dividend/bonus tax; all source close/status matches prior actual daily vs minute audit; no changes to original code or broker. Candidate threshold already selected from historical same-period result; not new independent validation.',reference='only matched actual traded stock price reference differences from full daily audit; ETF unchanged; patch actual 600570 bonus tax .06/share and confirmed omitted 601601 special .10 gross ×.8; keep conservative i+5 settlement originally used rather than imply exact dates for unverified holdings. Evaluate selected reference provider separately from modeled cash flows. Verify no account held 600030 at rights record date.',policy='original 2.5 vs 2.6, original dip -4% and all clocks/selection/guard unchanged; compare results to original before price corrections, use 3/5/2w.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while True:
 try:
  Q=pd.read_csv(Q0/'full_by_date.csv');D=pd.read_csv(Q0/'full_differences.csv',dtype={'code':str})
  if len(Q)==1437 and len(D)==Q.adjusted.sum():break
 except (FileNotFoundError,pd.errors.EmptyDataError,pd.errors.ParserError):pass
 time.sleep(30)
s=(R/'dot_v193_breadth_continuous_20270102/study.py').read_text(encoding='utf-8-sig').split("mapfile=R/")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_native_jump_threshold_actual_reference_tax_20270102'")
exec(compile(s,'native_setup','exec'),globals())
import rolling_core as rc,observation_core as oc,listing_core as lc
lc.LISTINGS[('000625','2021-07-01')]=(4,'2021-07-01')
orig=rc.observe;raw=textwrap.dedent(inspect.getsource(orig));assert raw.count('short_move>.025')==1
raw=raw.replace('short_move>.025','short_move>jump_threshold');scope=oc.__dict__.copy();scope['jump_threshold']=.025;exec(compile(raw,'isolated_fixed_jump_threshold','exec'),scope);rc.observe=scope['observe']
I=load('original',O);M=I.market;midx={c:k for k,c in enumerate(M.codes)};dates={str(x.date()):i for i,x in enumerate(M.days)};M.reference=M.reference.copy()
for v in D.itertuples():
 j=dates[v.day];k=midx[v.code];assert abs(M.reference[j,k]-v.native)<1e-8;M.reference[j,k]=v.source
M.adjusted=pd.DataFrame(M.close/M.reference).cumprod();M.div=M.div.copy()
j=dates['2022-08-18'];k=midx['600570'];assert abs(M.div[j,k]-.08)<1e-10 and M.split[j,k]==1.3;M.div[j,k]-=.06
j=dates['2021-06-30'];k=midx['601601'];assert abs(M.div[j,k]-.96)<1e-10;M.div[j,k]+=.08
rows=[];issues=[];entries=[];rights=[]
for capital in [20000,30000,50000]:
 for label,threshold in [('base',.025),('strict',.026)]:
   scope['jump_threshold']=threshold;out=O/(str(capital)+'_'+label);out.mkdir(exist_ok=True)
   try:
    with tempfile.TemporaryDirectory(dir=out) as tmp:
      q=Path(tmp).resolve();assert q.is_relative_to(out.resolve());frames=simulate(q/'account.db',M,'strict','2021-01-06',capital=capital)
   except (AssertionError,ValueError,KeyError,IndexError) as ex:
    issues.append(dict(capital=capital,label=label,error=str(ex)));print('blocked',issues[-1],flush=True);continue
   for n,v in frames.items():v.to_csv(out/(n+'.csv'),index=False)
   x=frames['daily'];N=frames['minutes'];F=frames['fills'];F['date']=F.date.astype(str);holding=F[(F.code=='600030')&(F.date<='2022-01-18')]
   # Original 600030 no fills, if corrected reference changes prior holdings require separate rights treatment.
   rights.append(dict(capital=capital,label=label,prior_rights_stock_fills=len(holding),net_qty=int(holding.qty.sum())))
   assert not len(holding) or holding.qty.sum()==0
   old=R/'dot_pulse_capital_replay_20270102'/str(capital) if label=='base' else R/('dot_native_fixed_threshold_neighborhood_20270102' if capital==50000 else 'dot_native_jump_threshold_multicap_20270102')/(str(capital)+'_jump_strict')
   B=pd.read_csv(old/'daily.csv');N0=pd.read_csv(old/'minutes.csv');assert x.day.tolist()==B.day.tolist()
   for pe,mask in [('all',np.ones(len(x),bool)),('early',x.day<'2024-01-01'),('recent',x.day>='2024-01-01')]:
    z=np.flatnonzero(mask);v=np.r_[capital if z[0]==0 else x.nav.iloc[z[0]-1],x.nav.iloc[z]];b=np.r_[capital if z[0]==0 else B.nav.iloc[z[0]-1],B.nav.iloc[z]]
    rows.append(dict(capital=capital,label=label,period=pe,days=len(z),annual=(v[-1]/v[0])**(252/len(z))-1,original_reference_annual=(b[-1]/b[0])**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),original_reference_dd=(b/np.maximum.accumulate(b)-1).min(),mode_changed=int((N['mode'][mask]!=N0['mode'][mask]).sum()),picks_changed=int((N.picks.fillna('')[mask]!=N0.picks.fillna('')[mask]).sum()),end_nav=v[-1],old_end_nav=b[-1]))
   fresh=N[((N['mode']=='dip')&(N.left==11))|((N['mode']=='jump')&(N.left==2))]
   entries += [dict(capital=capital,label=label,date=r.day,mode=r.mode,picks=r.picks) for r in fresh.itertuples()]
   pd.DataFrame(rows).to_csv(O/'summary.csv',index=False);pd.DataFrame(entries).to_csv(O/'entries.csv',index=False);print('corrected',capital,label,x.nav.iloc[-1],flush=True)
pd.DataFrame(rights).to_csv(O/'rights_check.csv',index=False);(O/'issues.json').write_text(json.dumps(issues,indent=2))
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names}
(O/'result.json').write_text(json.dumps(dict(planned=6,complete=len(rows)//3,ref_differences=len(D),source_sha=hashlib.sha256((Q0/'full_differences.csv').read_bytes()).hexdigest(),code_hashes=hashes),indent=2));print(pd.DataFrame(rows).query("period=='all'").round(5).to_string(index=False),flush=True)

