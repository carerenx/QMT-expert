from pathlib import Path
import hashlib,json,time,tempfile,sys
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_actual_reference_repair_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102';BASE=R/'dot_pulse_capital_replay_20270102'
s=(R/'dot_v193_breadth_continuous_20270102/study.py').read_text(encoding='utf-8-sig').split("mapfile=R/")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_native_actual_reference_repair_20270102'")
exec(compile(s,'native_setup','exec'),globals())
I=load('original',O);M=I.market;C=M.codes;d=M.days.strftime('%Y-%m-%d').tolist();mi={c:k for k,c in enumerate(C)};ci={('sh.' if c.startswith('6') else 'sz.')+c:c for c in C[1:]}
protocol=dict(source='BaoStock unadjusted actual preclose; match source close and native minute session trade status before using; retain all original corporate action inventory and cash flows, ETF reference unchanged',compare='cent-round native vs actual reference, reference > 0.01 difference separately; no source status/close mismatch repair; conservative reference replacement only verified traded rows; compare native realized signal, target selection, exact fills; no production changes')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
def compare(manifest,apply=False):
    meta={x['date']:x for x in json.loads(manifest.read_text())};rows=[];diff=[];new=M.reference.copy()
    for j,day in enumerate(d):
        if day not in meta:continue
        z=meta[day];p=R/z['path'];b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==z['sha256']
        T=pd.read_csv(p,dtype={'code':str,'tradestatus':str});T=T[T.code.isin(ci)].copy();T['native']=T.code.map(ci);assert T.native.is_unique
        counts=dict(day=day,source_rows=len(T),native_rows=len(C)-1,matched=0,status_conflict=0,close_conflict=0,missing=len(C)-1-len(T),bad_reference=0,adjusted=0,adjusted_1cent=0,adjusted_gt1cent=0,adjusted_5bp=0)
        for r in T.itertuples():
            c=r.native;k=mi[c];traded=bool(I.marks[c]['full_volume'][j]>0);source=r.tradestatus=='1'
            if traded!=source:counts['status_conflict']+=1;continue
            if not np.isfinite(r.close) or abs(float(r.close)-M.close[j,k])>.005:counts['close_conflict']+=1;continue
            if not source:continue
            a=float(r.preclose);b=float(M.reference[j,k])
            if not np.isfinite(a) or a<=0:counts['bad_reference']+=1;continue
            counts['matched']+=1
            # The first native session uses a synthetic warmup reference and cannot affect actual trades until 2021.
            if j==0:continue
            if abs(a-b)>1e-7:
                counts['adjusted']+=1;counts['adjusted_1cent']+=int(abs(a-b)>.005);counts['adjusted_gt1cent']+=int(abs(a-b)>.011);counts['adjusted_5bp']+=int(abs(a/b-1)>.0005)
                diff.append(dict(day=day,code=c,source=a,native=b,delta=a-b,relative=a/b-1,action_div=float(M.div[j,k]),action_split=float(M.split[j,k]),source_close=float(r.close),native_close=float(M.close[j,k])))
                if apply:new[j,k]=a
        rows.append(counts)
    Q=pd.DataFrame(rows);D=pd.DataFrame(diff);suffix='full' if apply else 'partial'
    Q.to_csv(O/(suffix+'_by_date.csv'),index=False);D.to_csv(O/(suffix+'_differences.csv'),index=False);print(suffix, len(Q),Q.sum(numeric_only=True).to_dict(),flush=True)
    return Q,D,new
if (U/'source_manifest_partial.json').exists():compare(U/'source_manifest_partial.json')
while not (U/'source_manifest.json').exists():time.sleep(60)
Q,D,new=compare(U/'source_manifest.json',True)
assert len(Q)==len(d)
# Do not override questionable values: verified reference may not represent exact venue raw price when an unexplained discrepancy exists.
# Report all differences; rerun full exact ledger with only <=1 cent adjustments first, then quarantine larger differences.
old=M.reference.copy()
for label,threshold in [('rounding',.011),('all_verified',np.inf)]:
    M.reference=np.where(abs(new-old)<=threshold,new,old)
    M.adjusted=pd.DataFrame(M.close/M.reference).cumprod()
    for capital in [50000,30000]:
        out=O/(str(capital)+'_'+label);out.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            q=Path(tmp).resolve();assert q.is_relative_to(out.resolve());frames=simulate(q/'account.db',M,'strict','2021-01-06',capital=capital)
        for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
        print('replay',label,capital,frames['daily'].nav.iloc[-1],flush=True)
rows=[]
for capital in [50000,30000]:
    oldd=pd.read_csv(BASE/str(capital)/'daily.csv');oldn=pd.read_csv(BASE/str(capital)/'minutes.csv');oldf=pd.read_csv(BASE/str(capital)/'fills.csv',dtype={'code':str})
    for label in ['rounding','all_verified']:
        out=O/(str(capital)+'_'+label);q=pd.read_csv(out/'daily.csv');n=pd.read_csv(out/'minutes.csv');f=pd.read_csv(out/'fills.csv',dtype={'code':str})
        for part,mask in [('early',q.day<'2024-01-01'),('recent',q.day>='2024-01-01'),('all',np.ones(len(q),bool))]:
            ii=np.flatnonzero(mask);cv=np.r_[capital if ii[0]==0 else q.nav.iloc[ii[0]-1],q.nav.iloc[ii]];bv=np.r_[capital if ii[0]==0 else oldd.nav.iloc[ii[0]-1],oldd.nav.iloc[ii]]
            rows.append(dict(capital=capital,policy=label,period=part,days=len(ii),annual=(cv[-1]/cv[0])**(252/len(ii))-1,baseline_annual=(bv[-1]/bv[0])**(252/len(ii))-1,dd=(cv/np.maximum.accumulate(cv)-1).min(),baseline_dd=(bv/np.maximum.accumulate(bv)-1).min(),mode_changed=int((n['mode'][mask]!=oldn['mode'][mask]).sum()),targets_changed=int((n.picks.fillna('')[mask]!=oldn.picks.fillna('')[mask]).sum()),fills=len(f[f.date.isin(q.day[mask])]),base_fills=len(oldf[oldf.date.isin(q.day[mask])]),end_nav=cv[-1]))
pd.DataFrame(rows).to_csv(O/'summary.csv',index=False)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names}
(O/'result.json').write_text(json.dumps(dict(source_sha=hashlib.sha256((U/'source_manifest.json').read_bytes()).hexdigest(),days=len(Q),differences=len(D),totals={k:int(v) for k,v in Q.sum(numeric_only=True).items()},source_hashes=hashes),indent=2))
print(pd.DataFrame(rows).query("period=='all'").to_string(index=False),flush=True)

