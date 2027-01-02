"""Independent crosscheck of direct first-release CPI/PPI tables against contemporaneous interpretation."""
from pathlib import Path
import importlib.util,argparse,json,hashlib,re
from lxml import html
import pandas as pd
def module(p):
 s=importlib.util.spec_from_file_location("direct",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def value(s):
 s=s.replace("继续","").replace("略降","下降").replace("微降","下降")
 if "转为" in s:s=s.split("转为")[-1]
 if "持平" in s and not re.search(r'(上涨|下降)\d+(?:\.\d+)?%',s):return 0.
 z=re.search(r"(上涨|下降)(\d+(?:\.\d+)?)%",s)
 if z:return float(z[2])*(1 if z[1]=="上涨" else -1)
 z=re.search(r"(涨幅|降幅).*?(?:扩大至|回升至|收窄至|回落至)(\d+(?:\.\d+)?)%",s)
 if z:return float(z[2])*(1 if z[1]=="涨幅" else -1)
 if s.startswith("持平"):return 0.
 raise ValueError("no current signed number: "+s)
def standard(t,kind,mode):
 for x in re.finditer("从"+mode+r"看[，,]([^。]+)",t):
  for z in re.finditer(r"(?<!影响)(?<!核心)"+kind+r"(?:环比|同比)?([^。；，,]{1,60})",x[1]):
   tail=z[1]
   if not re.match(r"由|上涨|下降|持平|继续|连续|涨幅|降幅|略降|微降",tail):continue
   try:return value(tail)
   except ValueError:continue
 raise ValueError("no standard clause")
def explicit(t,kind,mode):
 # Exact named national headline and both metrics in same introductory sentence; core/sector not allowed.
 pattern=kind+r"(?:[）)])?(?:涨幅扩大[，,])?"+mode+r"([^，；。]{1,80})"
 if mode=="同比":
  # The national CPI or PPI is introduced first with the opposite metric.
  pattern=kind+r"(?:[）)])?(?:涨幅扩大[，,])?环比[^。；]{1,100}?(?:[，；,](?!.*?核心CPI))同比([^，；。]{1,80})"
  # avoid greedy matching of sector/core: split precisely at the next metric occurrence
  pattern=kind+r"(?:[）)])?(?:涨幅扩大[，,])?环比(?:(?!核心CPI|CPI|PPI|。).){1,80}?[，；,]同比([^，；。]{1,80})|"+kind+r"(?:[）)])?同比([^，；。]{1,80})"
 else:
  pattern+=r"|"+kind+r"(?:[）)])?同比(?:(?!核心CPI|CPI|PPI|。).){1,80}?[，；,]环比([^，；。]{1,80})"
 for z in re.finditer(pattern,t):
  for s in z.groups():
   if not s:continue
   try:return value(s)
   except ValueError:continue
 raise ValueError("no explicit headline")
def parse(b,month,url,dp):
 d=html.fromstring(b.decode("utf8"));t=re.sub(r"\s+","","".join(d.xpath("//p//text()")))
 y,m=map(int,month.split("-"))
 assert re.search(rf"{y}年0?{m}月份?CPI和PPI数据",t[:1200])
 date=dp(d,month,url)
 vals={}
 # Older narrative: section first, then direct explanatory phrases. Feb 2020 / Apr 2022 / Jan 2025 use introductory explicit sentence.
 sections=re.split(r"[一二]、(?=CPI|PPI|消费领域|生产领域)",t,maxsplit=2)
 for kind in ("CPI","PPI"):
  for mode in ("环比","同比"):
   if month>="2025-02":
    a=re.split(r"一、",t,maxsplit=1)[0]
    # February 2026 uses nationwide PPI without expanded term; intro remains causal.
    v=explicit(a,kind,mode)
   else:
    sec=sections[1 if kind=="CPI" else 2] if len(sections)>=3 else t
    try:v=standard(sec,kind,mode)
    except ValueError:v=explicit(sec[:500],kind,mode)
   vals[kind.lower()+"_"+("mom" if mode=="环比" else "yoy")]=v
 return date,vals
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;f=module(o/"direct_fetch.py")
 D=pd.read_csv(o/"direct_vintages.csv",dtype={"month":str});M=json.loads((o/"prefetch_manifest.json").read_text())
 R=[];E=[]
 for x in M:
  ym=x["month"];raw=(o/"raw"/x["file"]).read_bytes();assert hashlib.sha256(raw).hexdigest()==x["sha256"];g=D[D.month==ym];assert len(g)==2 and len(set(g.release_date))==1
  vals={k+"_"+m:float(g[g.kind==k].iloc[0][m]) for k in ("cpi","ppi") for m in ("mom","yoy")};date=g.release_date.iloc[0]
  try:
   d,v=parse(raw,ym,x["url"],f.dateparse)
   if d!=date or v!=vals:raise ValueError("disagreement: "+str((d,v,date,vals)))
   R.append(dict(month=ym,release_date=date,**vals,interpretation_url=x["url"],interpretation_sha=x["sha256"],**{k+"_url":g[g.kind==k].iloc[0].url for k in ("cpi","ppi")},**{k+"_sha":g[g.kind==k].iloc[0].sha256 for k in ("cpi","ppi")}))
  except Exception as e:E.append(dict(month=ym,error=str(e),direct=str(vals),interpretation=x["url"]))
 pd.DataFrame(R).to_csv(o/"monthly_vintages.csv",index=False);pd.DataFrame(E).to_csv(o/"interpretation_errors.csv",index=False);print("crosschecked",len(R),"of",len(M));print(pd.DataFrame(E).to_string(index=False))
if __name__=="__main__":main()
