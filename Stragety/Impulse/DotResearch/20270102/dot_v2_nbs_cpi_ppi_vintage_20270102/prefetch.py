"""Prefetch official NBS CPI/PPI contemporaneous release interpretation candidates.
No historical signal assumed until original date and numeric headline values verified."""
from pathlib import Path
import argparse,urllib.request,json,concurrent.futures,hashlib
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True);V=json.loads((o/"candidate_urls.json").read_text(encoding="utf-8-sig"))
 def fetch(item):
  m,arr=item;arr=sorted(arr,key=lambda u:("xxgk/jd/" not in u,"/202302/" in u));res=[]
  for url in arr[:2]:
   try:
    f=raw/(m+"_"+hashlib.sha256(url.encode()).hexdigest()[:10]+".html")
    if f.exists():b=f.read_bytes()
    else:
     with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=15) as r:b=r.read()
     f.write_bytes(b)
    res.append(dict(month=m,url=url,file=f.name,sha256=hashlib.sha256(b).hexdigest(),bytes=len(b)))
    if len(res)>=1:break
   except Exception as e:res.append(dict(month=m,url=url,error=str(e)))
  return res
 result=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
  for i,res in enumerate(ex.map(fetch,V.items())):
   result+=res
   if (i+1)%12==0:print("processed",i+1,flush=True)
 (o/"prefetch_manifest.json").write_text(json.dumps(result,indent=2));print("retrieved",len([x for x in result if "file" in x]),flush=True)
if __name__=="__main__":main()

