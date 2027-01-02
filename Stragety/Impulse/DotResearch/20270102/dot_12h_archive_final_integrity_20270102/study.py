from pathlib import Path
import json,re,hashlib,lzma,subprocess
import pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_12h_archive_final_integrity_20270102';O.mkdir(exist_ok=True);W=Path(r'C:\01MyProject\QMT-expert-dot-research-20270101\Stragety\Impulse\DotResearch');work=W.parents[2]
sha=lambda b:hashlib.sha256(b).hexdigest()
links=re.findall(r'\]\((2027010[12]/[^)]+/report\.md)\)',(W/'README.md').read_text(encoding='utf8'));a=[]
for rel in links:
 p=W/rel;a.append(dict(path=rel,exists=p.is_file(),sha256=sha(p.read_bytes()) if p.is_file() else None))
assert len(links)==len(set(links))==353 and all(x['exists'] for x in a);pd.DataFrame(a).to_csv(O/'report_links.csv',index=False)
man=[]
for p in W.rglob('*.manifest.json'):
 try:
  m=json.loads(p.read_text(encoding='utf8'))
  if not isinstance(m,dict) or 'parts' not in m or not all(isinstance(q,dict) and 'name' in q for q in m['parts']):continue
  chunks=[];bad=[]
  for v in m['parts']:
   q=p.parent/v['name'];b=q.read_bytes()
   if v.get('bytes') is not None and len(b)!=v['bytes']:bad.append('part_bytes')
   if v.get('sha256') and sha(b)!=v['sha256']:bad.append('part_sha')
   chunks.append(b)
  b=lzma.decompress(b''.join(chunks))
  if m.get('bytes') is not None and len(b)!=m['bytes']:bad.append('source_bytes')
  if m.get('sha256') and sha(b)!=m['sha256']:bad.append('source_sha')
  man.append(dict(path=p.relative_to(W).as_posix(),parts=len(chunks),raw_bytes=len(b),source_sha=sha(b),status='ok' if not bad else ';'.join(bad)))
 except Exception as e:man.append(dict(path=p.relative_to(W).as_posix(),status=repr(e)))
pd.DataFrame(man).to_csv(O/'manifest_audit.csv',index=False)
bad=[x for x in man if x['status']!='ok'];assert not bad
# Only inspect the dedicated detached research directory at latest committed head.
git=['git','-C',str(work),'-c','safe.directory=C:/01MyProject/QMT-expert-dot-research-20270101']
head=subprocess.check_output(git+['rev-parse','HEAD'],text=True).strip();assert head=='2194e5ce02fc7e7d27bb44490b35aeb4df1cc7fa'
tracked=subprocess.check_output(git+['ls-tree','-r','--name-only',head,'Stragety/Impulse/DotResearch'],text=True).splitlines();tracked_reports=[x for x in tracked if re.fullmatch(r'Stragety/Impulse/DotResearch/2027010[12]/[^/]+/report\.md',x)];assert len(tracked_reports)==353
draft=(R/'dot_12h_final_acceptance_20270102/draft.md').read_text(encoding='utf8');ref=re.findall(r'\]\(\.\./([^/]+)/report\.md\)',draft);missing=[x for x in ref if not (W/'20270102'/x/'report.md').is_file()];assert not missing
result=dict(report_links=len(links),unique=len(set(links)),tracked_reports=len(tracked_reports),verified_compressed_manifests=len(man),uncompressed_bytes=sum(x.get('raw_bytes',0) for x in man),manifest_failures=bad,missing_final_draft_references=missing,git_head=head,tracked_research_paths=len(tracked))
(O/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2),flush=True)
