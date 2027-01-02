"""Prefetch official government credit-stock reports for an independent domestic credit regime."""
from pathlib import Path
import argparse,concurrent.futures,json,hashlib,importlib.util
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True);m=module(a.root/"dot_v2_pboc_money_vintage_20270102"/"fetch.py");M=json.loads((o/"candidate_urls.json").read_text(encoding="utf-8-sig"));jobs=[(ym,u) for ym,urls in sorted(M.items()) for u in urls[:3]]
 def work(it):
  ym,u=it
  try:
   f=raw/(ym+"_"+hashlib.sha256(u.encode()).hexdigest()[:10]+".html");b=m.fetch(u,f);m.decode(b);return dict(month=ym,url=u,raw_file=f.name,sha256=hashlib.sha256(b).hexdigest(),bytes=len(b))
  except Exception as e:return dict(month=ym,url=u,error=str(e))
 R=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
  for i,x in enumerate(ex.map(work,jobs)):
   R.append(x)
   if (i+1)%30==0:print(i+1,len([z for z in R if "raw_file" in z]),flush=True)
 (o/"prefetch_manifest.json").write_text(json.dumps(R,indent=2));print("successful pages",len([z for z in R if "raw_file" in z]),"months",len({z["month"] for z in R if "raw_file" in z}))
if __name__=="__main__":main()
