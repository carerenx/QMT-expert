from pathlib import Path
import re,json,hashlib,lzma,subprocess
import pandas as pd
R=Path.cwd();W=R/'repo/Stragety/Impulse/DotResearch';O=R/'research/dot_research_archive_integrity_20270102'
sha=lambda b:hashlib.sha256(b).hexdigest()
# Exact numbered study references in existing README, no repository writes.
lines=[]
for l in (W/'README.md').read_text().splitlines():
 m=re.match(r'^Study (\d+):\s*(.+)\. \[Report and aggregate evidence\]\(([^)]+)\)',l)
 if m:
  n=int(m.group(1));p=W/m.group(3);lines.append(dict(study=n,description=m.group(2),relative=m.group(3),exists=p.exists(),report_sha=sha(p.read_bytes()) if p.exists() else '',archive_files=len(list(p.parent.iterdir())) if p.exists() else 0))
J=pd.DataFrame(lines);J.to_csv(O/'index_audit.csv',index=False)
# Verify compressed archives built by Dot, with manifests. Other .xz files without manifest have decompression-only tests.
res=[];known=set()
for p in W.rglob('*.manifest.json'):
 try:
  m=json.loads(p.read_text())
  if not isinstance(m,dict) or 'parts' not in m or not all(isinstance(q,dict) and 'name' in q for q in m['parts']):continue
  bytes0=[];bad=[]
  for q in m['parts']:
   a=p.parent/q['name'];known.add(a)
   if not a.exists():bad.append('missing:'+q['name']);continue
   b=a.read_bytes()
   if q.get('bytes') is not None and len(b)!=q['bytes']:bad.append('bytes:'+q['name'])
   if q.get('sha256') and sha(b)!=q['sha256']:bad.append('hash:'+q['name'])
   bytes0.append(b)
  r=lzma.decompress(b''.join(bytes0))
  if m.get('bytes') is not None and len(r)!=m['bytes']:bad.append('raw_bytes')
  if m.get('sha256') and sha(r)!=m['sha256']:bad.append('raw_hash')
  res.append(dict(path=str(p.relative_to(W)),parts=len(m['parts']),bytes=len(r),raw_sha=sha(r),manifest_status='ok' if not bad else ';'.join(bad)))
 except Exception as e:res.append(dict(path=str(p.relative_to(W)),parts=0,bytes=0,raw_sha='',manifest_status=type(e).__name__+':'+str(e)[:200]))
pd.DataFrame(res).to_csv(O/'manifest_audit.csv',index=False)
# Check separate pending transfer packages third-party-independent, exact per-member SHA.
import zipfile
transfer=[]
for p in sorted(R.glob('DotResearch_20270102_pending_*.zip')):
 with zipfile.ZipFile(p) as z:
  m=json.loads(z.read('MANIFEST.json'));bad=[]
  for name,q in m.items():
   b=z.read(name)
   if sha(b)!=q['sha256'] or len(b)!=q['bytes']:bad.append(name)
  transfer.append(dict(file=p.name,sha=sha(p.read_bytes()),members=len(m),bad=len(bad),crc=z.testzip() or 'ok'))
pd.DataFrame(transfer).to_csv(O/'transfer_audit.csv',index=False)
# Numbered entries prior to 86 are listed in a different format; report without inferring absent.
all_links=re.findall(r'\((2027010[12]/[^)]+/report\.md)\)',(W/'README.md').read_text());all_paths=[dict(relative=x,exists=(W/x).exists(),sha=sha((W/x).read_bytes()) if (W/x).exists() else '') for x in all_links];pd.DataFrame(all_paths).to_csv(O/'all_report_links.csv',index=False);remote='42ca5db218f597719afc65279dc0b606bf5720e4';remote_paths=subprocess.check_output(['git','-C',str(R/'repo'),'ls-tree','-r','--name-only',remote],text=True).splitlines();remote_reports=[p for p in remote_paths if re.match(r'Stragety/Impulse/DotResearch/2027010[12]/[^/]+/report\.md$',p)];idx=J.study.tolist();summary=dict(all_report_links=len(all_links),unique_report_links=len(set(all_links)),all_missing_paths=[a['relative'] for a in all_paths if not a['exists']],physical_report_folders=len(list(W.glob('2027010[12]/*/report.md'))),remote_verified_commit=remote,remote_report_count=len(remote_reports),numbered_entries=len(idx),min_number=min(idx),max_number=max(idx),duplicate_numbers=J[J.study.duplicated(keep=False)].study.tolist(),missing_numbered_within_span=sorted(set(range(min(idx),max(idx)+1))-set(idx)),missing_report_paths=J[~J.exists].relative.tolist(),compressed_manifest_count=len(res),compressed_manifest_failures=[r for r in res if r['manifest_status']!='ok'],transfer_packages=len(transfer),transfer_bad=sum(x['bad'] for x in transfer))
(O/'result.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2),flush=True)
