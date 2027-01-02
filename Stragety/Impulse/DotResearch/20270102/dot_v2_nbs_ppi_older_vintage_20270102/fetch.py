"""Independent older PPI contemporaneous official source, 2014-12 warmup through 2019-12."""
import argparse,concurrent.futures,datetime,hashlib,json,re,urllib.request,importlib.util
from pathlib import Path
from lxml import html
import pandas as pd
def module(p):
 s=importlib.util.spec_from_file_location("m",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True)
 now=a.root/"dot_v2_nbs_cpi_ppi_vintage_20270102";d=module(o/"old_direct_parse.py");c=module(now/"crosscheck.py")
 M=json.loads((o/"interp_urls.json").read_text());Q=json.loads((o/"direct_urls.json").read_text())
 def work(item):
  ym,urls=item;y,m=map(int,ym.split("-"));R=[];E=[];D=[]
  for u in urls:
   try:
    f=raw/(ym+"_"+hashlib.sha256(u.encode()).hexdigest()[:10]+".html");b=d.fetch(u,f);doc=html.fromstring(b.decode("utf8"));t=re.sub(r"\s+","","".join(doc.xpath("//p//text()")))
    if not re.search(rf"{y}年0?{m}月份?[^。]{{0,25}}CPI[、和与，,]?PPI数据",t[:1200]):raise ValueError("wrong month/year interpretation title")
    date=d.dateparse(doc,ym,u)
    sections=re.split(r"二、(?=PPI|工业|生产)",t,maxsplit=1);sec=sections[-1] if len(sections)==2 else t
    vals={}
    for mode,key in [("环比","mom"),("同比","yoy")]:
     try:
      if mode=='环比' and re.search(r'PPI由上月微降转为微涨[，,]上涨\d+(?:\.\d+)?%',sec):v=float(re.search(r'PPI由上月微降转为微涨[，,]上涨(\d+(?:\.\d+)?)%',sec)[1])
      else:v=c.standard(sec,'PPI',mode)
     except Exception:v=c.explicit(sec,"PPI",mode)
     vals[key]=v
    R.append(dict(month=ym,release_date=date,**vals,url=u,sha256=hashlib.sha256(b).hexdigest(),raw_file=f.name));break
   except Exception as e:E.append(dict(month=ym,url=u,error=str(e)))
  for u in Q.get(ym,{}).get("ppi",[]):
   try:
    f=raw/(ym+"_table_"+hashlib.sha256(u.encode()).hexdigest()[:10]+".html");b=d.fetch(u,f);v=d.parse(b,ym,"ppi",u);D.append(v);break
   except Exception as e:E.append(dict(month=ym,url=u,error="direct: "+str(e)))
  return R,D,E
 R=[];D=[];E=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
  for i,(r,d0,e) in enumerate(ex.map(work,sorted(M.items()))):
   R+=r;D+=d0;E+=e
   if (i+1)%12==0:print(i+1,len(R),len(D),flush=True)
 pd.DataFrame(R).to_csv(o/"interpretation_vintages.csv",index=False);pd.DataFrame(D).to_csv(o/"direct_vintages.csv",index=False);pd.DataFrame(E).to_csv(o/"errors.csv",index=False);print("interpretation",len(R),"direct",len(D));print("missing",sorted(set(M)-{x["month"] for x in R}));print(pd.DataFrame(E).to_string(index=False))
if __name__=="__main__":main()
