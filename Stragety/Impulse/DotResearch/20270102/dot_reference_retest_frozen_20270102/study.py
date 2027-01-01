from pathlib import Path
import subprocess,sys,hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_reference_retest_frozen_20270102';O.mkdir(exist_ok=True)
cases=['dot_full_universe_regime_20270102','dot_full_universe_fcf_regime_20270102','dot_listing_age_regime_20270102']
q=R/'dot_new_universe_reference_anomalies_20270102'/'adjusted_verified_combined.npz';h=hashlib.sha256(q.read_bytes()).hexdigest()
for c in cases:
 src=R/c/'study.py';s=src.read_text(encoding='utf-8-sig');out=O/c;out.mkdir(exist_ok=True)
 if c!='dot_listing_age_regime_20270102':
  s=s.replace("O=R/"+repr(c),"O=R/'dot_reference_retest_frozen_20270102'/"+repr(c));assert s.count("Z=np.load(U/'adjusted_daily.npz')")==1
  s=s.replace("Z=np.load(U/'adjusted_daily.npz')","Z=np.load(R/'dot_new_universe_reference_anomalies_20270102'/'adjusted_verified_combined.npz')")
 else:
  s=s.replace("O=R/'dot_listing_age_regime_20270102'","O=R/'dot_reference_retest_frozen_20270102'/'dot_listing_age_regime_20270102'")
  s=s.replace("exec(compile(s,'point_in_time_features','exec'),globals());","s=s.replace(\"Z=np.load(U/'adjusted_daily.npz')\",\"Z=np.load(R/'dot_new_universe_reference_anomalies_20270102'/'adjusted_verified_combined.npz')\");exec(compile(s,'point_in_time_features','exec'),globals());")
 (out/'study.py').write_text(s,encoding='utf8')
 with (out/'run.log').open('wb') as f:
  p=subprocess.run([sys.executable,'-B','-I','-X','utf8',str(out/'study.py')],stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:raise RuntimeError((c,p.returncode,(out/'run.log').read_text(encoding='utf8')[-2500:]))
 assert (out/'paths.csv').exists();print('frozen recomputed',c,flush=True)
assert hashlib.sha256(q.read_bytes()).hexdigest()==h
(O/'source.json').write_text(json.dumps(dict(corrected_sha=h,original_scripts={c:hashlib.sha256((R/c/'study.py').read_bytes()).hexdigest() for c in cases}),indent=2))

