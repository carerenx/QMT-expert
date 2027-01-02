from pathlib import Path,PurePosixPath
import argparse,zipfile,json,hashlib,re
def digest(b):return hashlib.sha256(b).hexdigest()
def safe_name(n):
 p=PurePosixPath(n)
 return not p.is_absolute() and '\\' not in n and not any(x in ('','.','..') or x.startswith('.') for x in p.parts) and str(p)==n
indexes={'README.md.append.txt':'README.md','UPLOAD_STATUS.md.append.txt':'UPLOAD_STATUS.md','SESSION_12H_PROGRESS.md.append.txt':'20270102/SESSION_12H_PROGRESS.md'}
def plans(archive,root):
 root=root.resolve();assert root.name=='DotResearch' and root.parent.name=='Impulse' and root.parent.parent.name=='Stragety', 'not the dedicated research directory'
 pending=[];append=[];support=[]
 with zipfile.ZipFile(archive) as z:
  names=z.namelist();assert len(names)==len(set(names)) and 'MANIFEST.json' in names
  manifest=json.loads(z.read('MANIFEST.json'));assert isinstance(manifest,dict) and set(names)==set(manifest)|{'MANIFEST.json'}
  for n,a in manifest.items():
   assert safe_name(n), 'unsafe archive member '+n
   q=z.read(n);assert len(q)==a['bytes'] and digest(q)==a['sha256'], 'hash mismatch '+n
   if n in indexes:
    dest=root/indexes[n];assert dest.exists() and dest.resolve().is_relative_to(root);old=dest.read_bytes();text=q.decode('utf-8');oldtext=old.decode('utf-8')
    if n.startswith('SESSION'):
     b=text.strip();new=old if not b or b in oldtext else old.rstrip(b'\r\n')+b'\n\n'+b.encode()+b'\n'
    else:
     lines=[x for x in text.splitlines() if x.strip()]
     assert all(re.match(r'^Study \d+: .+\(20270102/dot_[A-Za-z0-9_]+/report\.md\)\.$',x) for x in lines)
     missing=[x for x in lines if x not in oldtext.splitlines()];nl=b'\r\n' if b'\r\n' in old else b'\n'
     new=old if not missing else old.rstrip(b'\r\n')+nl+nl+nl.join(x.encode('utf8') for x in missing)+nl
    append.append((dest,new,old!=new))
   elif re.fullmatch(r'20270102/dot_[A-Za-z0-9_]+/[A-Za-z0-9_ .-]+',n):
    dest=root/n;assert dest.resolve().is_relative_to(root);assert not dest.exists() or dest.read_bytes()==q,'conflicting existing research file '+n
    pending.append((dest,q,not dest.exists()))
   elif n=='README_TRANSFER.md' or n.startswith('support/'):support.append(n)
   else:raise ValueError('unapproved member '+n)
 with zipfile.ZipFile(archive) as z:assert z.testzip() is None
 return pending,append,support
def apply(archive,root,write=False):
 pending,append,support=plans(archive,root)
 if write:
  for dest,b,create in pending:
   if create:dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
  for dest,b,changed in append:
   if changed:dest.write_bytes(b)
 return {'archive':archive.name,'validated_files':len(pending),'new_files':sum(x[2] for x in pending),'index_changes':sum(x[2] for x in append),'non_git_support':support,'applied':write}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('research_root',type=Path);p.add_argument('--apply',action='store_true');a=p.parse_args();print(json.dumps(apply(a.archive,a.research_root,a.apply),indent=2))

